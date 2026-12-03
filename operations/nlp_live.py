"""Versioned, advisory NLP predictions for complaint intake."""

import hashlib
import csv
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

import joblib
from django.conf import settings
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from operations.classifier import RuleBaselineClassifier, get_curated_seed_dataset, incident_aware_split
from operations.classifier import ComplaintRecord
from operations.models import CATEGORIES, PRIORITIES

logger = logging.getLogger(__name__)
MODEL_PATH = Path(settings.BASE_DIR) / 'data' / 'nlp_model.joblib'
REVIEW_THRESHOLD = 0.80


def load_csv(path):
    """Load explicitly labeled examples; canonical incident IDs keep related reports together."""
    required = {'incident_id', 'title', 'description', 'category', 'priority'}
    records = []
    with open(path, newline='', encoding='utf-8') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f'CSV must contain: {", ".join(sorted(required))}')
        for number, row in enumerate(reader, start=2):
            try:
                incident_id = int(row['incident_id'])
            except (TypeError, ValueError) as error:
                raise ValueError(f'Invalid incident_id on CSV line {number}') from error
            if not row['title'].strip() or not row['description'].strip():
                raise ValueError(f'Missing complaint text on CSV line {number}')
            if row['category'] not in dict(CATEGORIES) or row['priority'] not in dict(PRIORITIES):
                raise ValueError(f'Invalid category or priority on CSV line {number}')
            records.append(ComplaintRecord(
                id=number, incident_id=incident_id, canonical_incident_id=incident_id,
                title=row['title'].strip(), description=row['description'].strip(),
                location_name='', category=row['category'], priority=row['priority'],
            ))
    if not records:
        raise ValueError('CSV has no complaint examples')
    return records


def _text(record):
    return f'{record.title} {record.description}'


def _fit(records, field):
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
        LogisticRegression(max_iter=1000, class_weight='balanced'),
    ).fit([_text(record) for record in records], [getattr(record, field) for record in records])


def _predict(bundle, text):
    baseline = RuleBaselineClassifier()
    rule_category = baseline.predict_category(text)
    # A negated hazard is evidence of absence, not an emergency report.
    priority_text = re.sub(
        r'\b(?:no|not|without)\s+(?:\w+\s+){0,2}?(?:smoke|sparks?|sparking|fire|gas leak|burning smell)\b',
        '', text, flags=re.IGNORECASE,
    )
    rule_priority, _ = baseline.predict_priority(priority_text)
    result = {'model_version': bundle['version']}
    for field, rule_label, default_label in (
        ('category', rule_category, 'other'), ('priority', rule_priority, 'normal')
    ):
        model = bundle[f'{field}_model']
        probabilities = model.predict_proba([text])[0]
        best_index = int(probabilities.argmax())
        model_label = str(model.classes_[best_index])
        model_score = float(probabilities[best_index])
        if rule_label != default_label:
            chosen = rule_label
            source = 'domain_rule'
        elif model_score >= REVIEW_THRESHOLD:
            chosen = model_label
            source = 'ml_model'
        else:
            chosen = default_label
            source = 'low_confidence_fallback'
        result[field] = chosen
        result[f'{field}_source'] = source
        # Score of the selected label under the model; these are not calibrated probabilities.
        index = list(model.classes_).index(chosen) if chosen in model.classes_ else None
        result[f'{field}_confidence'] = round(float(probabilities[index]), 3) if index is not None else 0.0
    result['needs_review'] = (
        min(result['category_confidence'], result['priority_confidence']) < REVIEW_THRESHOLD
        or result['category_source'] == 'domain_rule'
        or result['priority_source'] == 'domain_rule'
    )
    return result


def train(records=None, output_csv=None):
    """Train and evaluate on incident-separated records, then fit the saved model on all records."""
    from sklearn.metrics import accuracy_score, f1_score, recall_score

    records = list(records if records is not None else get_curated_seed_dataset())
    if len(records) < 10 or len({r.priority for r in records}) < 3:
        raise ValueError('At least ten labeled records covering all priorities are required.')
    training, held_out = incident_aware_split(records, test_size=0.25, seed=42)
    if any(len({getattr(r, field) for r in training}) < 2 for field in ('category', 'priority')):
        raise ValueError('Training split needs at least two classes for each target.')

    metrics = {'held_out_count': len(held_out), 'training_count': len(training)}
    held_out_models = {field: _fit(training, field) for field in ('category', 'priority')}
    for field in ('category', 'priority'):
        model = held_out_models[field]
        expected = [getattr(r, field) for r in held_out]
        predicted = model.predict([_text(r) for r in held_out])
        metrics[field] = {
            'accuracy': round(float(accuracy_score(expected, predicted)), 3),
            'macro_f1': round(float(f1_score(expected, predicted, average='macro', zero_division=0)), 3),
        }
        if field == 'priority':
            metrics[field]['critical_recall'] = round(float(recall_score(
                expected, predicted, labels=['critical'], average='macro', zero_division=0)), 3)

    held_out_bundle = {'version': 'evaluation', **{f'{field}_model': model for field, model in held_out_models.items()}}
    hybrid = [_predict(held_out_bundle, _text(record)) for record in held_out]
    if output_csv:
        output_csv = Path(output_csv)
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        with output_csv.open('w', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                'incident_id', 'title', 'true_category', 'model_category', 'hybrid_category',
                'true_priority', 'model_priority', 'hybrid_priority', 'priority_source', 'needs_review',
            ])
            writer.writeheader()
            for record, prediction in zip(held_out, hybrid):
                text = _text(record)
                writer.writerow({
                    'incident_id': record.canonical_incident_id,
                    'title': record.title,
                    'true_category': record.category,
                    'model_category': held_out_models['category'].predict([text])[0],
                    'hybrid_category': prediction['category'],
                    'true_priority': record.priority,
                    'model_priority': held_out_models['priority'].predict([text])[0],
                    'hybrid_priority': prediction['priority'],
                    'priority_source': prediction['priority_source'],
                    'needs_review': prediction['needs_review'],
                })
    for field in ('category', 'priority'):
        expected = [getattr(r, field) for r in held_out]
        predicted = [item[field] for item in hybrid]
        metrics[f'hybrid_{field}'] = {
            'accuracy': round(float(accuracy_score(expected, predicted)), 3),
            'macro_f1': round(float(f1_score(expected, predicted, average='macro', zero_division=0)), 3),
        }
        if field == 'priority':
            metrics[f'hybrid_{field}']['critical_recall'] = round(float(recall_score(
                expected, predicted, labels=['critical'], average='macro', zero_division=0)), 3)
    metrics['review_count'] = sum(item['needs_review'] for item in hybrid)

    metrics['dataset_count'] = len(records)
    dataset_hash = hashlib.sha256(json.dumps([
        [str(r.canonical_incident_id), r.title, r.description, r.category, r.priority]
        for r in records
    ], sort_keys=True).encode()).hexdigest()[:12]
    bundle = {
        'version': f'hybrid-tfidf-logreg-{dataset_hash}',
        'category_model': _fit(records, 'category'),
        'priority_model': _fit(records, 'priority'),
        'metrics': metrics,
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MODEL_PATH.with_suffix('.tmp')
    joblib.dump(bundle, temporary)
    temporary.replace(MODEL_PATH)
    _load.cache_clear()
    return bundle['version'], metrics


@lru_cache(maxsize=2)
def _load(path, modified_ns):
    return joblib.load(path)


@lru_cache(maxsize=1)
def _bundled_model():
    """Allow fresh checkouts and test databases to classify without a generated artifact."""
    records = get_curated_seed_dataset() + load_csv(
        Path(settings.BASE_DIR) / 'datasets' / 'complaints_synthetic.csv'
    )
    return {
        'version': 'hybrid-tfidf-logreg-bundled',
        'category_model': _fit(records, 'category'),
        'priority_model': _fit(records, 'priority'),
    }


def suggest(title, description):
    """Classify a report using the trained hybrid text pipeline."""
    try:
        bundle = (_load(str(MODEL_PATH), MODEL_PATH.stat().st_mtime_ns)
                  if MODEL_PATH.exists() else _bundled_model())
        return _predict(bundle, f'{title} {description}')
    except (OSError, ValueError, KeyError, ImportError, FileNotFoundError) as error:
        logger.error('Text triage unavailable: %s', error)
        return None

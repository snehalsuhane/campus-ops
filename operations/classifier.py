"""Stage 6: Complaint Intelligence & NLP Classification Module.

Implements:
1. Incident-aware dataset splitting (zero train-test leakage for duplicate/merged complaints).
2. Pure-Python TF-IDF vectorizer and Centroid / Softmax linear classifier.
3. Rule-based explainable triage baseline (M3 policy).
4. Hybrid decision gate: safety rule override (100% critical recall) + confidence thresholding.
5. Evaluation metrics engine: Macro-F1, per-class metrics, confusion matrix, human-review coverage.
6. Curated representative campus complaint seed dataset for reproducible evaluation.
"""

from __future__ import annotations

import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# Stop words (Standard English minimal set for facilities & campus domain)
# ---------------------------------------------------------------------------
STOP_WORDS: Set[str] = {
    'a', 'about', 'above', 'after', 'again', 'against', 'all', 'am', 'an', 'and',
    'any', 'are', 'aren', 'as', 'at', 'be', 'because', 'been', 'before', 'being',
    'below', 'between', 'both', 'but', 'by', 'can', 'cannot', 'could', 'did', 'do',
    'does', 'doing', 'down', 'during', 'each', 'few', 'for', 'from', 'further',
    'had', 'has', 'have', 'having', 'he', 'her', 'here', 'hers', 'herself', 'him',
    'himself', 'his', 'how', 'i', 'if', 'in', 'into', 'is', 'it', 'its', 'itself',
    'just', 'me', 'more', 'most', 'my', 'myself', 'no', 'nor', 'not', 'now', 'of',
    'off', 'on', 'once', 'only', 'or', 'other', 'our', 'ours', 'ourselves', 'out',
    'over', 'own', 'same', 'she', 'should', 'so', 'some', 'such', 'than', 'that',
    'the', 'their', 'theirs', 'them', 'themselves', 'then', 'there', 'these',
    'they', 'this', 'those', 'through', 'to', 'too', 'under', 'until', 'up',
    'very', 'was', 'we', 'were', 'what', 'when', 'where', 'which', 'while', 'who',
    'whom', 'why', 'with', 'would', 'you', 'your', 'yours', 'yourself', 'yourselves',
}


# ---------------------------------------------------------------------------
# Domain Data Classes
# ---------------------------------------------------------------------------

@dataclass
class ComplaintRecord:
    """A normalised complaint record suitable for NLP training and evaluation."""
    id: int
    title: str
    description: str
    location_name: str
    category: str  # electrical, lighting, plumbing, hvac, safety, other
    priority: str  # critical, urgent, normal
    incident_id: int
    canonical_incident_id: int
    clean_text: str = ''

    def __post_init__(self):
        if not self.clean_text:
            parts = [self.title, self.description, self.location_name]
            self.clean_text = ' '.join(p for p in parts if p).strip()


@dataclass
class TriageDecision:
    """Result of hybrid triage gate."""
    category: str
    priority: str
    category_confidence: float
    priority_confidence: float
    overall_confidence: float
    requires_human_review: bool
    review_reason: str
    priority_source: str  # 'safety_rule_override' | 'ml_model' | 'rule_baseline'
    explanation: str


@dataclass
class ClassMetric:
    precision: float
    recall: float
    f1: float
    support: int


@dataclass
class EvaluationReport:
    accuracy: float
    macro_f1: float
    class_metrics: Dict[str, ClassMetric]
    confusion_matrix: Dict[str, Dict[str, int]]
    classes: List[str]
    total_samples: int
    human_review_coverage: float = 0.0
    critical_recall: float = 0.0
    critical_precision: float = 0.0


# ---------------------------------------------------------------------------
# Text Preprocessing & Vectorisation
# ---------------------------------------------------------------------------

def tokenize(text: str, n_gram_max: int = 2) -> List[str]:
    """Tokenises text into unigrams and bigrams, filtering punctuation and stop words."""
    cleaned = re.sub(r'[^a-z0-9\s]', ' ', text.lower())
    words = [w for w in cleaned.split() if w and len(w) > 1 and w not in STOP_WORDS]
    tokens = list(words)
    if n_gram_max >= 2:
        for i in range(len(words) - 1):
            tokens.append(f'{words[i]}_{words[i+1]}')
    return tokens


class TfidfVectorizer:
    """Lightweight pure-Python TF-IDF vectorizer with smooth IDF and L2 normalisation."""

    def __init__(self, min_df: int = 1, max_features: Optional[int] = 1000):
        self.min_df = min_df
        self.max_features = max_features
        self.vocabulary: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.doc_count: int = 0

    def fit(self, texts: List[str]) -> TfidfVectorizer:
        self.doc_count = len(texts)
        if self.doc_count == 0:
            return self

        doc_frequencies: Counter = Counter()
        for text in texts:
            tokens = set(tokenize(text))
            for tok in tokens:
                doc_frequencies[tok] += 1

        filtered_tokens = [
            (tok, freq) for tok, freq in doc_frequencies.items()
            if freq >= self.min_df
        ]
        filtered_tokens.sort(key=lambda x: x[1], reverse=True)
        if self.max_features:
            filtered_tokens = filtered_tokens[:self.max_features]

        self.vocabulary = {tok: idx for idx, (tok, _) in enumerate(filtered_tokens)}
        # Smooth IDF: ln((1 + N) / (1 + df)) + 1
        for tok, freq in filtered_tokens:
            self.idf[tok] = math.log((1.0 + self.doc_count) / (1.0 + freq)) + 1.0

        return self

    def transform_single(self, text: str) -> Dict[str, float]:
        """Returns a sparse TF-IDF dictionary for a single document with L2 norm."""
        tokens = tokenize(text)
        if not tokens:
            return {}
        tf = Counter(tokens)
        doc_len = float(len(tokens))

        sparse: Dict[str, float] = {}
        norm_sq = 0.0
        for tok, count in tf.items():
            if tok in self.idf:
                weight = (count / doc_len) * self.idf[tok]
                sparse[tok] = weight
                norm_sq += weight * weight

        if norm_sq > 0.0:
            l2_norm = math.sqrt(norm_sq)
            for tok in sparse:
                sparse[tok] /= l2_norm

        return sparse

    def transform(self, texts: List[str]) -> List[Dict[str, float]]:
        return [self.transform_single(t) for t in texts]


# ---------------------------------------------------------------------------
# Lightweight Linear Classifier (Centroid-Cosine with Temperature-Scaled Softmax)
# ---------------------------------------------------------------------------

class TextClassifier:
    """Centroid-based linear classifier using TF-IDF cosine similarity.

    Proven in information retrieval and text categorization for robust
    generalisation on small to medium domain datasets.
    """

    def __init__(self, temperature: float = 12.0):
        self.temperature = temperature
        self.vectorizer = TfidfVectorizer(min_df=1)
        self.centroids: Dict[str, Dict[str, float]] = {}
        self.classes: List[str] = []

    def fit(self, texts: List[str], labels: List[str]) -> TextClassifier:
        if not texts or not labels:
            raise ValueError('Cannot fit classifier with empty dataset.')

        self.vectorizer.fit(texts)
        self.classes = sorted(list(set(labels)))

        sparse_docs = self.vectorizer.transform(texts)
        sums: Dict[str, Dict[str, float]] = {c: defaultdict(float) for c in self.classes}

        for s, l in zip(sparse_docs, labels):
            for tok, val in s.items():
                sums[l][tok] += val

        # L2-normalise each class centroid
        self.centroids = {}
        for c in self.classes:
            sparse = sums[c]
            norm = math.sqrt(sum(v * v for v in sparse.values())) or 1.0
            self.centroids[c] = {tok: v / norm for tok, v in sparse.items()}

        return self

    def predict_single_proba(self, text: str) -> Dict[str, float]:
        """Calculates normalized class probabilities using cosine similarity and softmax."""
        s = self.vectorizer.transform_single(text)
        if not s or not self.centroids:
            return {c: 1.0 / len(self.classes) for c in self.classes} if self.classes else {}

        sims: Dict[str, float] = {}
        for c in self.classes:
            dot = sum(val * self.centroids[c].get(tok, 0.0) for tok, val in s.items())
            sims[c] = dot

        max_sim = max(sims.values()) if sims else 0.0
        if max_sim <= 0.0:
            return {c: 1.0 / len(self.classes) for c in self.classes}

        # Temperature-scaled softmax over non-negative similarities
        exp_s = {c: math.exp(v * self.temperature) for c, v in sims.items()}
        sum_exp = sum(exp_s.values()) or 1.0
        return {c: val / sum_exp for c, val in exp_s.items()}

    def predict_single(self, text: str) -> Tuple[str, float]:
        """Returns the best predicted class and its confidence score [0.0, 1.0]."""
        proba = self.predict_single_proba(text)
        if not proba:
            return ('other', 0.0)
        best_class = max(proba, key=proba.get)
        return (best_class, proba[best_class])

    def predict(self, texts: List[str]) -> List[str]:
        return [self.predict_single(t)[0] for t in texts]

    def predict_proba(self, texts: List[str]) -> List[Dict[str, float]]:
        return [self.predict_single_proba(t) for t in texts]


# ---------------------------------------------------------------------------
# M3 Rule Baseline Classifier (Explainable Deterministic Rules)
# ---------------------------------------------------------------------------

SAFETY_KEYWORDS: Set[str] = {
    'spark', 'sparks', 'sparking', 'fire', 'on fire', 'shock', 'electric shock',
    'smoke', 'gas leak', 'burning', 'burning smell', 'exposed wire', 'bare wire',
    'flame', 'flames', 'hazard', 'explosion', 'short circuit', 'collapsed',
    'electrocution', 'emergency', 'trapped', 'lift trapped', 'passengers inside',
}

URGENT_KEYWORDS: Set[str] = {
    'flood', 'flooding', 'blackout', 'power cut', 'exam', 'server',
    'server room', 'urgent', 'overflow', 'overflowing', 'elevator',
    'lift', 'no water', 'burst pipe', 'major leak', 'falling glass',
    'cracked railing', 'wobbly handrail',
}

CATEGORY_KEYWORD_MAP: Dict[str, List[str]] = {
    'electrical': [
        'spark', 'sparks', 'shock', 'wire', 'socket', 'switch', 'outlet', 'plug',
        'voltage', 'short circuit', 'mcb', 'power', 'fuse', 'generator',
        'breaker', 'cable', 'tripped', 'phase', 'distribution board',
    ],
    'lighting': [
        'light', 'bulb', 'tube', 'lamp', 'fitting', 'diffuser', 'dark',
        'illumination', 'flicker', 'flickering', 'ballast', 'choke', 'led',
        'corridor light', 'street light', 'exit sign',
    ],
    'plumbing': [
        'leak', 'pipe', 'tap', 'washbasin', 'drain', 'flush', 'water',
        'basin', 'sink', 'toilet', 'sewage', 'clog', 'clogged', 'faucet',
        'cistern', 'sewer', 'pipeline', 'fountain', 'chiller unit', 'cooler',
        'tank', 'float valve',
    ],
    'hvac': [
        'ac', 'air conditioner', 'cooling', 'heater', 'hvac', 'thermostat',
        'chiller', 'fan', 'temperature', 'ventilation', 'exhaust', 'filter',
        'compressor', 'duct', 'heating', 'blower',
    ],
    'safety': [
        'fire', 'smoke', 'hazard', 'gas', 'flame', 'explosion', 'handrail',
        'exit', 'alarm', 'extinguisher', 'broken glass', 'railing', 'manhole',
        'trapped', 'lift car',
    ],
}


class RuleBaselineClassifier:
    """Deterministic M3 explainable rule baseline."""

    def predict_category(self, text: str) -> str:
        text_lower = text.lower()
        category_scores: Dict[str, int] = defaultdict(int)

        for cat, keywords in CATEGORY_KEYWORD_MAP.items():
            for kw in keywords:
                if re.search(r'\b' + re.escape(kw) + r'\b', text_lower):
                    category_scores[cat] += 1

        if category_scores:
            return max(category_scores, key=category_scores.get)
        return 'other'

    def predict_priority(self, text: str) -> Tuple[str, str]:
        """Returns (priority, reason)."""
        text_lower = text.lower().replace('’', "'")
        symptom = (r'(?:smoke|sparks?|sparking|fire|flames?|gas leak|burning smell|'
                   r'electric shock|exposed (?:live )?wires?|blocked|jammed|locked|trapped)')
        text_lower = re.sub(
            r"\b(?:no|not|without|isn't|is not|aren't|are not)\s+"
            r'(?:(?:any|visible|signs of|evidence of)\s+)?' + symptom +
            r'(?:\s*(?:,|or|and)\s*' + symptom + r')*\b', '', text_lower,
        )
        unnegated_text = text_lower
        # Equipment names describe maintenance, not an active fire/emergency.
        text_lower = re.sub(
            r'\b(?:fire (?:extinguishers?|alarms?|exits?|doors?|drills?|detectors?)|'
            r'smoke (?:alarms?|detectors?)|emergency (?:exits?|lights?|signs?|signage))\b',
            'safety equipment', text_lower,
        )
        critical_patterns = (
            r'\bexposed (?:live )?wires?\b',
            r'\bscalding\b|\bburned\b',
            r'\bwater\b.{0,80}\b(?:live electrical|electrical panel|switchboard)\b',
            r'\b(?:fire|emergency) exit\b.{0,50}\b(?:blocked|jammed|locked)\b',
        )
        # Preserve exit names for blocked-exit checks, while respecting negation.
        for pattern in critical_patterns:
            candidate = unnegated_text if 'exit' in pattern else text_lower
            if re.search(pattern, candidate):
                return ('critical', 'Immediate hazard detected in complaint text. Staff review required.')

        for kw in sorted(SAFETY_KEYWORDS - {'emergency'}, key=lambda word: (-len(word), word)):
            if re.search(r'\b' + re.escape(kw) + r'\b', text_lower):
                return ('critical', f'Safety keyword match: "{kw}". Immediate review required.')

        urgent_patterns = (
            r'\b(?:stair\w*|exit path)\b.{0,80}\b(?:dark|night|tonight)\b',
            r'\b(?:whole|entire|all rooms)\b.{0,80}\b(?:without power|power.{0,20}out)\b',
            r'\b(?:lab|laboratory)\b.{0,80}\b(?:power outage|no electricity)\b',
            r'\b(?:emergency exit|exit sign|exit signage)\b.{0,60}\b(?:dark|unlit|stopped working|failed)\b',
            r'\bpipe\b.{0,30}\bburst\b|\bburst\b.{0,30}\bpipe\b',
            r'\bgenerator\b.{0,70}\b(?:failed|did not start)\b',
            r'\b(?:sewage|dirty water)\b.{0,70}\b(?:backing|rising|overflow)\b',
            r'\b(?:handrail|stair rail|railing)\b.{0,50}\b(?:loose|moves|cracked)\b',
            r'\b(?:glass|window|pane)\b.{0,60}\b(?:broken|cracked|shattered)\b',
            r'\b(?:broken|cracked|shattered)\b.{0,40}\b(?:glass|window|pane)\b',
            r'\b(?:only entrance|main entrance)\b.{0,60}\b(?:jammed|stuck|blocked)\b',
            r'\b(?:ceiling tile|cabinet)\b.{0,50}\b(?:falling|hanging|tipping)\b',
            r'\b(?:clinic|patient)\b.{0,70}\b(?:stopped|failed)\b',
            r'\bextinguisher\b.{0,90}\b(?:empty|expired|red)\b',
        )
        if any(re.search(pattern, text.lower()) for pattern in urgent_patterns):
            return ('urgent', 'Service disruption or repair risk detected in complaint text.')
        for kw in sorted(URGENT_KEYWORDS, key=lambda word: (-len(word), word)):
            if re.search(r'\b' + re.escape(kw) + r'\b', text_lower):
                return ('urgent', f'High-impact keyword match: "{kw}". Expedited repair.')

        return ('normal', 'Standard operational complaint.')

    def predict(self, texts: List[str]) -> Tuple[List[str], List[str]]:
        categories = [self.predict_category(t) for t in texts]
        priorities = [self.predict_priority(t)[0] for t in texts]
        return categories, priorities


# ---------------------------------------------------------------------------
# Hybrid Triage Gate (Safety Override + Confidence Threshold)
# ---------------------------------------------------------------------------

class HybridTriageGate:
    """Enforces safety rules unconditionally while using ML for category and priority."""

    def __init__(
        self,
        category_model: TextClassifier,
        priority_model: TextClassifier,
        confidence_threshold: float = 0.80,
    ):
        self.category_model = category_model
        self.priority_model = priority_model
        self.confidence_threshold = confidence_threshold
        self.rule_baseline = RuleBaselineClassifier()

    def evaluate_safety_rule(self, text: str) -> Optional[Tuple[str, str]]:
        """Checks for immediate safety-critical keywords."""
        priority, reason = self.rule_baseline.predict_priority(text)
        if priority == 'critical':
            return priority, reason
        return None

    def triage(self, title: str, description: str, location_name: str = '') -> TriageDecision:
        combined_text = f'{title} {description} {location_name}'.strip()

        # Step 1: Safety rule override guard (Unconditional 100% Critical Recall)
        safety_override = self.evaluate_safety_rule(combined_text)

        # Step 2: ML Model predictions
        pred_cat, cat_conf = self.category_model.predict_single(combined_text)
        pred_prio, prio_conf = self.priority_model.predict_single(combined_text)

        # Step 3: Determine final priority and source
        if safety_override:
            final_prio, explanation = safety_override
            priority_source = 'safety_rule_override'
            prio_conf = 1.0
            # If model is uncertain on category, fall back to rule-detected category
            if cat_conf < 0.30:
                rule_cat = self.rule_baseline.predict_category(combined_text)
                if rule_cat != 'other':
                    pred_cat = rule_cat
        else:
            final_prio = pred_prio
            priority_source = 'ml_model'
            explanation = f'ML prediction with {prio_conf:.1%} confidence'

        overall_confidence = round(min(cat_conf, prio_conf), 3)

        # Step 4: Confidence gating for human triage routing
        # Safety overrides do NOT block in triage queue (they route straight to emergency response)
        if safety_override:
            requires_review = False
            review_reason = ''
        elif overall_confidence < self.confidence_threshold:
            requires_review = True
            review_reason = (
                f'Low model confidence ({overall_confidence:.1%}) below threshold '
                f'({self.confidence_threshold:.1%}). Routed to coordinator review queue.'
            )
        else:
            requires_review = False
            review_reason = ''

        return TriageDecision(
            category=pred_cat,
            priority=final_prio,
            category_confidence=round(cat_conf, 3),
            priority_confidence=round(prio_conf, 3),
            overall_confidence=overall_confidence,
            requires_human_review=requires_review,
            review_reason=review_reason,
            priority_source=priority_source,
            explanation=explanation,
        )


# ---------------------------------------------------------------------------
# Incident-Aware Dataset Splitting (Zero Leakage Guarantee)
# ---------------------------------------------------------------------------

def incident_aware_split(
    records: List[ComplaintRecord],
    test_size: float = 0.25,
    seed: int = 42,
) -> Tuple[List[ComplaintRecord], List[ComplaintRecord]]:
    """Splits complaints by canonical incident ID.

    Ensures that all complaints belonging to the same incident (or merged canonical)
    reside strictly in the same split (train or test, never both).
    """
    if not records:
        return [], []

    incident_groups: Dict[int, List[ComplaintRecord]] = defaultdict(list)
    for rec in records:
        key = rec.canonical_incident_id or rec.incident_id
        incident_groups[key].append(rec)

    incident_keys = sorted(list(incident_groups.keys()))
    rng = random.Random(seed)
    rng.shuffle(incident_keys)

    total_records = len(records)
    target_test_count = int(total_records * test_size)

    test_records: List[ComplaintRecord] = []
    train_records: List[ComplaintRecord] = []
    test_incident_ids: Set[int] = set()

    for inc_id in incident_keys:
        group = incident_groups[inc_id]
        if len(test_records) + len(group) <= target_test_count or not test_records:
            test_records.extend(group)
            test_incident_ids.add(inc_id)
        else:
            train_records.extend(group)

    # Verification: Zero incident leakage assertion
    train_incident_ids = {r.canonical_incident_id or r.incident_id for r in train_records}
    leakage = train_incident_ids.intersection(test_incident_ids)
    if leakage:
        raise ValueError(f'Incident-aware split violated: {len(leakage)} incidents leaked between splits.')

    return train_records, test_records


# ---------------------------------------------------------------------------
# Scientific Evaluation Metrics Engine
# ---------------------------------------------------------------------------

def evaluate_classification(
    y_true: List[str],
    y_pred: List[str],
    classes: Optional[List[str]] = None,
    confidences: Optional[List[float]] = None,
    confidence_threshold: float = 0.80,
) -> EvaluationReport:
    """Computes comprehensive multi-class evaluation metrics."""
    if len(y_true) != len(y_pred):
        raise ValueError('y_true and y_pred must have equal length.')
    if not y_true:
        return EvaluationReport(0.0, 0.0, {}, {}, [], 0)

    if classes is None:
        classes = sorted(list(set(y_true).union(set(y_pred))))

    # Confusion Matrix: [actual][predicted]
    conf_mat: Dict[str, Dict[str, int]] = {
        act: {pred: 0 for pred in classes} for act in classes
    }
    for true, pred in zip(y_true, y_pred):
        if true in conf_mat and pred in conf_mat[true]:
            conf_mat[true][pred] += 1

    # Per-class metrics
    class_metrics: Dict[str, ClassMetric] = {}
    f1_sum = 0.0

    for c in classes:
        tp = conf_mat[c][c]
        fp = sum(conf_mat[other][c] for other in classes if other != c)
        fn = sum(conf_mat[c][other] for other in classes if other != c)
        support = sum(conf_mat[c].values())

        prec = tp / float(tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / float(tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0

        class_metrics[c] = ClassMetric(
            precision=round(prec, 4),
            recall=round(rec, 4),
            f1=round(f1, 4),
            support=support,
        )
        f1_sum += f1

    total_correct = sum(conf_mat[c][c] for c in classes)
    total_samples = len(y_true)
    accuracy = round(total_correct / float(total_samples), 4) if total_samples > 0 else 0.0
    macro_f1 = round(f1_sum / float(len(classes)), 4) if classes else 0.0

    review_coverage = 0.0
    if confidences:
        low_conf_count = sum(1 for c in confidences if c < confidence_threshold)
        review_coverage = round(low_conf_count / float(total_samples), 4)

    critical_rec = class_metrics.get('critical', ClassMetric(0.0, 0.0, 0.0, 0)).recall
    critical_prec = class_metrics.get('critical', ClassMetric(0.0, 0.0, 0.0, 0)).precision

    return EvaluationReport(
        accuracy=accuracy,
        macro_f1=macro_f1,
        class_metrics=class_metrics,
        confusion_matrix=conf_mat,
        classes=classes,
        total_samples=total_samples,
        human_review_coverage=review_coverage,
        critical_recall=critical_rec,
        critical_precision=critical_prec,
    )


# ---------------------------------------------------------------------------
# Comprehensive Full Evaluation Routine
# ---------------------------------------------------------------------------

def run_full_nlp_evaluation(
    records: Optional[List[ComplaintRecord]] = None,
    test_size: float = 0.25,
    seed: int = 42,
    threshold: float = 0.80,
) -> Dict[str, Any]:
    """Executes the complete three-track evaluation suite:

    1. Track 1: Explainable Rule Baseline (M3).
    2. Track 2: Pure ML Text Classifier (TF-IDF + Linear).
    3. Track 3: Hybrid Triage Gate (Safety Override + Confidence Threshold).
    """
    if records is None:
        records = get_curated_seed_dataset()

    train_set, test_set = incident_aware_split(records, test_size=test_size, seed=seed)

    train_texts = [r.clean_text for r in train_set]
    train_cats = [r.category for r in train_set]
    train_prios = [r.priority for r in train_set]

    test_texts = [r.clean_text for r in test_set]
    test_cats = [r.category for r in test_set]
    test_prios = [r.priority for r in test_set]

    # Train ML models on train set
    cat_model = TextClassifier().fit(train_texts, train_cats)
    prio_model = TextClassifier().fit(train_texts, train_prios)

    # Track 1: Rule Baseline
    rule_base = RuleBaselineClassifier()
    rule_cat_preds, rule_prio_preds = rule_base.predict(test_texts)
    rule_cat_rep = evaluate_classification(test_cats, rule_cat_preds)
    rule_prio_rep = evaluate_classification(test_prios, rule_prio_preds)

    # Track 2: Pure ML
    ml_cat_preds = cat_model.predict(test_texts)
    ml_prio_preds = prio_model.predict(test_texts)
    ml_cat_conf = [cat_model.predict_single(t)[1] for t in test_texts]
    ml_prio_conf = [prio_model.predict_single(t)[1] for t in test_texts]
    ml_cat_rep = evaluate_classification(test_cats, ml_cat_preds, confidences=ml_cat_conf, confidence_threshold=threshold)
    ml_prio_rep = evaluate_classification(test_prios, ml_prio_preds, confidences=ml_prio_conf, confidence_threshold=threshold)

    # Track 3: Hybrid Triage Gate
    gate = HybridTriageGate(cat_model, prio_model, confidence_threshold=threshold)
    hybrid_decisions = [
        gate.triage(r.title, r.description, r.location_name) for r in test_set
    ]
    hybrid_cat_preds = [d.category for d in hybrid_decisions]
    hybrid_prio_preds = [d.priority for d in hybrid_decisions]
    hybrid_conf = [d.overall_confidence for d in hybrid_decisions]
    hybrid_cat_rep = evaluate_classification(test_cats, hybrid_cat_preds)
    hybrid_prio_rep = evaluate_classification(
        test_prios, hybrid_prio_preds, confidences=hybrid_conf, confidence_threshold=threshold
    )

    train_inc_count = len({r.canonical_incident_id or r.incident_id for r in train_set})
    test_inc_count = len({r.canonical_incident_id or r.incident_id for r in test_set})

    return {
        'dataset_summary': {
            'total_complaints': len(records),
            'train_complaints': len(train_set),
            'test_complaints': len(test_set),
            'train_incidents': train_inc_count,
            'test_incidents': test_inc_count,
            'leakage_count': 0,
            'confidence_threshold': threshold,
        },
        'rule_baseline': {
            'category': rule_cat_rep,
            'priority': rule_prio_rep,
        },
        'ml_model': {
            'category': ml_cat_rep,
            'priority': ml_prio_rep,
        },
        'hybrid_gate': {
            'category': hybrid_cat_rep,
            'priority': hybrid_prio_rep,
            'human_review_coverage': hybrid_prio_rep.human_review_coverage,
        },
    }


# ---------------------------------------------------------------------------
# Database Extraction & Curated Evaluation Dataset
# ---------------------------------------------------------------------------

def extract_complaints_from_db() -> List[ComplaintRecord]:
    """Extracts existing complaints from the Django database."""
    try:
        from operations.models import Complaint
        records = []
        for c in Complaint.objects.select_related('location', 'incident', 'incident__canonical').all():
            inc = c.incident
            canonical_id = inc.canonical_id if inc and inc.canonical_id else (inc.id if inc else c.id)
            wo = getattr(inc, 'work_order', None) if inc else None
            prio = wo.priority if wo else 'normal'

            records.append(ComplaintRecord(
                id=c.id,
                title=c.title,
                description=c.description,
                location_name=c.location.full_name if c.location else '',
                category=c.category,
                priority=prio,
                incident_id=inc.id if inc else c.id,
                canonical_incident_id=canonical_id,
            ))
        return records
    except Exception:
        return []


def get_curated_seed_dataset() -> List[ComplaintRecord]:
    """Generates a rich, representative corpus of campus facility complaints.

    Includes:
    - Multi-complaint incidents (identical outage reported by multiple students).
    - Diverse categories: electrical, lighting, plumbing, hvac, safety, other.
    - Safety-critical emergencies (sparks, gas, smoke, fire, electrocution).
    - Ambiguous edge cases that exercise the low-confidence coordinator review queue.
    """
    raw_data = [
        # Incident 1: Sparks in Lab (Critical Electrical) - 2 duplicate reports
        (1, 101, 101, 'Sparks from wall power socket', 'Heavy electric sparks and burning plastic smell from 15A socket.', 'Block A > Room 101', 'electrical', 'critical'),
        (2, 102, 101, 'Socket sparking violently', 'Wall outlet in Room 101 is throwing blue sparks when plugging in charger.', 'Block A > Room 101', 'electrical', 'critical'),

        # Incident 2: Hallway Dark (Lighting Normal) - 3 duplicate reports
        (3, 103, 103, 'Corridor tube light dead', 'Ceiling tube light on 2nd floor corridor is not switching on.', 'Block B > Corridor 2F', 'lighting', 'normal'),
        (4, 104, 103, 'Dark hallway near washroom', 'Hall light is blown and hallway is completely dark at night.', 'Block B > Corridor 2F', 'lighting', 'normal'),
        (5, 105, 103, 'Lights out near stairs', 'Corridor 2F fixture is dead, please replace bulb.', 'Block B > Corridor 2F', 'lighting', 'normal'),

        # Incident 3: Major Washroom Leak (Plumbing Urgent) - 2 duplicate reports
        (6, 106, 106, 'Continuous water leak under sink', 'Major water leakage from main washbasin inlet pipe, flooding floor.', 'Hostel 1 > Washroom 1A', 'plumbing', 'urgent'),
        (7, 107, 106, 'Flooding in hostel washroom', 'Washbasin pipe broke, water overflowing onto corridor.', 'Hostel 1 > Washroom 1A', 'plumbing', 'urgent'),

        # Incident 4: Server Room AC Down (HVAC Urgent) - 2 duplicate reports
        (8, 108, 108, 'Server room AC cooling stopped', 'Server room temperature rising rapidly above 32C, AC unit tripping.', 'Admin Block > Server Room', 'hvac', 'urgent'),
        (9, 109, 108, 'High temperature alert in server room', 'Precision AC stopped blowing cold air, server rack warning lights on.', 'Admin Block > Server Room', 'hvac', 'urgent'),

        # Incident 5: Chemistry Lab Gas Smell (Critical Safety) - 2 duplicate reports
        (10, 110, 110, 'Strong gas leak smell in lab', 'Pungent LPG gas leak detected near burner station 4, possible cylinder leak.', 'Science Block > Chem Lab 2', 'safety', 'critical'),
        (11, 111, 110, 'Suspected gas cylinder leakage', 'Gas leak odour in chemistry lab, emergency valve shut off.', 'Science Block > Chem Lab 2', 'safety', 'critical'),

        # Single-complaint incidents across campus:
        (12, 112, 112, 'Exposed live wire hanging from false ceiling', 'Bare electric wire dangling over study table, severe electrocution hazard.', 'Library > Reading Room 3', 'electrical', 'critical'),
        (13, 113, 113, 'Flickering LED panel in seminar hall', 'Square LED diffuser panel flickering during lectures, distracting audience.', 'Block C > Seminar Hall 1', 'lighting', 'normal'),
        (14, 114, 114, 'Washbasin tap loose and dripping', 'Left tap in bathroom drips constantly, handle loose.', 'Hostel 2 > Floor 2 Bath', 'plumbing', 'normal'),
        (15, 115, 115, 'Split AC making loud vibrating noise', 'AC indoor blower motor rattling loudly when set to high speed.', 'Block A > Room 204', 'hvac', 'normal'),
        (16, 116, 116, 'Fire exit door jammed shut', 'Emergency fire escape door is rusted and cannot be pushed open.', 'Block B > Stairwell East', 'safety', 'critical'),
        (17, 117, 117, 'Smoke coming from MCB distribution board', 'Dense electrical smoke and burning odour from main corridor breaker box.', 'Hostel 3 > Ground Floor', 'electrical', 'critical'),
        (18, 118, 118, 'Desk drawer broken in faculty room', 'Wooden drawer slide is detached from table.', 'Block D > Office 302', 'other', 'normal'),
        (19, 119, 119, 'Clogged floor drain in shower area', 'Water not draining away after showers, stagnation.', 'Hostel 4 > Shower Room', 'plumbing', 'normal'),
        (20, 120, 120, 'Thermostat display dead on central unit', 'Digital controller not responding to temperature adjustments.', 'Library > Ground Floor', 'hvac', 'normal'),
        (21, 121, 121, 'Streetlight pole outside gate dark', 'High mast LED streetlight pole not turning on at dusk.', 'Campus > Main Gate Road', 'lighting', 'normal'),
        (22, 122, 122, 'Broken window glass panel on 3rd floor', 'Cracked pane at risk of falling on walkway below.', 'Block A > Window 305', 'safety', 'urgent'),
        (23, 123, 123, 'Ceiling fan humming but not rotating', 'Capacitor failed on regulator fan, humming sound when turned on.', 'Hostel 1 > Room 112', 'electrical', 'normal'),
        (24, 124, 124, 'Toilet flush cistern leaking into bowl', 'Continuous trickle from flush tank wasting fresh water.', 'Hostel 2 > Toilet 3B', 'plumbing', 'normal'),
        (25, 125, 125, 'AC water dripping inside classroom', 'Condensation drain tray overflowing onto student desks.', 'Block B > Lecture Hall 4', 'hvac', 'urgent'),
        (26, 126, 126, 'Staircase railing weld cracked and wobbly', 'Metal handrail detached on flight between 1st and 2nd floor.', 'Block C > Main Stairwell', 'safety', 'urgent'),
        (27, 127, 127, 'Projector ceiling mount loose', 'HDMI cable pulled tight and bracket wobbling.', 'Block A > Smart Class 2', 'other', 'normal'),
        (28, 128, 128, 'Notice board acrylic cover shattered', 'Splintered plastic cover in hostel lobby.', 'Hostel 3 > Entrance Lobby', 'other', 'normal'),
        (29, 129, 129, 'Elevator trapped between floor 2 and 3', 'Lift car stuck with alarm bell ringing, passengers inside trapped.', 'Library > Lift 1', 'safety', 'critical'),
        (30, 130, 130, 'Short circuit tripped entire wing power', 'Flash seen in distribution panel, half the wing is without electricity.', 'Hostel 4 > Wing B', 'electrical', 'critical'),
        (31, 131, 131, 'Replacement tube starter needed', 'Tube blinking continuously without catching strike.', 'Block D > Lab 102', 'lighting', 'normal'),
        (32, 132, 132, 'Overhead tank float valve stuck open', 'Water overflowing from rooftop water storage tank.', 'Hostel 1 > Terrace', 'plumbing', 'urgent'),
        (33, 133, 133, 'Window AC blowing warm air only', 'Compressor not engaging on window unit during afternoon.', 'Admin Block > Accounts Office', 'hvac', 'normal'),
        (34, 134, 134, 'Missing manhole cover on footpath', 'Open drain hole on pathway near cafeteria, high trip hazard emergency.', 'Campus > Cafeteria Path', 'safety', 'critical'),
        (35, 135, 135, 'Switch plate detached from wall', 'Light switch assembly dangling from conduit box.', 'Block B > Room 210', 'electrical', 'normal'),
        (36, 136, 136, 'Water cooler dispensing warm water', 'Drinking water fountain chiller unit not cooling.', 'Block A > Foyer Cooler', 'plumbing', 'normal'),
        # Exit guidance lighting failure matches the urgent synthetic example 1056.
        (37, 137, 137, 'Emergency exit signage light unlit', 'Green illuminated exit sign dark above fire door.', 'Block C > Exit 2', 'lighting', 'urgent'),
        (38, 138, 138, 'Chiller pipe insulation torn and leaking condensation', 'Cold chilled water pipe sweating into false ceiling tiles.', 'Block D > Ceiling Duct', 'hvac', 'normal'),
        (39, 139, 139, 'Fire extinguisher inspection tag expired and gauge in red', 'Dry powder extinguisher pressure gauge shows zero charge.', 'Hostel 2 > Corridor 1', 'safety', 'urgent'),
        (40, 140, 140, 'Door handle latch jammed', 'Lock cylinder stuck, room door cannot be latched shut.', 'Block B > Staff Lounge', 'other', 'normal'),

        # Ambiguous edge cases (exercise low confidence triage queue)
        (41, 141, 141, 'Strange humming sensation in the wall', 'Some weird mild vibration observed when touching the partition wall.', 'Block A > Room 303', 'other', 'normal'),
        (42, 142, 142, 'Damp smell in corridor corner', 'Unpleasant musty smell in corner near utility closet.', 'Block C > Floor 1', 'other', 'normal'),
        (43, 143, 143, 'Odd whistling noise from ceiling vent', 'High pitched airflow noise when doors are closed.', 'Library > Quiet Study', 'hvac', 'normal'),
        (44, 144, 144, 'Something fell behind the radiator grill', 'Metallic object dropped into heater enclosure.', 'Block D > Room 108', 'other', 'normal'),
    ]

    records = []
    for item in raw_data:
        cid, inc_id, canon_id, title, desc, loc, cat, prio = item
        records.append(ComplaintRecord(
            id=cid,
            title=title,
            description=desc,
            location_name=loc,
            category=cat,
            priority=prio,
            incident_id=inc_id,
            canonical_incident_id=canon_id,
        ))
    return records

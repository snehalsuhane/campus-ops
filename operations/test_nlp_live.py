from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from operations.classifier import get_curated_seed_dataset
from operations.nlp_live import load_csv, suggest, train


class LiveNlpTests(SimpleTestCase):
    def test_bundled_csv_has_valid_independent_incidents(self):
        from django.conf import settings
        records = load_csv(Path(settings.BASE_DIR) / 'datasets' / 'complaints_synthetic.csv')
        self.assertEqual(len(records), 72)
        self.assertEqual(len({record.canonical_incident_id for record in records}), 72)

    def test_trained_model_returns_versioned_advisory_prediction(self):
        with TemporaryDirectory() as directory, patch('operations.nlp_live.MODEL_PATH', Path(directory) / 'model.joblib'):
            version, metrics = train(get_curated_seed_dataset())
            prediction = suggest('AC not working', 'The room AC is not cooling and I feel hot.')
            self.assertEqual(prediction['model_version'], version)
            self.assertEqual(prediction['category'], 'hvac')
            self.assertIn(prediction['priority'], ['normal', 'urgent', 'critical'])
            self.assertTrue(prediction['needs_review'])
            self.assertEqual(metrics['held_out_count'], 11)
            self.assertGreater(metrics['hybrid_category']['accuracy'], metrics['category']['accuracy'])
            self.assertGreater(metrics['hybrid_priority']['accuracy'], metrics['priority']['accuracy'])
            self.assertEqual(metrics['hybrid_priority']['critical_recall'], 1.0)

    def test_missing_model_does_not_block_submission(self):
        with TemporaryDirectory() as directory, patch('operations.nlp_live.MODEL_PATH', Path(directory) / 'missing.joblib'):
            self.assertIsNone(suggest('AC broken', 'The room is too hot.'))

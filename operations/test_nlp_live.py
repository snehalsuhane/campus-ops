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

    def test_trained_model_returns_versioned_prediction(self):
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

    def test_missing_model_uses_bundled_classifier(self):
        with TemporaryDirectory() as directory, patch('operations.nlp_live.MODEL_PATH', Path(directory) / 'missing.joblib'):
            prediction = suggest('AC broken', 'The room is too hot.')
            self.assertIn('bundled', prediction['model_version'])
            self.assertEqual(prediction['category'], 'hvac')
            self.assertEqual(prediction['priority'], 'normal')

    def test_live_labels_for_hazards_disruptions_and_routine_repairs(self):
        cases = [
            ('Sparks at plug', 'The socket emits sparks when used.', 'electrical', 'critical'),
            ('AC sparking', 'The room air conditioner is sparking.', 'hvac', 'critical'),
            ('Passengers trapped', 'Two people are trapped inside the elevator.', 'safety', 'critical'),
            ('Exposed live wire', 'A bare wire is beside the washbasin.', 'electrical', 'critical'),
            ('Scalding tap', 'Scalding water from the tap burned my hand.', 'plumbing', 'critical'),
            ('Pipe spraying water', 'Water is spraying onto a live electrical panel.', None, 'critical'),
            ('Fire exit blocked', 'The fire exit is jammed shut.', 'safety', 'critical'),
            ('No hostel water', 'There is no water on the entire floor.', 'plumbing', 'urgent'),
            ('Supply pipe burst', 'The main supply pipe has burst.', 'plumbing', 'urgent'),
            ('Power outage', 'The whole hostel wing is without power.', 'electrical', 'urgent'),
            ('Laboratory outage', 'The laboratory has no electricity for experiments.', None, 'urgent'),
            ('Dark staircase tonight', 'The staircase is dark at night; the lights have failed.', 'lighting', 'urgent'),
            ('Server AC failed', 'The server room air conditioner has failed.', 'hvac', 'urgent'),
            ('Fire extinguisher empty', 'The extinguisher gauge is in the red.', 'safety', 'urgent'),
            ('Lamp failed', 'One desk lamp stopped working.', 'lighting', 'normal'),
            ('AC not cooling', 'The air conditioner is blowing warm air.', 'hvac', 'normal'),
            ('Dripping tap', 'The tap drips slowly into the sink.', 'plumbing', 'normal'),
            ('Fire extinguisher sign', 'The extinguisher location sign is missing.', 'safety', 'normal'),
            ('Smoke detector battery', 'The smoke detector needs a battery replacement.', 'safety', 'normal'),
            ('Emergency exit sign unlit', 'The exit signage light needs a new bulb.', 'lighting', 'urgent'),
            ('Fire exit inspection tag', 'The fire exit is not blocked; its inspection tag is missing.', 'safety', 'normal'),
            ('Socket loose', 'There is no smoke or sparks; the socket cover is loose.', 'electrical', 'normal'),
            ('Fan noise', 'The fan is not sparking and needs cleaning.', 'hvac', 'normal'),
            ('Socket smoke', 'No sparks, but smoke is coming from the socket.', 'electrical', 'critical'),
            ('Office carpet', 'The office carpet needs cleaning.', 'other', 'normal'),
        ]
        with TemporaryDirectory() as directory, patch('operations.nlp_live.MODEL_PATH', Path(directory) / 'missing.joblib'):
            for title, description, category, priority in cases:
                with self.subTest(title=title):
                    prediction = suggest(title, description)
                    self.assertEqual(prediction['priority'], priority)
                    if category:
                        self.assertEqual(prediction['category'], category)

    def test_unavailable_classifier_returns_no_prediction(self):
        with patch('operations.nlp_live.MODEL_PATH', Path('/nonexistent/model.joblib')), patch(
            'operations.nlp_live._bundled_model', side_effect=ValueError('Bad training examples')
        ):
            self.assertIsNone(suggest('Lamp broken', 'One lamp is out.'))

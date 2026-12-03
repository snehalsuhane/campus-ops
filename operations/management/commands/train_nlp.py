"""Train the live hybrid classifier on the curated campus examples."""

import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from operations.classifier import get_curated_seed_dataset
from operations.nlp_live import load_csv
from operations.nlp_live import train


class Command(BaseCommand):
    help = 'Train and evaluate the live hybrid NLP classifier.'

    def add_arguments(self, parser):
        parser.add_argument('--csv', default=str(Path(settings.BASE_DIR) / 'datasets' / 'complaints_synthetic.csv'),
                            help='Additional labeled CSV examples; defaults to the bundled synthetic set.')
        parser.add_argument('--output-csv', default=str(Path(settings.BASE_DIR) / 'data' / 'nlp_holdout_results.csv'),
                            help='Where to write held-out predictions for manual review.')

    def handle(self, *args, **options):
        records = get_curated_seed_dataset()
        if options['csv']:
            additional = load_csv(options['csv'])
            existing_incidents = {record.canonical_incident_id for record in records}
            if any(record.canonical_incident_id in existing_incidents for record in additional):
                raise ValueError('CSV incident IDs must not overlap the curated examples.')
            records += additional
        version, metrics = train(records, output_csv=options['output_csv'])
        self.stdout.write(json.dumps({'model_version': version, 'metrics': metrics,
                                      'holdout_csv': options['output_csv']}, indent=2))

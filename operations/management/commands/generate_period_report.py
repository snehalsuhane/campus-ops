"""Management command: generate a period report or raw data export.

Usage:
    python manage.py generate_period_report --type monthly_service --format csv
    python manage.py generate_period_report --type raw_complaints --format json --actor coordinator
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from operations.models import ReportRun
from operations.services import ApiError, create_report_run, execute_report_run


class Command(BaseCommand):
    help = 'Generate a period metrics report or ledger export.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--type',
            default='monthly_service',
            choices=[k for k, _ in ReportRun.REPORT_TYPES],
            help='Type of report to generate (default: monthly_service).',
        )
        parser.add_argument(
            '--format',
            default='csv',
            choices=['csv', 'json'],
            help='Export file format: csv or json (default: csv).',
        )
        parser.add_argument(
            '--actor',
            default='coordinator',
            help='Username of the staff account requesting the export (default: coordinator).',
        )
        parser.add_argument('--start-date', help='Filter start date (YYYY-MM-DD).')
        parser.add_argument('--end-date', help='Filter end date (YYYY-MM-DD).')
        parser.add_argument('--location-id', type=int, help='Optional location ID filter.')
        parser.add_argument('--category', help='Optional category filter.')

    def handle(self, *args, **options):
        username = options['actor']
        try:
            user = get_user_model().objects.get(username=username)
        except get_user_model().DoesNotExist:
            raise CommandError(f'User "{username}" does not exist.')

        params = {}
        if options.get('start_date'):
            params['start_date'] = options['start_date']
        if options.get('end_date'):
            params['end_date'] = options['end_date']
        if options.get('location_id'):
            params['location_id'] = options['location_id']
        if options.get('category'):
            params['category'] = options['category']

        try:
            run = create_report_run(
                user,
                report_type=options['type'],
                export_format=options['format'],
                parameters=params,
            )
            run = execute_report_run(run.pk)
        except ApiError as e:
            raise CommandError(str(e))

        if run.status == 'completed':
            self.stdout.write(
                self.style.SUCCESS(
                    f'Report #{run.pk} generated successfully: {run.file_path} '
                    f'({run.row_count} rows, {run.file_size_bytes} bytes)'
                )
            )
        else:
            self.stdout.write(
                self.style.ERROR(
                    f'Report #{run.pk} failed: {run.error_message}'
                )
            )

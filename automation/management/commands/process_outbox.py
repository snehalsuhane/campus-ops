"""management/commands/process_outbox.py

Run the notification outbox processor once (for local dev without Celery).

Usage:
    python manage.py process_outbox
    python manage.py process_outbox --batch 100
"""
from django.core.management.base import BaseCommand
from automation.tasks import process_outbox


class Command(BaseCommand):
    help = 'Process pending notification outbox rows and attempt delivery.'

    def add_arguments(self, parser):
        parser.add_argument('--batch', type=int, default=50,
                            help='Maximum number of outbox rows to process (default: 50).')

    def handle(self, *args, **options):
        result = process_outbox(batch_size=options['batch'])
        self.stdout.write(
            f"Outbox run complete: {result['processed']} processed, "
            f"{result['sent']} sent, {result['failed']} failed."
        )

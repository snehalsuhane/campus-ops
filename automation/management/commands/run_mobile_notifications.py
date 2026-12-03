"""Continuously deliver local in-app outbox events without sending email."""
import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from automation.tasks import process_outbox


class Command(BaseCommand):
    help = 'Deliver in-app notifications continuously for local Android clients.'

    def add_arguments(self, parser):
        parser.add_argument('--interval', type=float, default=2.0)
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        interval = max(1.0, options['interval'])
        self.stdout.write('CampusOps local notification worker started (in-app only).')
        try:
            while True:
                close_old_connections()
                counts = process_outbox(batch_size=100, channels=['inapp'])
                if counts['processed']:
                    self.stdout.write(f"Notifications: {counts['sent']} delivered, {counts['failed']} failed.")
                if options['once']:
                    return
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write('Local notification worker stopped.')

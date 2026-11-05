"""management/commands/sweep_overdue.py

Run the overdue escalation sweep once (for local dev without Celery beat).

Usage:
    python manage.py sweep_overdue
"""
from django.core.management.base import BaseCommand
from automation.tasks import sweep_overdue


class Command(BaseCommand):
    help = 'Scan for overdue work orders and generate escalation events.'

    def handle(self, *args, **options):
        result = sweep_overdue()
        self.stdout.write(
            f"Sweep complete: {result['ack_escalations']} ack escalations, "
            f"{result['resolution_escalations']} resolution escalations."
        )

"""Management command: generate pending maintenance occurrences.

Usage:
    python manage.py generate_maintenance

Can be run via cron or called manually during development.
"""
from django.core.management.base import BaseCommand
from automation.tasks import generate_maintenance_occurrences


class Command(BaseCommand):
    help = 'Generate pending maintenance occurrences for all active schedules.'

    def handle(self, *args, **options):
        result = generate_maintenance_occurrences()
        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {result['schedules_checked']} schedules checked, "
                f"{result['occurrences_created']} occurrences created, "
                f"{result['errors']} errors."
            )
        )


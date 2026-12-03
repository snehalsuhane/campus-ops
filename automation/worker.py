"""Single-process staging scheduler with a heartbeat that reflects task failures."""
import logging
import os
import time

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campusops.settings')

import django
django.setup()

from django.utils import timezone
from automation.tasks import (
    generate_maintenance_occurrences, generate_scheduled_reports,
    process_outbox, sweep_overdue,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
HEARTBEAT = '/tmp/campusops-worker-healthy'


def run_once():
    results = {
        'outbox': process_outbox(),
        'overdue': sweep_overdue(),
        'maintenance': generate_maintenance_occurrences(),
        'reports': generate_scheduled_reports(),
    }
    errors = sum(value.get('errors', 0) for value in results.values())
    errors += results['outbox'].get('failed', 0)
    if errors:
        logger.error('Worker cycle failed: %s', results)
        return False
    logger.info('Worker cycle complete: %s', results)
    with open(HEARTBEAT, 'w', encoding='utf-8') as marker:
        marker.write(timezone.now().isoformat())
    return True


if __name__ == '__main__':
    while True:
        try:
            run_once()
        except Exception:
            logger.exception('Worker cycle crashed; it will retry after the interval')
        time.sleep(60)

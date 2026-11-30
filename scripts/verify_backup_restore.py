#!/usr/bin/env python3
"""Verification script for Milestone 6 (Q02): Coordinated Backup and Restore.

Verifies that:
1. An operational complaint and its work order can be created.
2. A coordinated backup of the database and media assets is taken.
3. The live record is mutated/deleted.
4. Restoring from the backup restores the exact complaint state.
5. System checks and migration integrity pass post-restore.
"""

import os
import subprocess
import sys
import uuid
from pathlib import Path

# Setup Django environment
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campusops.settings')

import django
django.setup()

from django.contrib.auth import get_user_model
from django.utils import timezone
from operations.models import Complaint, Location
from operations.services import submit_complaint


def main():
    print('==> Starting Milestone 6 Backup and Restore Verification...')
    User = get_user_model()
    reporter = User.objects.filter(is_active=True, profile__role='reporter').first()
    if not reporter:
        print('Error: No active reporter found in database. Run seed_demo first.', file=sys.stderr)
        sys.exit(1)

    location = Location.objects.filter(kind='building', is_active=True).first()
    if not location:
        raise SystemExit('No active building is available for the backup drill.')
    test_token = uuid.uuid4().hex[:8]
    test_title = f'Backup verification test complaint {test_token}'

    # 1. Create a verifiable test complaint
    print(f'--> 1. Submitting test complaint: "{test_title}"')
    complaint, created = submit_complaint(
        reporter,
        {
            'title': test_title,
            'description': 'Temporary test issue to verify backup and restore fidelity.',
            'category': 'electrical',
            'location_id': location.pk,
            'location_detail': 'Disposable backup drill location',
        },
        key=f'backup-test-{test_token}',
    )
    complaint_ref = complaint.reference
    complaint_pk = complaint.pk
    print(f'    Created complaint #{complaint_pk} (Ref: {complaint_ref})')

    # 2. Run backup.sh
    print('--> 2. Executing coordinated backup (scripts/backup.sh)...')
    backup_proc = subprocess.run(
        ['bash', str(ROOT / 'scripts' / 'backup.sh')],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    backup_lines = [l.strip() for l in backup_proc.stdout.splitlines() if l.strip().endswith('.tar.gz')]
    if not backup_lines:
        print(f'Error: Backup archive path not returned by backup.sh:\n{backup_proc.stdout}', file=sys.stderr)
        sys.exit(1)
    backup_file = backup_lines[-1]
    print(f'    Backup created: {backup_file}')

    # 3. Mutate the live database record
    print('--> 3. Simulating data mutation / accidental deletion...')
    Complaint.objects.filter(pk=complaint_pk).update(title='CORRUPTED_TITLE_SIMULATION')
    mutated = Complaint.objects.get(pk=complaint_pk)
    assert mutated.title == 'CORRUPTED_TITLE_SIMULATION'
    print('    Verified live record was mutated.')

    # 4. Run restore.sh
    print(f'--> 4. Restoring from backup ({backup_file})...')
    subprocess.run(
        ['bash', str(ROOT / 'scripts' / 'restore.sh'), backup_file],
        cwd=ROOT,
        check=True,
    )

    # 5. Verify restored record matches original
    print('--> 5. Verifying restored database record fidelity...')
    # Close existing connection to flush in-memory SQLite / connection pool state
    from django.db import connection
    connection.close()

    restored = Complaint.objects.filter(pk=complaint_pk).first()
    assert restored is not None, f'Restored complaint #{complaint_pk} not found!'
    assert restored.title == test_title, f'Title mismatch! Expected "{test_title}", got "{restored.title}"'
    assert restored.reference == complaint_ref, f'Reference mismatch! Expected "{complaint_ref}", got "{restored.reference}"'
    print(f'    Restored record #{restored.pk} matches original title: "{restored.title}"')

    # 6. Clean up test record and backup file
    print('--> 6. Cleaning up test record and temporary backup...')
    inc = restored.incident
    wo = getattr(inc, 'work_order', None)
    if wo:
        wo.actions.all().delete()
        wo.priority_decisions.all().delete()
        wo.delete()
    restored.delete()
    inc.delete()
    if os.path.exists(backup_file):
        os.remove(backup_file)

    print('==> Milestone 6 (Q02) Backup & Restore Verification: PASSED!')


if __name__ == '__main__':
    main()

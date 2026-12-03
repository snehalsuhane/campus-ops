"""Exercise upgrades from both released branches while preserving stored records."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class MergeMigrationTests(TransactionTestCase):
    latest = [('operations', '0007_merge_fork_and_upstream')]

    def tearDown(self):
        MigrationExecutor(connection).migrate(self.latest)
        super().tearDown()

    def upgrade_from(self, migration):
        executor = MigrationExecutor(connection)
        executor.migrate([('operations', '0003_m4_foundation')])
        executor = MigrationExecutor(connection)
        target = [('operations', migration)]
        executor.migrate(target)
        apps = executor.loader.project_state(target).apps
        user = apps.get_model('auth', 'User').objects.create(username='migration-user')
        location = apps.get_model('operations', 'Location').objects.create(
            name='Preserved location', kind='room',
        )
        incident = apps.get_model('operations', 'Incident').objects.create()
        complaint = apps.get_model('operations', 'Complaint').objects.create(
            reference='MIGRATION-KEEP', reporter_id=user.pk, incident_id=incident.pk,
            title='Preserve this complaint', description='Existing operational record',
            location_id=location.pk, category='lighting', idempotency_key='keep-me',
            payload_hash='existing-hash',
        )
        order = apps.get_model('operations', 'WorkOrder').objects.create(
            incident_id=incident.pk, revision=7,
            acknowledgement_due=timezone.now(), resolution_due=timezone.now(),
        )
        notification = apps.get_model('operations', 'Notification').objects.create(
            recipient_id=user.pk, message='Preserve this notification', event_type='TEST',
        )
        if migration == '0005_notification_event_identity':
            outbox = apps.get_model('operations', 'NotificationOutbox').objects.create(
                recipient_id=user.pk, channel='inapp', event_type='TEST',
            )
            notification.source_outbox_id = outbox.pk
            notification.save()
        else:
            report = apps.get_model('operations', 'ReportRun').objects.create(
                requested_by_id=user.pk, report_type='monthly_service',
                parameters={'preserved': True},
            )
            complaint.location_detail = 'Existing room detail'
            complaint.equipment_detail = 'Existing equipment detail'
            complaint.save()

        executor = MigrationExecutor(connection)
        executor.migrate(self.latest)
        apps = executor.loader.project_state(self.latest).apps
        saved = apps.get_model('operations', 'Complaint').objects.get(pk=complaint.pk)
        self.assertEqual(saved.reference, 'MIGRATION-KEEP')
        self.assertEqual(saved.payload_hash, 'existing-hash')
        self.assertEqual(apps.get_model('operations', 'WorkOrder').objects.get(pk=order.pk).revision, 7)
        saved_notification = apps.get_model('operations', 'Notification').objects.get(pk=notification.pk)
        self.assertEqual(saved_notification.message, 'Preserve this notification')
        if migration == '0005_notification_event_identity':
            self.assertEqual(saved_notification.source_outbox_id, outbox.pk)
        else:
            self.assertEqual(saved.location_detail, 'Existing room detail')
            self.assertEqual(saved.equipment_detail, 'Existing equipment detail')
            self.assertEqual(
                apps.get_model('operations', 'ReportRun').objects.get(pk=report.pk).parameters,
                {'preserved': True},
            )
        with connection.cursor() as cursor:
            indexes = connection.introspection.get_constraints(cursor, 'operations_workorder')
        self.assertIn('operations__asset_i_086a23_idx', indexes)
        self.assertNotIn('operations__asset_id_state_idx', indexes)
        field = apps.get_model('operations', 'MaintenanceFinding')._meta.get_field('checklist_result')
        self.assertEqual(field.remote_field.related_name, 'finding_records')

    def test_upgrade_from_fork_preserves_complaints_and_notification_identity(self):
        self.upgrade_from('0005_notification_event_identity')

    def test_upgrade_from_upstream_preserves_complaints_and_reports(self):
        self.upgrade_from('0006_complaint_equipment_detail')

import io
import json
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from automation.tasks import process_outbox
from .models import (
    Complaint, Location, Notification, NotificationOutbox, Profile,
    ResponsibilityMapping, StaffScope, WorkOrder,
)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MobileNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {}
        cls.room = Location.objects.create(name='Mobile test room', kind='room')
        for name, role in [('reporter', 'reporter'), ('other', 'reporter'),
                           ('engineer', 'engineer'), ('technician', 'technician')]:
            user = get_user_model().objects.create_user(name)
            Profile.objects.create(user=user, role=role)
            cls.users[name] = user
            if role != 'reporter':
                StaffScope.objects.create(user=user, location=cls.room)
        ResponsibilityMapping.objects.create(location=cls.room, category='lighting', owner=cls.users['engineer'])

    def complaint(self):
        self.client.force_login(self.users['reporter'])
        response = self.client.post('/api/complaints', json.dumps({
            'title': 'Mobile notification test light', 'description': 'The room light requires a repair.',
            'location_id': self.room.pk, 'category': 'lighting',
        }), content_type='application/json', HTTP_IDEMPOTENCY_KEY='mobile-notification-test')
        self.assertEqual(response.status_code, 201, response.content)
        return Complaint.objects.get(pk=response.json()['complaint']['id'])

    def act(self, complaint, action, actor='engineer', **extra):
        self.client.force_login(self.users[actor])
        revision = WorkOrder.objects.get(incident=complaint.incident).revision
        response = self.client.post(f'/api/complaints/{complaint.pk}', json.dumps({
            'action': action, 'revision': revision, 'note': 'Mobile notification workflow test.', **extra,
        }), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)

    def test_feed_requires_login_and_is_scoped_with_bootstrap(self):
        self.assertEqual(self.client.get('/api/mobile/notifications').status_code, 401)
        user = self.users['engineer']
        old = Notification.objects.create(recipient=user, event_type='TEST', message='Old alert')
        self.client.force_login(user)
        baseline = self.client.get('/api/mobile/notifications').json()
        self.assertEqual(baseline, {'user_id': user.pk, 'cursor': old.pk, 'results': []})
        new = Notification.objects.create(recipient=user, event_type='TEST', message='New alert')
        Notification.objects.create(recipient=self.users['other'], event_type='TEST', message='Private other account')
        response = self.client.get('/api/mobile/notifications', {'account_id': user.pk, 'after': old.pk}).json()
        self.assertEqual([n['id'] for n in response['results']], [new.pk])
        self.assertEqual(response['cursor'], new.pk)
        self.assertFalse(Notification.objects.get(pk=new.pk).read)

    def test_feed_catches_up_in_order_and_account_change_resets_cursor(self):
        user = self.users['engineer']
        Notification.objects.bulk_create([
            Notification(recipient=user, event_type='TEST', message=f'Alert {i}') for i in range(105)
        ])
        self.client.force_login(user)
        first = self.client.get('/api/mobile/notifications', {'account_id': user.pk, 'after': 0}).json()
        self.assertEqual(len(first['results']), 100)
        self.assertEqual([n['id'] for n in first['results']], sorted(n['id'] for n in first['results']))
        second = self.client.get('/api/mobile/notifications', {'account_id': user.pk, 'after': first['cursor']}).json()
        self.assertEqual(len(second['results']), 5)
        changed = self.client.get('/api/mobile/notifications', {'account_id': self.users['other'].pk, 'after': 999999}).json()
        self.assertEqual(changed['results'], [])
        self.assertEqual(changed['cursor'], second['cursor'])
        for invalid in ['-1', 'invalid']:
            self.assertEqual(self.client.get('/api/mobile/notifications', {'account_id': user.pk, 'after': invalid}).status_code, 400)

    def test_reassignment_to_same_person_delivers_each_new_event(self):
        complaint = self.complaint()
        self.act(complaint, 'assign', assignee_id=self.users['engineer'].pk)
        self.act(complaint, 'assign', assignee_id=self.users['technician'].pk)
        self.act(complaint, 'assign', assignee_id=self.users['engineer'].pk)
        self.act(complaint, 'assign', assignee_id=self.users['technician'].pk)
        process_outbox(channels=['inapp'])
        process_outbox(channels=['inapp'])
        self.assertEqual(Notification.objects.filter(recipient=self.users['engineer'], event_type='WORK_ORDER_ASSIGNED').count(), 3)
        self.assertEqual(Notification.objects.filter(recipient=self.users['technician'], event_type='WORK_ORDER_ASSIGNED').count(), 2)

    def test_public_progress_notifies_reporter_but_private_notes_do_not(self):
        complaint = self.complaint()
        self.act(complaint, 'acknowledge')
        self.act(complaint, 'start')
        self.act(complaint, 'note', note='Private staff note', internal=True)
        self.act(complaint, 'note', note='First public update')
        self.act(complaint, 'note', note='Second public update')
        process_outbox(channels=['inapp'])
        alerts = Notification.objects.filter(recipient=self.users['reporter'], event_type='WORK_ORDER_UPDATED')
        self.assertEqual(alerts.count(), 4)
        self.assertFalse(alerts.filter(message__icontains='Private staff note').exists())

    def test_resolution_alerts_survive_reopening_and_second_repair(self):
        complaint = self.complaint()
        for step in ['acknowledge', 'start', 'resolve']:
            self.act(complaint, step)
        self.act(complaint, 'verify', actor='reporter')
        self.act(complaint, 'reopen', actor='reporter')
        for step in ['acknowledge', 'start', 'resolve']:
            self.act(complaint, step)
        process_outbox(channels=['inapp'])
        self.assertEqual(Notification.objects.filter(recipient=self.users['reporter'], event_type='RESOLUTION_REQUESTED').count(), 2)
        self.assertEqual(Notification.objects.filter(recipient=self.users['engineer'], event_type='REPAIR_VERIFIED').count(), 1)

    def test_local_worker_does_not_send_email_and_retries_do_not_duplicate(self):
        self.complaint()
        # TestCase owns this transaction; the standalone worker normally owns its connection.
        with patch('automation.management.commands.run_mobile_notifications.close_old_connections'):
            call_command('run_mobile_notifications', once=True, stdout=io.StringIO())
        self.assertTrue(NotificationOutbox.objects.filter(channel='email', status='pending').exists())
        item = NotificationOutbox.objects.get(channel='inapp', event_type='WORK_ORDER_ASSIGNED')
        original = Notification.objects.get(source_outbox=item)
        item.status = 'pending'
        item.save(update_fields=['status'])
        process_outbox(channels=['inapp'])
        self.assertEqual(Notification.objects.get(source_outbox=item).pk, original.pk)

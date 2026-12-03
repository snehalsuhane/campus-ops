import io
import json
import tempfile
from datetime import timedelta
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from .models import ActionLog, Asset, Attachment, Complaint, Location, PriorityDecision, Profile, ResponsibilityMapping, StaffScope, WorkOrder
from .services import close_unverified


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {}
        for username, role in [('reporter', 'reporter'), ('other_reporter', 'reporter'), ('engineer', 'engineer'),
                               ('technician', 'technician'), ('coordinator', 'coordinator'), ('outside', 'engineer')]:
            user = get_user_model().objects.create_user(username, password='test-password', first_name=username.title())
            Profile.objects.create(user=user, role=role)
            cls.users[username] = user
        cls.campus = Location.objects.create(name='Campus', kind='campus')
        cls.building = Location.objects.create(name='Hostel', kind='building', parent=cls.campus)
        cls.room = Location.objects.create(name='Room 1', kind='room', parent=cls.building)
        cls.other_building = Location.objects.create(name='Other block', kind='building', parent=cls.campus)
        cls.other_room = Location.objects.create(name='Room 2', kind='room', parent=cls.other_building)
        for username in ['engineer', 'technician']:
            StaffScope.objects.create(user=cls.users[username], location=cls.building)
        StaffScope.objects.create(user=cls.users['coordinator'], location=cls.campus)
        StaffScope.objects.create(user=cls.users['outside'], location=cls.other_building)
        ResponsibilityMapping.objects.create(location=cls.building, category='lighting', owner=cls.users['engineer'])
        cls.asset = Asset.objects.create(name='Light', code='L-1', location=cls.room, category='lighting')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.temp.name)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)
        self.addCleanup(self.temp.cleanup)
        self.client.force_login(self.users['reporter'])

    def create(self, key='submission-1', **updates):
        data = {'title': 'Ceiling light not working', 'description': 'The light stopped working this morning.',
                'category': 'lighting', 'location_id': self.room.pk}
        data.update(updates)
        response = self.client.post('/api/complaints', json.dumps(data), content_type='application/json', HTTP_IDEMPOTENCY_KEY=key)
        return response

    def action(self, complaint, action, user='engineer', **fields):
        self.client.force_login(self.users[user])
        revision = WorkOrder.objects.get(incident_id=complaint.incident_id).revision
        data = {'action': action, 'revision': revision, **fields}
        return self.client.post(f'/api/complaints/{complaint.pk}', json.dumps(data), content_type='application/json')

    def record(self):
        self.assertEqual(self.create().status_code, 201)
        return Complaint.objects.first()

    def test_complete_journey_and_reporter_verification(self):
        c = self.record()
        for action in ['acknowledge', 'start', 'resolve']:
            r = self.action(c, action, note='Replaced the light and checked operation.')
            self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.action(c, 'verify', 'reporter').status_code, 200)
        order = WorkOrder.objects.get(incident=c.incident)
        self.assertEqual(order.state, 'closed')
        self.assertIsNotNone(order.acknowledged_at)
        self.assertIsNotNone(order.resolved_at)
        self.assertIsNotNone(order.closed_at)
        self.assertEqual(list(order.actions.values_list('action', flat=True)), ['submitted', 'prioritised', 'assigned', 'acknowledge', 'start', 'resolve', 'verify'])

    def test_retry_creates_only_one_report(self):
        self.assertEqual(self.create().status_code, 201)
        self.assertEqual(self.create().status_code, 200)
        self.assertEqual(Complaint.objects.count(), 1)
        self.assertEqual(WorkOrder.objects.count(), 1)

    def test_retry_key_rejects_changed_payload(self):
        self.create()
        self.assertEqual(self.create(title='A different lighting issue').status_code, 409)

    def test_submission_requires_key(self):
        self.assertEqual(self.create(key='').status_code, 400)

    def test_another_reporter_cannot_read_detail(self):
        c = self.record()
        self.client.force_login(self.users['other_reporter'])
        self.assertEqual(self.client.get(f'/api/complaints/{c.pk}').status_code, 404)
        self.assertEqual(self.client.get('/api/complaints').json()['count'], 0)
        self.assertEqual(self.client.get('/api/dashboard').json()['total'], 0)

    def test_outside_engineer_cannot_see_or_act(self):
        c = self.record()
        self.assertEqual(self.action(c, 'acknowledge', 'outside').status_code, 404)
        self.assertEqual(self.client.get('/api/complaints').json()['count'], 0)

    def test_unassigned_technician_has_no_access(self):
        c = self.record()
        self.assertEqual(self.action(c, 'acknowledge', 'technician').status_code, 404)

    def test_assigned_technician_can_complete_work(self):
        c = self.record()
        r = self.action(c, 'assign', assignee_id=self.users['technician'].pk, note='Please inspect the fitting.')
        self.assertEqual(r.status_code, 200)
        for action in ['acknowledge', 'start', 'resolve']:
            self.assertEqual(self.action(c, action, 'technician', note='Repaired and checked.').status_code, 200)
        self.assertEqual(self.action(c, 'verify', 'reporter').status_code, 200)

    def test_cannot_assign_to_staff_outside_scope(self):
        c = self.record()
        self.assertEqual(self.action(c, 'assign', assignee_id=self.users['outside'].pk, note='Inspect please.').status_code, 400)

    def test_reporter_cannot_assign_or_act(self):
        c = self.record()
        self.assertEqual(self.action(c, 'acknowledge', 'reporter').status_code, 403)
        self.assertEqual(self.action(c, 'assign', 'reporter', assignee_id=self.users['engineer'].pk, note='Assign').status_code, 403)

    def test_staff_report_outside_scope_has_only_reporter_access(self):
        self.client.force_login(self.users['technician'])
        response = self.create(location_id=self.other_room.pk)
        self.assertEqual(response.status_code, 201)
        c = Complaint.objects.first()
        self.assertEqual(self.client.get(f'/api/complaints/{c.pk}').status_code, 200)
        self.assertEqual(self.action(c, 'acknowledge', 'technician').status_code, 403)
        WorkOrder.objects.filter(incident=c.incident).update(state='resolved', resolved_at=timezone.now())
        ActionLog.objects.create(work_order=c.incident.work_order, actor=self.users['outside'], action='note', internal=True, note='INTERNAL_OUTSIDE_TEAM')
        self.client.force_login(self.users['technician'])
        self.assertNotIn('INTERNAL_OUTSIDE_TEAM', self.client.get(f'/api/complaints/{c.pk}').content.decode())
        self.assertEqual(self.action(c, 'verify', 'technician').status_code, 200)

    def test_invalid_transition_does_not_change_record(self):
        c = self.record()
        self.assertEqual(self.action(c, 'resolve', note='Fixed').status_code, 400)
        self.assertEqual(WorkOrder.objects.get(incident=c.incident).revision, 0)

    def test_resolution_requires_summary(self):
        c = self.record()
        self.action(c, 'acknowledge')
        self.action(c, 'start')
        self.assertEqual(self.action(c, 'resolve').status_code, 400)

    def test_staff_cannot_verify_for_reporter(self):
        c = self.record()
        self.action(c, 'acknowledge'); self.action(c, 'start'); self.action(c, 'resolve', note='Fixed and checked.')
        self.assertEqual(self.action(c, 'verify').status_code, 403)

    def test_reopen_retains_history_and_deadlines(self):
        c = self.record()
        before = WorkOrder.objects.get(incident=c.incident).resolution_due
        self.action(c, 'acknowledge'); self.action(c, 'start'); self.action(c, 'resolve', note='Fixed.'); self.action(c, 'verify', 'reporter')
        self.assertEqual(self.action(c, 'reopen', 'reporter', note='The light stopped working again.').status_code, 200)
        order = WorkOrder.objects.get(incident=c.incident)
        self.assertEqual(order.state, 'assigned')
        self.assertEqual(order.resolution_due, before)
        self.assertIsNone(order.closed_at)
        self.assertIsNone(order.resolved_at)
        self.assertTrue(order.actions.filter(action='verify').exists())

    def test_private_notes_are_hidden_from_reporter(self):
        c = self.record()
        self.assertEqual(self.action(c, 'note', note='PRIVATE_VENDOR_DISCUSSION', internal=True).status_code, 200)
        self.assertIn('PRIVATE_VENDOR_DISCUSSION', self.client.get(f'/api/complaints/{c.pk}').content.decode())
        self.client.force_login(self.users['reporter'])
        self.assertNotIn('PRIVATE_VENDOR_DISCUSSION', self.client.get(f'/api/complaints/{c.pk}').content.decode())

    def test_stale_revision_rejected(self):
        c = self.record()
        self.action(c, 'acknowledge')
        response = self.client.post(f'/api/complaints/{c.pk}', json.dumps({'action': 'start', 'revision': 0}), content_type='application/json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(WorkOrder.objects.get(incident=c.incident).state, 'acknowledged')

    def test_no_response_policy_closure_is_audited_and_repeatable(self):
        c = self.record()
        self.action(c, 'acknowledge'); self.action(c, 'start'); self.action(c, 'resolve', note='Fixed and checked.')
        self.assertEqual(close_unverified(self.users['coordinator']), 0)
        WorkOrder.objects.filter(incident=c.incident).update(resolved_at=timezone.now() - timedelta(hours=73))
        self.assertEqual(close_unverified(self.users['coordinator']), 1)
        self.assertEqual(close_unverified(self.users['coordinator']), 0)
        self.assertEqual(WorkOrder.objects.get(incident=c.incident).state, 'closed')
        self.assertTrue(ActionLog.objects.filter(work_order__incident=c.incident, action='policy_close').exists())
        self.assertEqual(self.action(c, 'reopen', 'reporter', note='The issue still exists.').status_code, 200)

    def test_malformed_fields_return_validation_errors(self):
        self.assertEqual(self.create(category=[]).status_code, 400)
        self.assertEqual(self.create(title={'bad': 'value'}).status_code, 400)

    def test_missing_owner_goes_to_coordinator_queue(self):
        response = self.create(category='other')
        self.assertEqual(response.json()['complaint']['state'], 'submitted')
        self.assertIsNone(response.json()['complaint']['assignee'])
        self.client.force_login(self.users['coordinator'])
        self.assertEqual(self.client.get('/api/dashboard').json()['unassigned'], 1)

    def test_reported_safety_is_critical_with_reason(self):
        data = self.create(safety_concern=True).json()['complaint']
        self.assertEqual(data['priority'], 'critical')
        self.assertIn('safety', data['priority_reason'])

    def test_photo_scope_and_validation(self):
        stream = io.BytesIO()
        Image.new('RGB', (10, 10), 'green').save(stream, 'PNG')
        photo = SimpleUploadedFile('issue.png', stream.getvalue(), content_type='image/png')
        response = self.client.post('/api/complaints', {'title': 'A light fitting issue', 'description': 'The fitting is loose and needs checking.',
            'category': 'lighting', 'location_id': self.room.pk, 'photo': photo}, HTTP_IDEMPOTENCY_KEY='photo-report')
        self.assertEqual(response.status_code, 201, response.content)
        url = response.json()['complaint']['attachments'][0]['url']
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.users['other_reporter'])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.users['reporter'])
        bad = SimpleUploadedFile('fake.png', b'not a photo', content_type='image/png')
        response = self.client.post('/api/complaints', {'title': 'A light fitting issue', 'description': 'The fitting is loose and needs checking.',
            'category': 'lighting', 'location_id': self.room.pk, 'photo': bad}, HTTP_IDEMPOTENCY_KEY='bad-photo')
        self.assertEqual(response.status_code, 400)

    def test_asset_location_mismatch_rejected(self):
        self.assertEqual(self.create(location_id=self.other_room.pk, asset_id=self.asset.pk).status_code, 400)

    def test_overdue_counts_match_visible_records(self):
        c = self.record()
        WorkOrder.objects.filter(incident=c.incident).update(acknowledgement_due=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get('/api/dashboard').json()['overdue'], 1)

    def test_session_requires_login_and_logout_revokes_it(self):
        self.client.logout()
        self.assertEqual(self.client.get('/api/complaints').status_code, 401)
        self.assertIsNone(self.client.get('/api/session').json()['user'])
        response = self.client.post('/api/login', json.dumps({'username': 'reporter', 'password': 'test-password'}), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.client.post('/api/logout')
        self.assertEqual(self.client.get('/api/complaints').status_code, 401)

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.get('/api/session')
        data = json.dumps({'username': 'reporter', 'password': 'test-password'})
        self.assertEqual(client.post('/api/login', data, content_type='application/json').status_code, 403)
        token = client.cookies['csrftoken'].value
        self.assertEqual(client.post('/api/login', data, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_priority_filter_uses_latest_decision_and_combines_filters(self):
        complaint = self.record()
        order = complaint.incident.work_order
        PriorityDecision.objects.create(
            work_order=order, priority='urgent', source='engineer',
            actor=self.users['engineer'], reason='Service requires urgent attention.',
        )
        for priority, expected in [('normal', 0), ('urgent', 1), ('critical', 0)]:
            with self.subTest(priority=priority):
                response = self.client.get('/api/complaints', {
                    'priority': priority, 'state': order.state, 'category': 'lighting',
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['count'], expected)
        self.client.force_login(self.users['other_reporter'])
        self.assertEqual(self.client.get('/api/complaints', {'priority': 'urgent'}).json()['count'], 0)

    def test_normal_priority_filter_matches_fallback_without_decisions(self):
        complaint = self.record()
        PriorityDecision.objects.filter(work_order=complaint.incident.work_order).delete()
        response = self.client.get('/api/complaints', {'priority': 'normal'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 1)

    def test_filters_and_pagination(self):
        self.create()
        self.create('second-report', category='other')
        response = self.client.get('/api/complaints?category=lighting&q=Ceiling&page=100').json()
        self.assertEqual(response['count'], 1)
        self.assertEqual(response['page'], 1)

    def test_revoked_account_loses_access(self):
        user = self.users['reporter']; user.is_active = False; user.save()
        self.assertEqual(self.client.get('/api/complaints').status_code, 401)

    def test_seed_is_repeatable_and_does_not_reset_work(self):
        call_command('seed_demo', stdout=io.StringIO())
        before_count = Complaint.objects.count()
        c = Complaint.objects.filter(title='Water leaking below the washbasin').first()
        self.client.force_login(get_user_model().objects.get(username='engineer'))
        r = self.client.post(f'/api/complaints/{c.pk}', json.dumps({'action': 'acknowledge', 'revision': 0}), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        call_command('seed_demo', stdout=io.StringIO())
        self.assertEqual(Complaint.objects.count(), before_count)
        self.assertEqual(WorkOrder.objects.get(incident=c.incident).state, 'acknowledged')

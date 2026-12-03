import io
import json
import os
import tempfile
from datetime import date, timedelta
from unittest.mock import patch
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from automation.email_adapter import EmailDeliveryError
from .models import (
    ActionLog, Asset, Attachment, ChecklistResult, Complaint, DeliveryAttempt,
    EscalationEvent, Incident, Location, MaintenanceFinding, MaintenanceOccurrence,
    MaintenanceSchedule, Notification, NotificationOutbox, PriorityDecision,
    Profile, ReportRun, ResponsibilityMapping, StaffScope, WorkOrder,
)
from .services import (
    asset_history, calculate_period_metrics, close_unverified,
    create_maintenance_finding, descendants_and_self, link_incidents,
)
from automation.tasks import generate_maintenance_occurrences, process_outbox, sweep_overdue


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

    def test_legacy_safety_flag_does_not_control_priority(self):
        data = self.create(safety_concern=True).json()['complaint']
        self.assertEqual(data['priority'], 'normal')
        self.assertFalse(Complaint.objects.get(pk=data['id']).safety_concern)

    def test_explicit_hazard_remains_critical(self):
        with patch('operations.services.timezone.now', return_value=timezone.now()):
            data = self.create(title='Sparking AC unit', description='The AC unit is sparking and needs immediate attention.').json()['complaint']
        self.assertEqual(data['priority'], 'critical')
        order = WorkOrder.objects.get(incident_id=data['incident_id'])
        self.assertEqual(order.acknowledgement_due - order.incident.created_at, timedelta(minutes=15))
        self.assertEqual(order.resolution_due - order.incident.created_at, timedelta(hours=4))
        self.assertTrue(NotificationOutbox.objects.filter(work_order=order, event_type='CRITICAL_ALERT').exists())

    def test_nlp_priority_controls_decision_and_deadlines(self):
        from unittest.mock import patch
        suggestion = {'model_version': 'test-model', 'category': 'hvac', 'category_confidence': 0.7,
                      'category_source': 'ml_model', 'priority': 'urgent', 'priority_source': 'ml_model',
                      'priority_confidence': 0.85, 'needs_review': True}
        with patch('operations.nlp_live.suggest', return_value=suggestion), patch(
            'operations.services.timezone.now', return_value=timezone.now()
        ):
            data = self.create().json()['complaint']
        self.assertEqual(data['priority'], 'urgent')
        self.assertEqual(data['nlp_suggestion'], suggestion)
        self.assertEqual(Complaint.objects.get(pk=data['id']).nlp_suggestion, suggestion)
        order = WorkOrder.objects.get(incident_id=data['incident_id'])
        self.assertEqual(order.priority_decisions.first().rule_id, 'nlp-ml_model')
        self.assertEqual(order.acknowledgement_due - order.incident.created_at, timedelta(hours=2))
        self.assertEqual(order.resolution_due - order.incident.created_at, timedelta(hours=24))

    def test_nlp_failure_is_retryable_without_partial_records(self):
        with patch('operations.nlp_live.suggest', return_value=None):
            self.assertEqual(self.create().status_code, 503)
        self.assertFalse(Complaint.objects.exists())
        self.assertFalse(Incident.objects.exists())
        self.assertFalse(NotificationOutbox.objects.exists())
        self.assertEqual(self.create().status_code, 201)

    def test_retry_does_not_reclassify_or_duplicate_alerts(self):
        data = self.create(title='Smoke from socket', description='Smoke is pouring from the wall socket.').json()['complaint']
        count = NotificationOutbox.objects.count()
        with patch('operations.nlp_live.suggest', side_effect=AssertionError('Retry must use stored triage')):
            retry = self.create(title='Smoke from socket', description='Smoke is pouring from the wall socket.', safety_concern=True)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json()['complaint']['id'], data['id'])
        self.assertEqual(NotificationOutbox.objects.count(), count)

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

    def test_select_known_location_or_type_building_detail(self):
        known = self.create(key='known-room')
        self.assertEqual(known.status_code, 201)
        self.assertEqual(known.json()['complaint']['location_detail'], '')
        missing = self.create(key='missing-detail', location_id=self.other_building.pk)
        self.assertEqual(missing.status_code, 400)
        typed = self.create(key='typed-detail', location_id=self.other_building.pk,
                            location_detail='CSE office, second floor')
        self.assertEqual(typed.status_code, 201)
        self.assertEqual(typed.json()['complaint']['location_detail'], 'CSE office, second floor')
        self.other_building.is_active = False
        self.other_building.save(update_fields=['is_active'])
        self.assertEqual(self.create(key='retired', location_id=self.other_building.pk,
                                     location_detail='Office').status_code, 400)

    def test_category_routing_is_not_tied_to_mapping_building(self):
        StaffScope.objects.create(user=self.users['engineer'], location=self.campus)
        report = self.create(key='category-route', location_id=self.other_room.pk)
        self.assertEqual(report.status_code, 201)
        self.assertEqual(report.json()['complaint']['assignee']['id'], self.users['engineer'].pk)

    def test_staff_queues_and_duplicate_candidates_are_scoped(self):
        first = self.create(key='queue-a').json()['complaint']
        second = self.create(key='queue-b', title='Another ceiling light issue').json()['complaint']
        self.client.force_login(self.users['coordinator'])
        candidates = self.client.get(f"/api/incidents/{first['incident_id']}/candidates?q=Another")
        self.assertEqual(candidates.status_code, 200)
        self.assertEqual(candidates.json()['results'][0]['incident_id'], second['incident_id'])
        self.assertEqual(self.client.get('/api/complaints?queue=unassigned').status_code, 200)
        self.client.force_login(self.users['reporter'])
        self.assertEqual(self.client.get('/api/complaints?queue=unassigned').status_code, 403)
        self.assertEqual(self.client.get(f"/api/incidents/{first['incident_id']}/candidates").status_code, 403)

    def test_priority_filter_uses_latest_decision_on_sqlite(self):
        complaint = self.create(key='priority-query').json()['complaint']
        self.client.force_login(self.users['coordinator'])
        changed = self.client.post(f"/api/complaints/{complaint['id']}", json.dumps({
            'action': 'change_priority', 'revision': complaint['revision'],
            'new_priority': 'urgent', 'note': 'Service is disrupted.'
        }), content_type='application/json')
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.get('/api/complaints?priority=urgent').json()['count'], 1)
        self.assertEqual(self.client.get('/api/complaints?priority=normal').json()['count'], 0)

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
        self.assertTrue(Location.objects.filter(name='Engineering Department 1 (ED1)', is_active=True).exists())
        self.assertFalse(Location.objects.filter(name='Hostel A', is_active=True).exists())
        before_count = Complaint.objects.count()
        c = self.create(key='preserved-report').json()['complaint']
        call_command('seed_demo', stdout=io.StringIO())
        self.assertEqual(Complaint.objects.count(), before_count + 1)
        self.assertEqual(self.client.get(f"/api/complaints/{c['id']}").status_code, 200)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class Sprint5AMetricsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.coordinator = User.objects.create_user('coord5', password='password', first_name='Coordinator')
        Profile.objects.create(user=cls.coordinator, role='coordinator')
        cls.engineer = User.objects.create_user('eng5', password='password', first_name='Engineer')
        Profile.objects.create(user=cls.engineer, role='engineer')
        cls.reporter = User.objects.create_user('rep5', password='password', first_name='Reporter')
        Profile.objects.create(user=cls.reporter, role='reporter')

        cls.campus = Location.objects.create(name='Main Campus', kind='campus')
        cls.building_a = Location.objects.create(name='Block A', kind='building', parent=cls.campus)
        cls.room_a = Location.objects.create(name='Room A1', kind='room', parent=cls.building_a)
        cls.building_b = Location.objects.create(name='Block B', kind='building', parent=cls.campus)
        cls.room_b = Location.objects.create(name='Room B1', kind='room', parent=cls.building_b)

        StaffScope.objects.create(user=cls.coordinator, location=cls.campus)
        StaffScope.objects.create(user=cls.engineer, location=cls.building_a)
        ResponsibilityMapping.objects.create(location=cls.building_a, category='lighting', owner=cls.engineer)

    def test_report_run_model(self):
        run = ReportRun.objects.create(
            report_type='monthly_service',
            export_format='csv',
            parameters={'category': 'lighting'},
            requested_by=self.coordinator,
        )
        self.assertEqual(run.status, 'pending')
        self.assertEqual(str(run), 'Monthly SLA & Service Trends [CSV] - pending')

    def test_descendants_and_self(self):
        desc = descendants_and_self(self.campus.pk)
        self.assertIn(self.campus.pk, desc)
        self.assertIn(self.building_a.pk, desc)
        self.assertIn(self.room_a.pk, desc)
        self.assertIn(self.building_b.pk, desc)
        self.assertIn(self.room_b.pk, desc)

        room_desc = descendants_and_self(self.room_a.pk)
        self.assertEqual(room_desc, {self.room_a.pk})
        self.assertEqual(descendants_and_self(None), set())

    def test_metrics_deduplication_ratio_with_merged_incidents(self):
        from .services import submit_complaint, link_incidents
        c1, _ = submit_complaint(self.reporter, {
            'title': 'Light flicker 1', 'description': 'Flickering in corridor ceiling',
            'category': 'lighting', 'location_id': self.room_a.pk
        }, key='m5-c1')
        c2, _ = submit_complaint(self.reporter, {
            'title': 'Light flicker 2', 'description': 'Still flickering in corridor ceiling',
            'category': 'lighting', 'location_id': self.room_a.pk
        }, key='m5-c2')

        # Prior to merge: 2 complaints, 2 incidents
        metrics_before = calculate_period_metrics(self.coordinator)
        self.assertEqual(metrics_before['volume']['total_complaints'], 2)
        self.assertEqual(metrics_before['volume']['total_incidents'], 2)
        self.assertEqual(metrics_before['volume']['deduplication_ratio'], 1.0)

        # Merge incident 2 into incident 1
        link_incidents(self.coordinator, c1.incident_id, c2.incident_id, 'Duplicate reporting of same fitting')

        # After merge: 2 complaints, 1 canonical incident, ratio 2.0
        metrics_after = calculate_period_metrics(self.coordinator)
        self.assertEqual(metrics_after['volume']['total_complaints'], 2)
        self.assertEqual(metrics_after['volume']['total_incidents'], 1)
        self.assertEqual(metrics_after['volume']['deduplication_ratio'], 2.0)

    def test_metrics_medians_and_sla_compliance(self):
        from .services import submit_complaint
        c1, _ = submit_complaint(self.reporter, {
            'title': 'Fan issue', 'description': 'Fan stopped working completely',
            'category': 'lighting', 'location_id': self.room_a.pk
        }, key='m5-fan')
        wo1 = c1.incident.work_order
        now = timezone.now()
        start_time = now - timedelta(hours=10)
        Incident.objects.filter(pk=c1.incident_id).update(created_at=start_time)
        Complaint.objects.filter(pk=c1.pk).update(created_at=start_time)
        wo1.acknowledged_at = now - timedelta(hours=8)
        wo1.resolved_at = now - timedelta(hours=2)
        wo1.resolution_due = now - timedelta(hours=1)
        wo1.state = 'resolved'
        wo1.save()

        metrics = calculate_period_metrics(self.coordinator)
        self.assertEqual(metrics['service_levels']['median_acknowledgement_hours'], 2.0)
        self.assertEqual(metrics['service_levels']['median_resolution_hours'], 8.0)
        self.assertEqual(metrics['service_levels']['sla_compliance_rate'], 100.0)

    def test_metrics_sla_with_overdue_open_cases(self):
        from .services import submit_complaint
        c1, _ = submit_complaint(self.reporter, {
            'title': 'Urgent repair', 'description': 'Water leaking from upper pipe',
            'category': 'lighting', 'location_id': self.room_a.pk
        }, key='m5-overdue')
        wo1 = c1.incident.work_order
        now = timezone.now()
        start_time = now - timedelta(hours=20)
        Incident.objects.filter(pk=c1.incident_id).update(created_at=start_time)
        Complaint.objects.filter(pk=c1.pk).update(created_at=start_time)
        wo1.resolution_due = now - timedelta(hours=2)
        wo1.state = 'in_progress'
        wo1.save()

        metrics = calculate_period_metrics(self.coordinator)
        # 1 eligible ticket that breached deadline, 0 compliant
        self.assertEqual(metrics['service_levels']['sla_eligible_count'], 1)
        self.assertEqual(metrics['service_levels']['sla_compliant_count'], 0)
        self.assertEqual(metrics['service_levels']['sla_compliance_rate'], 0.0)

    def test_scope_isolation_in_metrics(self):
        from .services import submit_complaint
        # Complaint in Block A (engineer has scope)
        submit_complaint(self.reporter, {
            'title': 'Block A light', 'description': 'Lighting issue in room A1',
            'category': 'lighting', 'location_id': self.room_a.pk
        }, key='m5-scope-a')
        # Complaint in Block B (engineer has NO scope)
        submit_complaint(self.reporter, {
            'title': 'Block B light', 'description': 'Lighting issue in room B1',
            'category': 'lighting', 'location_id': self.room_b.pk
        }, key='m5-scope-b')

        eng_metrics = calculate_period_metrics(self.engineer)
        coord_metrics = calculate_period_metrics(self.coordinator)

        # Engineer only sees Block A (1 complaint)
        self.assertEqual(eng_metrics['volume']['total_complaints'], 1)
        # Coordinator sees whole campus (2 complaints)
        self.assertEqual(coord_metrics['volume']['total_complaints'], 2)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class Sprint5BReportingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.coordinator = User.objects.create_user('coord_b', password='password', first_name='Coordinator')
        Profile.objects.create(user=cls.coordinator, role='coordinator')
        cls.engineer = User.objects.create_user('eng_b', password='password', first_name='Engineer')
        Profile.objects.create(user=cls.engineer, role='engineer')
        cls.reporter = User.objects.create_user('rep_b', password='password', first_name='Reporter')
        Profile.objects.create(user=cls.reporter, role='reporter')

        cls.campus = Location.objects.create(name='Campus B', kind='campus')
        cls.building = Location.objects.create(name='Building B', kind='building', parent=cls.campus)
        cls.room = Location.objects.create(name='Room B101', kind='room', parent=cls.building)

        StaffScope.objects.create(user=cls.coordinator, location=cls.campus)
        StaffScope.objects.create(user=cls.engineer, location=cls.building)
        ResponsibilityMapping.objects.create(location=cls.building, category='lighting', owner=cls.engineer)

    def setUp(self):
        self.client = Client()

    def test_management_command_generate_period_report(self):
        out = io.StringIO()
        call_command('generate_period_report', type='monthly_service', format='csv', actor='coord_b', stdout=out)
        self.assertIn('generated successfully', out.getvalue())
        run = ReportRun.objects.filter(requested_by=self.coordinator, report_type='monthly_service').first()
        self.assertIsNotNone(run)
        self.assertEqual(run.status, 'completed')
        self.assertTrue(os.path.exists(run.file_path))

    def test_reports_metrics_api(self):
        self.client.force_login(self.coordinator)
        response = self.client.get('/api/reports/metrics')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('metrics', data)
        self.assertIn('volume', data['metrics'])
        self.assertIn('service_levels', data['metrics'])
        self.assertIn('maintenance', data['metrics'])
        self.assertIn('breakdowns', data['metrics'])

    def test_reports_metrics_api_reporter_forbidden(self):
        self.client.force_login(self.reporter)
        response = self.client.get('/api/reports/metrics')
        self.assertEqual(response.status_code, 403)

    def test_reports_runs_api_lifecycle(self):
        from .services import submit_complaint
        submit_complaint(self.reporter, {
            'title': 'Corridor lamp broken', 'description': 'The fitting dropped down',
            'category': 'lighting', 'location_id': self.room.pk
        }, key='rep-b-c1')

        self.client.force_login(self.coordinator)

        # Trigger raw_complaints CSV export
        payload = json.dumps({'report_type': 'raw_complaints', 'export_format': 'csv'})
        post_res = self.client.post('/api/reports/runs', payload, content_type='application/json')
        self.assertEqual(post_res.status_code, 201)
        run_data = post_res.json()['report_run']
        self.assertEqual(run_data['status'], 'completed')
        self.assertEqual(run_data['row_count'], 1)
        run_id = run_data['id']

        # List runs
        list_res = self.client.get('/api/reports/runs')
        self.assertEqual(list_res.status_code, 200)
        self.assertTrue(any(r['id'] == run_id for r in list_res.json()['results']))

        # Download CSV
        dl_res = self.client.get(f'/api/reports/runs/{run_id}/download')
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res['Content-Type'], 'text/csv')
        content = b''.join(dl_res.streaming_content).decode('utf-8')
        self.assertIn('Reference,Title,Category', content)
        self.assertIn('Corridor lamp broken', content)

    def test_reports_runs_api_reporter_forbidden(self):
        self.client.force_login(self.reporter)
        payload = json.dumps({'report_type': 'monthly_service', 'export_format': 'csv'})
        self.assertEqual(self.client.post('/api/reports/runs', payload, content_type='application/json').status_code, 403)
        self.assertEqual(self.client.get('/api/reports/runs').status_code, 403)
        self.assertEqual(self.client.get('/api/reports/runs/1/download').status_code, 403)

    def test_reports_download_path_traversal_forbidden(self):
        self.client.force_login(self.coordinator)
        # Create a ReportRun with a malicious traversal path
        run = ReportRun.objects.create(
            report_type='monthly_service',
            export_format='csv',
            status='completed',
            requested_by=self.coordinator,
            file_path='/etc/passwd',
        )
        res = self.client.get(f'/api/reports/runs/{run.id}/download')
        self.assertEqual(res.status_code, 403)
        self.assertIn('Access denied', res.json()['error'])

    def test_generate_scheduled_reports_task(self):
        from automation.tasks import generate_scheduled_reports
        counts = generate_scheduled_reports()
        self.assertEqual(counts['errors'], 0)
        self.assertEqual(counts['reports_generated'], 2)
        self.assertEqual(len(counts['run_ids']), 2)
        runs = ReportRun.objects.filter(pk__in=counts['run_ids'])
        self.assertEqual(runs.count(), 2)
        for r in runs:
            self.assertEqual(r.status, 'completed')
            self.assertGreater(r.file_size_bytes, 0)
            self.assertTrue(os.path.exists(r.file_path))
        self.assertEqual(generate_scheduled_reports()['reports_generated'], 0)
        self.assertEqual(ReportRun.objects.filter(pk__in=counts['run_ids']).count(), 2)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class M3TriageAndEscalationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.coordinator = User.objects.create_user('coord_m3', password='password', first_name='Coordinator')
        Profile.objects.create(user=cls.coordinator, role='coordinator')
        cls.engineer = User.objects.create_user('eng_m3', password='password', first_name='Engineer')
        Profile.objects.create(user=cls.engineer, role='engineer')
        cls.reporter = User.objects.create_user('rep_m3', password='password', first_name='Reporter')
        Profile.objects.create(user=cls.reporter, role='reporter')

        cls.campus = Location.objects.create(name='Campus M3', kind='campus')
        cls.building = Location.objects.create(name='Block M3', kind='building', parent=cls.campus)
        cls.room = Location.objects.create(name='Room M301', kind='room', parent=cls.building)

        StaffScope.objects.create(user=cls.coordinator, location=cls.campus)
        StaffScope.objects.create(user=cls.engineer, location=cls.building)
        ResponsibilityMapping.objects.create(
            location=cls.building, category='electrical', owner=cls.engineer,
            backup=cls.coordinator, escalation_contact=cls.coordinator
        )

    def setUp(self):
        self.client = Client()

    def test_priority_rules_safety_keywords(self):
        from .services import submit_complaint
        complaint, _ = submit_complaint(self.reporter, {
            'title': 'Sparks from electrical socket',
            'description': 'Heavy electric sparks and burning smell from power outlet',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='m3-sparks')
        wo = complaint.incident.work_order
        self.assertEqual(wo.priority, 'critical')
        self.assertTrue('safety' in wo.priority_reason.lower() or 'hazard' in wo.priority_reason.lower())

    def test_priority_override_audit(self):
        from .services import submit_complaint, apply_action
        complaint, _ = submit_complaint(self.reporter, {
            'title': 'Routine light replacement',
            'description': 'The ceiling tube is dim and needs replacement',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='m3-override')
        wo = complaint.incident.work_order
        self.assertEqual(wo.priority, 'normal')

        # Coordinator overrides priority to urgent
        res = apply_action(self.coordinator, complaint, {
            'action': 'change_priority',
            'revision': wo.revision,
            'new_priority': 'urgent',
            'note': 'Classroom has exams scheduled tomorrow morning',
        })
        wo.refresh_from_db()
        self.assertEqual(wo.priority, 'urgent')
        self.assertTrue(PriorityDecision.objects.filter(
            work_order=wo, priority='urgent', source='coordinator'
        ).exists())

    def test_outbox_queue_and_delivery(self):
        from .services import queue_notification
        from .services import submit_complaint
        complaint, _ = submit_complaint(self.reporter, {
            'title': 'Water leaking',
            'description': 'Leakage observed under the washbasin pipe',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='m3-outbox')
        wo = complaint.incident.work_order

        # Queue notification via outbox
        queue_notification(
            wo, 'TASK_ASSIGNED', self.engineer, 'inapp',
            payload={'title': complaint.title, 'reference': complaint.reference},
            complaint_ref=complaint.reference,
        )
        self.assertGreaterEqual(NotificationOutbox.objects.filter(recipient=self.engineer, status='pending').count(), 1)

        # Process outbox
        counts = process_outbox()
        self.assertGreaterEqual(counts['sent'], 1)
        self.assertGreaterEqual(NotificationOutbox.objects.filter(recipient=self.engineer, status='sent').count(), 1)
        self.assertEqual(NotificationOutbox.objects.filter(recipient=self.engineer, status='pending').count(), 0)
        self.assertTrue(Notification.objects.filter(recipient=self.engineer, complaint_ref=complaint.reference).exists())
        self.assertTrue(DeliveryAttempt.objects.filter(outcome='success').exists())

    def test_sweep_overdue_and_escalation_idempotency(self):
        from .services import submit_complaint
        from automation.tasks import _fire_escalation
        complaint, _ = submit_complaint(self.reporter, {
            'title': 'Urgent AC fault',
            'description': 'Server room cooling has stopped completely',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='m3-escalation')
        wo = complaint.incident.work_order
        # Backdate acknowledgement_due to trigger escalation
        WorkOrder.objects.filter(pk=wo.pk).update(
            acknowledgement_due=timezone.now() - timedelta(minutes=15)
        )
        wo.refresh_from_db()

        # Sweep overdue
        res = sweep_overdue()
        self.assertGreaterEqual(res['ack_escalations'], 1)
        self.assertTrue(EscalationEvent.objects.filter(work_order=wo, threshold_type='ack', escalation_level=0).exists())

        # Calling _fire_escalation directly for the same level is strictly idempotent
        duplicate_fired = _fire_escalation(wo, 'ack', 0, timezone.now())
        self.assertFalse(duplicate_fired)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class M4MaintenanceAndLinkingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.coordinator = User.objects.create_user('coord_m4', password='password', first_name='Coordinator')
        Profile.objects.create(user=cls.coordinator, role='coordinator')
        cls.engineer = User.objects.create_user('eng_m4', password='password', first_name='Engineer')
        Profile.objects.create(user=cls.engineer, role='engineer')
        cls.technician = User.objects.create_user('tech_m4', password='password', first_name='Technician')
        Profile.objects.create(user=cls.technician, role='technician')
        cls.reporter = User.objects.create_user('rep_m4', password='password', first_name='Reporter')
        Profile.objects.create(user=cls.reporter, role='reporter')

        cls.campus = Location.objects.create(name='Campus M4', kind='campus')
        cls.building = Location.objects.create(name='Block M4', kind='building', parent=cls.campus)
        cls.room = Location.objects.create(name='Room M401', kind='room', parent=cls.building)

        StaffScope.objects.create(user=cls.coordinator, location=cls.campus)
        StaffScope.objects.create(user=cls.engineer, location=cls.building)
        StaffScope.objects.create(user=cls.technician, location=cls.building)
        ResponsibilityMapping.objects.create(location=cls.building, category='electrical', owner=cls.engineer)
        ResponsibilityMapping.objects.create(location=cls.building, category='lighting', owner=cls.engineer)

        cls.asset = Asset.objects.create(name='Corridor LED 40W', code='LED-M4-01', location=cls.room, category='lighting')

    def setUp(self):
        self.client = Client()

    def test_asset_history_and_90_day_recurrence(self):
        from .services import submit_complaint, apply_action
        # Create and resolve 3 complaints on this asset
        for i in range(1, 4):
            c, _ = submit_complaint(self.reporter, {
                'title': f'LED Fitting defect #{i}',
                'description': f'Fitting failed again recurrence test #{i}',
                'category': 'lighting',
                'location_id': self.room.pk,
                'asset_id': self.asset.pk,
            }, key=f'm4-rec-{i}')
            wo = c.incident.work_order
            apply_action(self.engineer, c, {'action': 'acknowledge', 'revision': wo.revision})
            wo.refresh_from_db()
            apply_action(self.engineer, c, {'action': 'start', 'revision': wo.revision})
            wo.refresh_from_db()
            apply_action(self.engineer, c, {'action': 'resolve', 'revision': wo.revision, 'note': f'Fixed fault #{i}'})
            wo.refresh_from_db()
            apply_action(self.reporter, c, {'action': 'verify', 'revision': wo.revision})

        history = asset_history(self.asset.pk, self.coordinator)
        self.assertEqual(history['total'], 3)
        self.assertEqual(history['recent_incident_count'], 3)
        self.assertTrue(history['recurrence_flag'])

    def test_preventive_maintenance_occurrence_generation(self):
        schedule = MaintenanceSchedule.objects.create(
            title='Monthly LED Inspection',
            category='lighting',
            interval_days=30,
            location=self.building,
            owner=self.engineer,
            created_by=self.coordinator,
            start_date=timezone.now().date(),
            next_due_date=timezone.now().date(),
            generation_policy='catch_up',
            checklist_template=[{'id': 'c1', 'label': 'Check diffuser', 'required': True}],
        )
        counts = generate_maintenance_occurrences()
        self.assertGreaterEqual(counts['occurrences_created'], 1)
        occ = MaintenanceOccurrence.objects.filter(schedule=schedule).first()
        self.assertIsNotNone(occ)
        self.assertIsNotNone(occ.work_order_id)
        self.client.force_login(self.coordinator)
        detail = self.client.get(f'/api/maintenance/occurrences/{occ.pk}')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['occurrence']['schedule_template'][0]['label'], 'Check diffuser')
        wo = WorkOrder.objects.get(pk=occ.work_order_id)
        self.assertEqual(wo.source, 'maintenance')

        # Idempotency check: running again generates 0 duplicates
        counts2 = generate_maintenance_occurrences()
        self.assertEqual(counts2['occurrences_created'], 0)

    def test_maintenance_generation_uses_campus_local_date(self):
        schedule = MaintenanceSchedule.objects.create(
            title='Local date inspection', category='lighting', interval_days=30,
            location=self.building, owner=self.engineer, created_by=self.coordinator,
            start_date=date(2026, 11, 25), next_due_date=date(2026, 11, 25),
            generation_policy='catch_up', checklist_template=[],
        )
        with patch('automation.tasks.timezone.localdate', return_value=date(2026, 11, 18)):
            result = generate_maintenance_occurrences()
        self.assertEqual(result['occurrences_created'], 1)
        self.assertTrue(MaintenanceOccurrence.objects.filter(schedule=schedule, due_date=date(2026, 11, 25)).exists())

    def test_checklist_submission_and_snapshot(self):
        from .services import submit_checklist
        schedule = MaintenanceSchedule.objects.create(
            title='Quarterly Fitting Inspection',
            category='lighting',
            interval_days=90,
            location=self.building,
            owner=self.engineer,
            created_by=self.coordinator,
            start_date=timezone.now().date(),
            next_due_date=timezone.now().date(),
            checklist_template=[{'id': 'chk_volt', 'label': 'Measure voltage', 'required': True}],
        )
        generate_maintenance_occurrences()
        occ = MaintenanceOccurrence.objects.filter(schedule=schedule).first()

        res = submit_checklist(self.technician, occ.pk, {
            'items': [{'id': 'chk_volt', 'checked': True}],
            'findings': 'Voltage fluctuation observed on phase 2',
        })
        occ.refresh_from_db()
        self.assertEqual(occ.status, 'completed')
        self.assertIsNotNone(occ.checklist_result)
        self.assertTrue(occ.checklist_result.has_findings)
        self.assertEqual(occ.checklist_result.findings, 'Voltage fluctuation observed on phase 2')

    def test_maintenance_finding_creates_repair_order(self):
        schedule = MaintenanceSchedule.objects.create(
            title='Emergency Light Inspection',
            category='lighting',
            interval_days=60,
            location=self.building,
            owner=self.engineer,
            created_by=self.coordinator,
            start_date=timezone.now().date(),
            next_due_date=timezone.now().date(),
            checklist_template=[],
        )
        generate_maintenance_occurrences()
        occ = MaintenanceOccurrence.objects.filter(schedule=schedule).first()
        from .services import submit_checklist
        submit_checklist(self.technician, occ.pk, {
            'items': [],
            'findings': 'Battery dead',
        })
        occ.refresh_from_db()

        finding = create_maintenance_finding(self.technician, occ.checklist_result.pk, {
            'description': 'Replace dead backup battery pack',
            'severity': 'critical',
            'create_repair': True,
        })
        self.assertIsNotNone(finding.repair_work_order)
        self.assertEqual(finding.repair_work_order.source, 'maintenance')
        self.assertEqual(finding.repair_work_order.priority, 'critical')

    def test_incident_linking_circular_and_stricter_deadline(self):
        from .services import submit_complaint
        c1, _ = submit_complaint(self.reporter, {
            'title': 'Hall light out', 'description': 'Main hall light not working',
            'category': 'lighting', 'location_id': self.room.pk,
        }, key='m4-link-1')
        c2, _ = submit_complaint(self.reporter, {
            'title': 'Hall light dark', 'description': 'Hallway completely dark',
            'category': 'lighting', 'location_id': self.room.pk,
        }, key='m4-link-2')
        c3, _ = submit_complaint(self.reporter, {
            'title': 'Hall light flicker', 'description': 'Hall light is flickering violently',
            'category': 'lighting', 'location_id': self.room.pk,
        }, key='m4-link-3')

        wo1 = c1.incident.work_order
        wo2 = c2.incident.work_order
        wo3 = c3.incident.work_order

        # Set wo2 to have a stricter resolution deadline than wo1
        stricter_deadline = timezone.now() + timedelta(hours=3)
        WorkOrder.objects.filter(pk=wo2.pk).update(resolution_due=stricter_deadline)

        # Merge c2 into c1
        link_incidents(self.coordinator, c1.incident_id, c2.incident_id, 'Duplicate reporting')
        wo1.refresh_from_db()
        # Stricter deadline inherited
        self.assertEqual(wo1.resolution_due, stricter_deadline)

        # Merge c3 into c1
        link_incidents(self.coordinator, c1.incident_id, c3.incident_id, 'Another duplicate report')

        # Circular merge attempt: merging root canonical c1 into merged c3 should fail
        from .services import ApiError
        with self.assertRaises(ApiError):
            link_incidents(self.coordinator, c3.incident_id, c1.incident_id, 'Circular link test')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class Sprint5ENLPTests(TestCase):
    """Stage 6: Unit tests for incident-aware splitting, NLP classifier, and hybrid triage gate."""

    def test_incident_aware_split_no_leakage(self):
        from operations.classifier import ComplaintRecord, incident_aware_split
        records = [
            # Incident 1 (canonical 101) has 3 complaints
            ComplaintRecord(1, 'Sparks A', 'Sparking wall outlet', 'Lab 1', 'electrical', 'critical', 101, 101),
            ComplaintRecord(2, 'Sparks B', 'Blue sparks from socket', 'Lab 1', 'electrical', 'critical', 102, 101),
            ComplaintRecord(3, 'Sparks C', 'Outlet burning smell', 'Lab 1', 'electrical', 'critical', 103, 101),
            # Incident 2 (canonical 201) has 2 complaints
            ComplaintRecord(4, 'Leak A', 'Pipe leaking', 'Bath 1', 'plumbing', 'normal', 201, 201),
            ComplaintRecord(5, 'Leak B', 'Flooding bath floor', 'Bath 1', 'plumbing', 'normal', 202, 201),
            # Incident 3, 4, 5 single complaints
            ComplaintRecord(6, 'AC off', 'Server AC warm', 'Server Room', 'hvac', 'urgent', 301, 301),
            ComplaintRecord(7, 'Light dim', 'Corridor tube dead', 'Hall 2', 'lighting', 'normal', 401, 401),
            ComplaintRecord(8, 'Door stuck', 'Handle broken', 'Room 12', 'other', 'normal', 501, 501),
        ]
        train_set, test_set = incident_aware_split(records, test_size=0.3, seed=42)
        self.assertGreater(len(train_set), 0)
        self.assertGreater(len(test_set), 0)

        train_incidents = {r.canonical_incident_id for r in train_set}
        test_incidents = {r.canonical_incident_id for r in test_set}

        # Guarantees ZERO data leakage between duplicate/merged tickets
        self.assertEqual(len(train_incidents.intersection(test_incidents)), 0)

    def test_tfidf_vectorizer_and_classifier(self):
        from operations.classifier import TextClassifier, get_curated_seed_dataset
        data = get_curated_seed_dataset()
        texts = [r.clean_text for r in data]
        labels = [r.category for r in data]

        classifier = TextClassifier().fit(texts, labels)
        pred, conf = classifier.predict_single('Continuous water dripping from bathroom pipe faucet')
        self.assertEqual(pred, 'plumbing')
        self.assertGreater(conf, 0.0)
        self.assertLessEqual(conf, 1.0)

        # Predict probability distribution sums to 1.0
        proba = classifier.predict_single_proba('Ceiling tube light fixture dark')
        self.assertAlmostEqual(sum(proba.values()), 1.0, places=4)

    def test_safety_override_guarantees_100_percent_critical_recall(self):
        from operations.classifier import HybridTriageGate, TextClassifier, get_curated_seed_dataset
        data = get_curated_seed_dataset()
        cat_model = TextClassifier().fit([r.clean_text for r in data], [r.category for r in data])
        prio_model = TextClassifier().fit([r.clean_text for r in data], [r.priority for r in data])

        gate = HybridTriageGate(cat_model, prio_model, confidence_threshold=0.80)

        # Dangerous complaint with safety-critical keywords
        decision = gate.triage('Sparks and smoke from distribution board', 'Dense electrical smoke detected', 'Hostel 1')
        self.assertEqual(decision.priority, 'critical')
        self.assertEqual(decision.priority_source, 'safety_rule_override')
        self.assertEqual(decision.priority_confidence, 1.0)
        self.assertFalse(decision.requires_human_review)

        # Elevator trapped passengers emergency
        decision2 = gate.triage('Elevator stuck', 'Passengers trapped inside lift car alarm bell ringing', 'Library')
        self.assertEqual(decision2.priority, 'critical')
        self.assertEqual(decision2.priority_source, 'safety_rule_override')

    def test_confidence_gating_routes_ambiguous_to_human_review(self):
        from operations.classifier import HybridTriageGate, TextClassifier, get_curated_seed_dataset
        data = get_curated_seed_dataset()
        cat_model = TextClassifier().fit([r.clean_text for r in data], [r.category for r in data])
        prio_model = TextClassifier().fit([r.clean_text for r in data], [r.priority for r in data])

        gate = HybridTriageGate(cat_model, prio_model, confidence_threshold=0.80)

        # Ambiguous complaint with low confidence
        decision = gate.triage('Strange sensation in partition wall', 'Vibration felt when touching plasterboard', 'Corridor')
        self.assertTrue(decision.requires_human_review)
        self.assertIn('review queue', decision.review_reason.lower())

    def test_evaluate_nlp_management_command(self):
        import json
        from io import StringIO
        out = StringIO()
        call_command('evaluate_nlp', seed=True, json=True, stdout=out)
        payload = json.loads(out.getvalue())

        self.assertIn('dataset_summary', payload)
        self.assertIn('rule_baseline', payload)
        self.assertIn('ml_model', payload)
        self.assertIn('hybrid_gate', payload)
        self.assertEqual(payload['dataset_summary']['leakage_count'], 0)
        self.assertEqual(payload['hybrid_gate']['priority']['critical_recall'], 1.0)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class HardeningAndResilienceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.coordinator = User.objects.create_user('coord_hard', password='password', first_name='Coord')
        Profile.objects.create(user=cls.coordinator, role='coordinator')
        cls.engineer = User.objects.create_user('eng_hard', password='password', first_name='Eng')
        Profile.objects.create(user=cls.engineer, role='engineer')
        cls.technician = User.objects.create_user('tech_hard', password='password', first_name='Tech')
        Profile.objects.create(user=cls.technician, role='technician')
        cls.other_tech = User.objects.create_user('tech_other', password='password', first_name='OtherTech')
        Profile.objects.create(user=cls.other_tech, role='technician')
        cls.reporter = User.objects.create_user('rep_hard', password='password', first_name='Reporter')
        Profile.objects.create(user=cls.reporter, role='reporter')

        cls.campus = Location.objects.create(name='Main Hardened Campus', kind='campus')
        cls.building = Location.objects.create(name='Engineering Block', kind='building', parent=cls.campus)
        cls.room = Location.objects.create(name='Lab 101', kind='room', parent=cls.building)

        StaffScope.objects.create(user=cls.coordinator, location=cls.campus)
        StaffScope.objects.create(user=cls.engineer, location=cls.building)
        StaffScope.objects.create(user=cls.technician, location=cls.building)
        ResponsibilityMapping.objects.create(location=cls.building, category='electrical', owner=cls.engineer)

        cls.asset = Asset.objects.create(
            name='Precision Oscilloscope',
            code='ASSET-OSC-01',
            category='electrical',
            location=cls.room,
        )

    def test_concurrent_idempotency_key_deduplication(self):
        from operations.services import submit_complaint
        payload = {
            'title': 'Power fluctuation',
            'description': 'Voltage spike observed in lab supply.',
            'category': 'electrical',
            'location_id': self.room.pk,
        }
        # First call with idempotency key
        c1, created1 = submit_complaint(self.reporter, payload, key='idem-key-test-01')
        self.assertTrue(created1)
        # Re-running with identical key (simulating network retry or concurrent request)
        c2, created2 = submit_complaint(self.reporter, payload, key='idem-key-test-01')
        self.assertFalse(created2)
        self.assertEqual(c1.pk, c2.pk)
        self.assertEqual(c1.reference, c2.reference)
        # Verify exactly one complaint and incident created
        self.assertEqual(Complaint.objects.filter(idempotency_key='idem-key-test-01').count(), 1)

    def test_unlisted_equipment_description_is_saved_and_shown(self):
        from operations.services import submit_complaint, summary
        complaint, _ = submit_complaint(self.reporter, {
            'title': 'Broken corridor fan',
            'description': 'The corridor fan stops after a few minutes.',
            'category': 'electrical',
            'location_id': self.room.pk,
            'equipment_detail': 'Ceiling fan near the lab entrance',
        }, key='unlisted-equipment-01')
        complaint.refresh_from_db()
        self.assertIsNone(complaint.asset_id)
        self.assertEqual(complaint.equipment_detail, 'Ceiling fan near the lab entrance')
        self.assertEqual(summary(complaint)['equipment_detail'], complaint.equipment_detail)

    def test_optimistic_locking_stale_revision_conflict(self):
        from operations.services import submit_complaint, apply_action, ApiError
        c, _ = submit_complaint(self.reporter, {
            'title': 'Loose socket',
            'description': 'Socket plate is cracked and loose.',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='idem-socket-01')
        wo = c.incident.work_order
        # Assign to technician
        apply_action(self.coordinator, c, {
            'action': 'assign', 'assignee_id': self.technician.pk,
            'revision': wo.revision, 'note': 'Assigning to tech',
        })
        wo.refresh_from_db()
        current_rev = wo.revision

        # Simulate concurrent update: Actor A updates revision
        apply_action(self.technician, c, {
            'action': 'acknowledge', 'revision': current_rev, 'note': 'Acknowledged by tech',
        })
        wo.refresh_from_db()
        self.assertEqual(wo.revision, current_rev + 1)

        # Actor B attempts to update using stale revision (current_rev)
        with self.assertRaises(ApiError) as ctx:
            apply_action(self.technician, c, {
                'action': 'start', 'revision': current_rev, 'note': 'Starting work',
            })
        self.assertEqual(ctx.exception.status, 409)

    def test_outbox_dead_letter_promotion(self):
        from operations.services import submit_complaint, queue_notification
        from automation.tasks import process_outbox, MAX_ATTEMPTS_NORMAL
        c, _ = submit_complaint(self.reporter, {
            'title': 'Test alert',
            'description': 'Testing outbox dead letter transition',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='idem-outbox-01')
        wo = c.incident.work_order
        user_with_bad_email = get_user_model().objects.create_user('bad_email_user', email='invalid@domain.invalid')
        queue_notification(wo, 'WORK_ORDER_ASSIGNED', user_with_bad_email, 'email', complaint_ref=c.reference)
        outbox_item = NotificationOutbox.objects.filter(recipient=user_with_bad_email).first()
        self.assertIsNotNone(outbox_item)

        # Mock email failure and simulate retries until max attempts reached
        with patch('automation.email_adapter.send_notification_email', side_effect=EmailDeliveryError('SMTP host unreachable')):
            for _ in range(MAX_ATTEMPTS_NORMAL):
                outbox_item.refresh_from_db()
                outbox_item.next_retry_at = timezone.now() - timedelta(seconds=1)
                outbox_item.save(update_fields=['next_retry_at'])
                process_outbox(batch_size=10)

        outbox_item.refresh_from_db()
        self.assertEqual(outbox_item.status, 'dead_letter')
        self.assertEqual(outbox_item.attempts, MAX_ATTEMPTS_NORMAL)
        self.assertIn('SMTP host unreachable', outbox_item.last_error)

    def test_overdue_sweep_restart_crash_idempotency(self):
        from operations.services import submit_complaint
        from automation.tasks import sweep_overdue, _fire_escalation
        c, _ = submit_complaint(self.reporter, {
            'title': 'Urgent fault',
            'description': 'Machine emitting high heat',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='idem-sweep-01')
        wo = c.incident.work_order
        # Make ack overdue
        overdue_time = timezone.now() - timedelta(hours=2)
        WorkOrder.objects.filter(pk=wo.pk).update(acknowledgement_due=overdue_time)
        wo.refresh_from_db()

        # First sweep creates escalation event at level 0
        counts1 = sweep_overdue()
        self.assertEqual(counts1['ack_escalations'], 1)
        self.assertEqual(EscalationEvent.objects.filter(work_order=wo, escalation_level=0).count(), 1)

        # Idempotent retry of level 0: event_key collision prevents duplicate
        duplicate_fired = _fire_escalation(wo, 'ack', 0, timezone.now())
        self.assertFalse(duplicate_fired)
        self.assertEqual(EscalationEvent.objects.filter(work_order=wo, escalation_level=0).count(), 1)

        # After advancing through levels 1 and 2, capped escalation fires 0 additional events
        sweep_overdue()  # Level 1
        sweep_overdue()  # Level 2
        counts_capped = sweep_overdue()  # Capped (> 2)
        self.assertEqual(counts_capped['ack_escalations'], 0)
        self.assertEqual(EscalationEvent.objects.filter(work_order=wo).count(), 3)

    def test_maintenance_occurrence_restart_crash_idempotency(self):
        from operations.models import MaintenanceSchedule, MaintenanceOccurrence
        from automation.tasks import generate_maintenance_occurrences
        schedule = MaintenanceSchedule.objects.create(
            title='Monthly Calibration',
            asset=self.asset,
            category='electrical',
            interval_days=30,
            start_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
            created_by=self.coordinator,
            owner=self.engineer,
        )

        counts1 = generate_maintenance_occurrences()
        self.assertEqual(counts1['occurrences_created'], 1)
        self.assertEqual(MaintenanceOccurrence.objects.filter(schedule=schedule).count(), 1)

        # Crash & restart simulation: re-running generator on the same day
        counts2 = generate_maintenance_occurrences()
        self.assertEqual(counts2['occurrences_created'], 0)
        self.assertEqual(MaintenanceOccurrence.objects.filter(schedule=schedule).count(), 1)

    def test_technician_cross_scope_action_forbidden(self):
        from operations.services import submit_complaint, apply_action, ApiError
        c, _ = submit_complaint(self.reporter, {
            'title': 'Restricted work',
            'description': 'Task assigned to one technician cannot be acted on by another.',
            'category': 'electrical',
            'location_id': self.room.pk,
        }, key='idem-cross-tech-01')
        wo = c.incident.work_order
        apply_action(self.coordinator, c, {
            'action': 'assign', 'assignee_id': self.technician.pk,
            'revision': wo.revision, 'note': 'Assigned to tech',
        })
        wo.refresh_from_db()

        # other_tech attempts to acknowledge work assigned to technician
        with self.assertRaises(ApiError) as ctx:
            apply_action(self.other_tech, c, {
                'action': 'acknowledge', 'revision': wo.revision, 'note': 'Unauthorized ack',
            })
        self.assertEqual(ctx.exception.status, 403)

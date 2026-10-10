"""Exercise simultaneous requests on PostgreSQL, not SQLite's database-wide writer lock."""
from concurrent.futures import ThreadPoolExecutor
import threading
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection
from django.test import TransactionTestCase, override_settings
from .models import ActionLog, Complaint, Location, Profile, ResponsibilityMapping, StaffScope
from .services import ApiError, apply_action, submit_complaint


@skipUnless(connection.vendor == 'postgresql', 'Requires PostgreSQL row-lock semantics')
@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ConcurrentWorkflowTests(TransactionTestCase):
    def setUp(self):
        self.reporter = get_user_model().objects.create_user('parallel-reporter')
        self.engineer = get_user_model().objects.create_user('parallel-engineer')
        Profile.objects.create(user=self.reporter, role='reporter')
        Profile.objects.create(user=self.engineer, role='engineer')
        self.location = Location.objects.create(name='Test room', kind='room')
        StaffScope.objects.create(user=self.engineer, location=self.location)
        ResponsibilityMapping.objects.create(location=self.location, category='lighting', owner=self.engineer)
        self.data = {'title': 'Parallel light test', 'description': 'This light needs to be repaired.', 'category': 'lighting', 'location_id': self.location.pk}

    def test_simultaneous_submission_retries_have_one_result(self):
        barrier = threading.Barrier(2)
        def submit(_):
            close_old_connections()
            try:
                user = get_user_model().objects.get(pk=self.reporter.pk)
                barrier.wait(timeout=10)
                return submit_complaint(user, self.data, 'parallel-key')[1]
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, range(2)))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(Complaint.objects.count(), 1)

    def test_simultaneous_updates_reject_one_stale_revision(self):
        complaint, _ = submit_complaint(self.reporter, self.data, 'parallel-actions')
        barrier = threading.Barrier(2)
        def update(_):
            close_old_connections()
            try:
                user = get_user_model().objects.get(pk=self.engineer.pk)
                c = Complaint.objects.get(pk=complaint.pk)
                barrier.wait(timeout=10)
                try:
                    apply_action(user, c, {'action': 'acknowledge', 'revision': 0})
                    return 200
                except ApiError as error: return error.status
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(update, range(2)))
        self.assertEqual(sorted(results), [200, 409])
        self.assertEqual(ActionLog.objects.filter(action='acknowledge').count(), 1)

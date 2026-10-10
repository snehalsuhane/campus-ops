"""Add an idempotent demonstration setup; never reset existing operational work."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from operations.models import Profile, Location, StaffScope, Asset, ResponsibilityMapping, Complaint, WorkOrder
from operations.services import submit_complaint, apply_action


class Command(BaseCommand):
    help = 'Seed clearly labelled demonstration accounts, campus registry and complaint examples.'

    def handle(self, *args, **options):
        accounts = [('student', 'Aarav', 'Sharma', 'reporter', 'Student · Hostel A'),
                    ('resident', 'Meera', 'Rao', 'reporter', 'Staff resident · Faculty housing'),
                    ('engineer', 'Priya', 'Menon', 'engineer', 'Facilities engineer'),
                    ('technician', 'Ravi', 'Kumar', 'technician', 'Maintenance technician'),
                    ('coordinator', 'Ananya', 'Iyer', 'coordinator', 'Facility coordinator'),
                    ('admin', 'Campus', 'Administrator', 'administrator', 'Prototype administrator')]
        users = {}
        for username, first, last, user_role, designation in accounts:
            user, created = get_user_model().objects.get_or_create(username=username,
                defaults={'first_name': first, 'last_name': last, 'email': f'{username}@campusops.example',
                          'is_staff': user_role == 'administrator', 'is_superuser': user_role == 'administrator'})
            if created:
                user.set_password('CampusOps@123')
                user.save()
            Profile.objects.get_or_create(user=user, defaults={'role': user_role, 'designation': designation})
            users[username] = user
        campus, _ = Location.objects.get_or_create(name='Campus', kind='campus', parent=None)
        hostel, _ = Location.objects.get_or_create(name='Hostel A', kind='building', parent=campus)
        academic, _ = Location.objects.get_or_create(name='Academic Block', kind='building', parent=campus)
        housing, _ = Location.objects.get_or_create(name='Faculty Housing', kind='building', parent=campus)
        locations = {}
        for name, parent in [('East staircase', hostel), ('Room 214', hostel), ('Ground-floor washroom', hostel),
                             ('Lecture Hall 102', academic), ('Physics Lab', academic), ('Library corridor', academic),
                             ('Flat B-12', housing)]:
            locations[name], _ = Location.objects.get_or_create(name=name, parent=parent, kind='room')
        for username in ['engineer', 'technician']:
            for building in [hostel, academic]:
                StaffScope.objects.get_or_create(user=users[username], location=building, category='')
        StaffScope.objects.get_or_create(user=users['coordinator'], location=campus, category='')
        for building in [hostel, academic]:
            for category in ['lighting', 'electrical', 'hvac', 'plumbing']:
                ResponsibilityMapping.objects.get_or_create(location=building, category=category, defaults={'owner': users['engineer']})
        for code, name, category, loc in [('LT-H01', 'Staircase ceiling light', 'lighting', 'East staircase'),
                                           ('AC-L102', 'Lecture hall AC', 'hvac', 'Lecture Hall 102'),
                                           ('EL-P01', 'Lab socket panel', 'electrical', 'Physics Lab')]:
            Asset.objects.get_or_create(code=code, defaults={'name': name, 'category': category, 'location': locations[loc]})
        examples = [
            ('Staircase light keeps flickering', 'The east staircase light flickers and makes the steps difficult to see at night.', 'East staircase', 'lighting', 'in_progress', False),
            ('Water leaking below the washbasin', 'Water is leaking from the washbasin pipe onto the washroom floor.', 'Ground-floor washroom', 'plumbing', 'assigned', False),
            ('Lecture hall AC is not cooling', 'The air conditioner is running but the room stays warm during classes.', 'Lecture Hall 102', 'hvac', 'acknowledged', False),
            ('Burning smell near lab socket', 'There is a burning smell and sparking near the lab socket panel.', 'Physics Lab', 'electrical', 'assigned', True),
            ('Room ceiling light not working', 'The main ceiling light in room 214 has stopped working since yesterday.', 'Room 214', 'lighting', 'resolved', False),
            ('Library corridor light replaced', 'One corridor light was not working and needed a replacement.', 'Library corridor', 'lighting', 'closed', False),
            ('Loose handrail in hostel staircase', 'The handrail on the landing is loose and needs an inspection.', 'East staircase', 'other', 'submitted', False),
            ('Tap dripping in faculty flat', 'The kitchen tap continues to drip even after turning it off.', 'Flat B-12', 'plumbing', 'submitted', False),
        ]
        for i, (title, description, location, category, target_state, safety) in enumerate(examples):
            reporter = users['resident'] if location == 'Flat B-12' else users['student']
            complaint, created = submit_complaint(reporter, {'title': title, 'description': description, 'category': category,
                'location_id': locations[location].pk, 'safety_concern': safety}, f'demo-example-{i}')
            if not created: continue
            def act(action, note=''):
                order = WorkOrder.objects.get(incident=complaint.incident)
                actor = reporter if action == 'verify' else users['engineer']
                apply_action(actor, complaint, {'action': action, 'note': note, 'revision': order.revision})
            if target_state in ['acknowledged', 'in_progress', 'resolved', 'closed']: act('acknowledge')
            if target_state in ['in_progress', 'resolved', 'closed']: act('start', 'Inspection in progress.')
            if target_state in ['resolved', 'closed']: act('resolve', 'Replaced the lamp and checked the fitting. Light is working normally.')
            if target_state == 'closed': act('verify', 'Confirmed: the light is working again.')
            received = timezone.now() - timedelta(hours=18 + i * 7)
            Complaint.objects.filter(pk=complaint.pk).update(created_at=received)
            if i == 1:
                WorkOrder.objects.filter(incident=complaint.incident).update(acknowledgement_due=timezone.now() - timedelta(hours=2))
        self.stdout.write(self.style.SUCCESS('Demo seed ready. Password for each new demo account: CampusOps@123'))
        self.stdout.write('Accounts: student, resident, engineer, technician, coordinator, admin. These are local demonstration accounts.')


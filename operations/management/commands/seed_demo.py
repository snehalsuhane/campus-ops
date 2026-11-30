"""Add an idempotent demonstration setup; never reset existing operational work."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from operations.models import Profile, Location, StaffScope, Asset, ResponsibilityMapping


class Command(BaseCommand):
    help = 'Seed demonstration accounts and the campus location catalog without resetting existing work.'

    def handle(self, *args, **options):
        accounts = [('student', 'Aarav', 'Sharma', 'reporter', 'Student'),
                    ('resident', 'Meera', 'Rao', 'reporter', 'Campus resident'),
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
        campus_names = [
            'Engineering Department 1 (ED1)', 'Engineering Department 2 (ED2)',
            'Science Department 1 (SD1)', 'Science Department 2 (SD2)',
            'Central Instrumentation Facility 1 (CIF1)', 'Central Instrumentation Facility 2 (CIF2)',
            'Lecture Hall Complex (LHC)', 'Lecture Hall 300', 'Lecture Hall 500',
            'LDC', 'Mathematics Department', 'Health Center', 'Mess Block',
            'Faculty Building 1', 'Faculty Building 2', 'Faculty Building 3',
            'Girls Hostel 1', 'Boys Hostel 1', 'Boys Hostel 2', 'Merit Student Housing (MSH)',
        ]
        for name in campus_names:
            Location.objects.update_or_create(
                name=name, parent=campus, defaults={'kind': 'building', 'is_active': True}
            )
        Location.objects.update_or_create(
            name='Street Lights', parent=campus, defaults={'kind': 'outdoor', 'is_active': True}
        )
        for username in ['engineer', 'technician', 'coordinator']:
            StaffScope.objects.get_or_create(user=users[username], location=campus, category='')
        # Historical demo records retain their original locations. Retire those places
        # from intake and remove only the demo engineer's old routing rules.
        old_buildings = Location.objects.filter(parent=campus, name__in=[
            'Hostel A', 'Academic Block', 'Faculty Housing',
        ])
        ResponsibilityMapping.objects.filter(location__in=old_buildings, owner=users['engineer']).delete()
        Location.objects.filter(parent__in=old_buildings).update(is_active=False)
        old_buildings.update(is_active=False)
        self.stdout.write(self.style.SUCCESS('Demo seed ready. Password for each new demo account: CampusOps@123'))
        self.stdout.write('Accounts: student, resident, engineer, technician, coordinator, admin. These are local demonstration accounts.')


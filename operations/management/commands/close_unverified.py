from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from operations.services import ApiError, close_unverified


class Command(BaseCommand):
    help = 'Explicitly apply the provisional 72-hour no-response closure policy. This is not an automatic scheduler.'

    def add_arguments(self, parser):
        parser.add_argument('--actor', required=True, help='Username of the responsible coordinator or administrator.')

    def handle(self, *args, **options):
        try:
            actor = get_user_model().objects.get(username=options['actor'])
            count = close_unverified(actor)
        except (get_user_model().DoesNotExist, ApiError) as error:
            raise CommandError(str(error))
        self.stdout.write(self.style.SUCCESS(f'Closed {count} unverified case(s) under the provisional policy.'))

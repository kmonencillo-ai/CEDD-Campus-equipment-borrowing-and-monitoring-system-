from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from core.models import ActivityLog, UserProfile


class Command(BaseCommand):
    help = 'Clear failed login attempts and temporary lockout for a user account.'

    def add_arguments(self, parser):
        parser.add_argument('username', help='Username to unlock.')

    def handle(self, *args, **options):
        username = options['username']
        user = User.objects.filter(username__iexact=username).first()
        if not user:
            raise CommandError(f'User "{username}" was not found.')

        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.clear_login_lock()
        profile.save(update_fields=['failed_login_attempts', 'locked_until', 'last_failed_login_at', 'updated_at'])
        ActivityLog.objects.create(
            user=user,
            action='Account Unlocked',
            description=f'Login lockout was cleared for user "{user.username}" from the backend command.',
        )
        self.stdout.write(self.style.SUCCESS(f'Unlocked user account: {user.username}'))

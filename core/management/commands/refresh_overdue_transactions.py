from django.core.management.base import BaseCommand

from core.services import mark_overdue_transactions


class Command(BaseCommand):
    help = 'Mark due active borrow transactions as overdue using the configured grace period.'

    def handle(self, *args, **options):
        updated_count = mark_overdue_transactions()
        self.stdout.write(self.style.SUCCESS(f'Overdue transactions updated: {updated_count}.'))

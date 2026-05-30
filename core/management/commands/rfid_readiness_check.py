from django.conf import settings
from django.core.management.base import BaseCommand

from core.models import Borrower, Item, SystemSettings


class Command(BaseCommand):
    help = 'Check whether the RFID hardware workflow is ready for testing or presentation.'

    def handle(self, *args, **options):
        settings_obj = SystemSettings.load()
        active_borrowers = Borrower.objects.filter(is_archived=False)
        active_items = Item.objects.filter(is_archived=False)
        borrowers_without_rfid = active_borrowers.filter(rfid_uid__isnull=True).count() + active_borrowers.filter(rfid_uid='').count()
        items_without_rfid = active_items.filter(rfid_uid__isnull=True).count() + active_items.filter(rfid_uid='').count()

        checks = [
            (
                'Hardware-only transactions',
                bool(getattr(settings, 'RFID_HARDWARE_ONLY_TRANSACTIONS', True)),
                'Manual borrow/return fallback is enabled.',
            ),
            (
                'RFID reader port',
                bool(settings_obj.rfid_reader_port),
                'Set the RFID reader COM port in System Settings or pass -RfidPort COM3.',
            ),
            (
                'Borrower RFID coverage',
                borrowers_without_rfid == 0,
                f'{borrowers_without_rfid} active borrower(s) still have no RFID UID.',
            ),
            (
                'Item RFID coverage',
                items_without_rfid == 0,
                f'{items_without_rfid} active item(s) still have no RFID UID.',
            ),
        ]

        ready = True
        self.stdout.write('RFID readiness check')
        self.stdout.write(f'Reader: {settings_obj.rfid_reader_port or "not configured"} @ {settings_obj.rfid_reader_baud} baud')
        self.stdout.write(f'Active borrowers: {active_borrowers.count()}')
        self.stdout.write(f'Active items: {active_items.count()}')

        for label, passed, failure_message in checks:
            if passed:
                self.stdout.write(self.style.SUCCESS(f'[OK] {label}'))
            else:
                ready = False
                self.stdout.write(self.style.WARNING(f'[ACTION] {label}: {failure_message}'))

        if ready:
            self.stdout.write(self.style.SUCCESS('RFID workflow is ready.'))
        else:
            self.stdout.write(self.style.WARNING('RFID workflow needs attention before testing.'))

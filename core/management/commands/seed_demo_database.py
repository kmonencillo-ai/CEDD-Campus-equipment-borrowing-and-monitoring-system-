from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Borrower, Item, SystemSettings, Transaction


class Command(BaseCommand):
    help = 'Create a clean demo dataset for GitHub testers and presentations.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete existing demo/core records before creating the demo dataset.',
        )

    def handle(self, *args, **options):
        if options['reset']:
            Transaction.objects.all().delete()
            Borrower.objects.all().delete()
            Item.objects.all().delete()
            User.objects.filter(username__in=['demo_admin', 'demo_staff']).delete()

        admin = self.create_user(
            username='demo_admin',
            password='DemoAdmin123!',
            role='Admin',
            first_name='Demo',
            last_name='Admin',
            email='demo.admin@example.com',
            is_staff=True,
            is_superuser=True,
        )
        staff = self.create_user(
            username='demo_staff',
            password='DemoStaff123!',
            role='Staff',
            first_name='Demo',
            last_name='Staff',
            email='demo.staff@example.com',
            is_staff=True,
            is_superuser=False,
        )

        borrowers = [
            {
                'full_name': 'DEMO STUDENT ONE',
                'school_id': 'DEMO-0001',
                'rfid_uid': 'A1000001',
                'email': 'student.one@example.com',
                'program': 'BSCpE',
                'section': '2A',
                'active_status': True,
            },
            {
                'full_name': 'DEMO STUDENT TWO',
                'school_id': 'DEMO-0002',
                'rfid_uid': 'A1000002',
                'email': 'student.two@example.com',
                'program': 'BSEE',
                'section': '2A',
                'active_status': True,
            },
            {
                'full_name': 'INACTIVE DEMO STUDENT',
                'school_id': 'DEMO-0003',
                'rfid_uid': 'A1000003',
                'email': 'inactive.student@example.com',
                'program': 'BSCpE',
                'section': '2B',
                'active_status': False,
            },
        ]

        borrower_objects = {}
        for data in borrowers:
            borrower, _ = Borrower.objects.update_or_create(
                school_id=data['school_id'],
                defaults=data,
            )
            borrower_objects[data['school_id']] = borrower

        items = [
            {
                'item_code': 'DEMO-SPK-001',
                'rfid_uid': 'B1000001',
                'item_name': 'Demo Speaker',
                'category': 'Audio Visual',
                'description': 'Presentation speaker used for RFID borrowing tests.',
                'total_quantity': 1,
                'available_quantity': 1,
                'status': 'Available',
            },
            {
                'item_code': 'DEMO-PROJ-001',
                'rfid_uid': 'B1000002',
                'item_name': 'Demo Projector',
                'category': 'Audio Visual',
                'description': 'Projector with an active demo borrow transaction.',
                'total_quantity': 1,
                'available_quantity': 0,
                'status': 'Borrowed',
            },
            {
                'item_code': 'DEMO-HDMI-001',
                'rfid_uid': 'B1000003',
                'item_name': 'Demo HDMI Cable',
                'category': 'Cable',
                'description': 'Available HDMI cable for quick borrow tests.',
                'total_quantity': 1,
                'available_quantity': 1,
                'status': 'Available',
            },
            {
                'item_code': 'DEMO-DRL-001',
                'rfid_uid': 'B1000004',
                'item_name': 'Demo Drill',
                'category': 'Tools',
                'description': 'Maintenance item used to test red LED/access denied behavior.',
                'total_quantity': 1,
                'available_quantity': 0,
                'status': 'Maintenance',
            },
        ]

        item_objects = {}
        for data in items:
            item, _ = Item.objects.update_or_create(
                item_code=data['item_code'],
                defaults=data,
            )
            item_objects[data['item_code']] = item

        Transaction.objects.update_or_create(
            borrower=borrower_objects['DEMO-0002'],
            item=item_objects['DEMO-PROJ-001'],
            status='Borrowed',
            defaults={
                'processed_by': staff,
                'due_time': timezone.now() + timedelta(days=1),
                'borrowed_condition': 'Good',
                'notes': 'Demo active borrow transaction.',
            },
        )

        settings_obj = SystemSettings.load()
        settings_obj.school_name = 'Campus Equipment Borrowing and Monitoring System'
        settings_obj.rfid_reader_port = 'COM3'
        settings_obj.rfid_reader_baud = 9600
        settings_obj.item_categories = 'Audio Visual, Cable, Tools, Laboratory, Sports'
        settings_obj.save()

        self.stdout.write(self.style.SUCCESS('Demo database data created.'))
        self.stdout.write('Admin login: demo_admin / DemoAdmin123!')
        self.stdout.write('Staff login: demo_staff / DemoStaff123!')

    def create_user(self, username, password, role, **defaults):
        user, created = User.objects.update_or_create(
            username=username,
            defaults={
                'first_name': defaults.get('first_name', ''),
                'last_name': defaults.get('last_name', ''),
                'email': defaults.get('email', ''),
                'is_staff': defaults.get('is_staff', False),
                'is_superuser': defaults.get('is_superuser', False),
                'is_active': True,
            },
        )
        if created or not user.has_usable_password():
            user.set_password(password)
            user.save(update_fields=['password'])
        user.profile.role = role
        user.profile.save(update_fields=['role', 'updated_at'])
        return user

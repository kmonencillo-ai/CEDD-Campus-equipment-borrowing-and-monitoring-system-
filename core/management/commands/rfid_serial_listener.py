import json
import time
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import ActivityLog, Borrower, Item, RFIDScanLog, SystemSettings, Transaction, normalize_rfid_uid
from core.services import TransactionServiceError, create_borrow_transaction, return_active_item_transaction


class Command(BaseCommand):
    help = 'Read RFID UIDs from a USB serial reader and process RFID scan or transaction events.'

    def add_arguments(self, parser):
        parser.add_argument('--port', help='Serial port, for example COM3. Defaults to SystemSettings.rfid_reader_port.')
        parser.add_argument('--baud', type=int, help='Serial baud rate. Defaults to SystemSettings.rfid_reader_baud.')
        parser.add_argument('--source', default='serial-reader', help='Label used in RFID scan logs.')
        parser.add_argument(
            '--mode',
            choices=['transaction', 'scan', 'enroll-borrower', 'enroll-item'],
            default='transaction',
            help='transaction mode borrows/returns; scan logs only; enroll modes assign the next scanned tag.',
        )
        parser.add_argument(
            '--borrower-timeout',
            type=int,
            default=300,
            help='Seconds to remember a borrower tag while waiting for an item tag.',
        )
        parser.add_argument(
            '--return-condition',
            default='Good',
            choices=['Excellent', 'Good', 'Fair', 'Damaged', 'Lost'],
            help='Condition used when a borrowed item tag is scanned for return.',
        )
        parser.add_argument('--borrower-id', help='Borrower ID used with --mode enroll-borrower.')
        parser.add_argument('--school-id', help='School ID used with --mode enroll-borrower.')
        parser.add_argument('--item-id', help='Item ID used with --mode enroll-item.')
        parser.add_argument('--item-code', help='Item code used with --mode enroll-item.')
        parser.add_argument('--replace', action='store_true', help='Replace an existing RFID UID on the target record.')
        parser.add_argument('--keep-listening', action='store_true', help='Keep listening after a successful enrollment.')
        parser.add_argument('--no-feedback', action='store_true', help='Do not send buzzer feedback commands to the reader.')
        parser.add_argument('--reconnect-delay', type=int, default=3, help='Seconds to wait before reconnecting after a serial error.')

    def handle(self, *args, **options):
        try:
            import serial
        except ImportError as exc:
            raise CommandError('pyserial is required. Install dependencies from requirements.txt.') from exc

        settings_obj = SystemSettings.load()
        port = options['port'] or settings_obj.rfid_reader_port
        baud = options['baud'] or settings_obj.rfid_reader_baud
        source = options['source']
        mode = options['mode']
        borrower_timeout = max(int(options['borrower_timeout'] or 60), 1)
        return_condition = options['return_condition']
        replace_existing = bool(options['replace'])
        keep_listening = bool(options['keep_listening'])
        feedback_enabled = not options['no_feedback']
        reconnect_delay = max(int(options['reconnect_delay'] or 3), 1)

        if not port:
            raise CommandError('RFID reader port is required. Pass --port COM3 or set it in SystemSettings.')
        if mode == 'enroll-borrower' and not options['borrower_id'] and not options['school_id']:
            raise CommandError('Use --borrower-id or --school-id with --mode enroll-borrower.')
        if mode == 'enroll-item' and not options['item_id'] and not options['item_code']:
            raise CommandError('Use --item-id or --item-code with --mode enroll-item.')

        self.stdout.write(self.style.SUCCESS(f'Listening for RFID scans on {port} at {baud} baud.'))
        if mode == 'transaction':
            self.stdout.write('Transaction mode: scan borrower then item to borrow; scan borrowed item to return.')
        elif mode == 'enroll-borrower':
            self.stdout.write('Enrollment mode: scan one RFID tag to assign it to the selected borrower.')
        elif mode == 'enroll-item':
            self.stdout.write('Enrollment mode: scan one RFID tag to assign it to the selected item.')
        else:
            self.stdout.write('Scan mode: scans are logged only.')
        self.stdout.write('Press Ctrl+C to stop.')

        pending_borrower = None
        pending_until = None
        last_heartbeat_at = None

        while True:
            try:
                with serial.Serial(port, baudrate=baud, timeout=1) as reader:
                    self.update_reader_heartbeat(mode, source, force=True)
                    self.stdout.write(self.style.SUCCESS(f'Connected to RFID reader on {port}.'))
                    while True:
                        now = timezone.now()
                        if not last_heartbeat_at or (now - last_heartbeat_at).total_seconds() >= 10:
                            self.update_reader_heartbeat(mode, source)
                            last_heartbeat_at = now

                        raw_line = reader.readline()
                        if not raw_line:
                            continue
                        self.update_reader_heartbeat(mode, source, force=True)
                        decoded_line = raw_line.decode('utf-8', errors='ignore').strip()
                        uid = normalize_rfid_uid(decoded_line)
                        if not uid:
                            if decoded_line:
                                self.stdout.write(f'Reader: {decoded_line}')
                            continue
                        if mode in {'enroll-borrower', 'enroll-item'}:
                            self.enroll_uid(uid, options, replace_existing, source)
                            scan = self.create_scan(uid, source, raw_line)
                            self.update_scan(scan, 'Enrolled', 'Access granted: RFID tag enrolled successfully.')
                            self.stdout.write(f'{scan.created_at:%Y-%m-%d %H:%M:%S} {scan.uid} -> {scan.target_type}')
                            self.send_reader_feedback(reader, 'G', feedback_enabled)
                            if not keep_listening:
                                return
                            continue
                        scan = self.create_scan(uid, source, raw_line)
                        self.stdout.write(f'{scan.created_at:%Y-%m-%d %H:%M:%S} {scan.uid} -> {scan.target_type}')
                        if mode == 'transaction':
                            pending_borrower, pending_until, feedback = self.process_transaction_scan(
                                scan,
                                pending_borrower,
                                pending_until,
                                borrower_timeout,
                                return_condition,
                                source,
                            )
                        else:
                            feedback = self.get_scan_mode_feedback(scan)
                        self.send_reader_feedback(reader, feedback, feedback_enabled)
            except KeyboardInterrupt:
                self.mark_reader_stopped(mode, source, 'stopped')
                self.stdout.write(self.style.WARNING('RFID serial listener stopped.'))
                return
            except (serial.SerialException, OSError) as exc:
                self.mark_reader_stopped(mode, source, 'error')
                self.stdout.write(
                    self.style.WARNING(
                        f'Could not read from {port}: {exc}. Retrying in {reconnect_delay}s...'
                    )
                )
                time.sleep(reconnect_delay)

    def update_reader_heartbeat(self, mode, source, force=False):
        settings_obj = SystemSettings.load()
        now = timezone.now()
        if (
            not force
            and settings_obj.rfid_reader_last_seen_at
            and (now - settings_obj.rfid_reader_last_seen_at).total_seconds() < 5
        ):
            return
        settings_obj.rfid_reader_last_seen_at = now
        settings_obj.rfid_reader_mode = mode
        settings_obj.rfid_reader_status = f'listening:{source}'[:40]
        settings_obj.save(update_fields=[
            'rfid_reader_last_seen_at',
            'rfid_reader_mode',
            'rfid_reader_status',
            'updated_at',
        ])

    def mark_reader_stopped(self, mode, source, status):
        settings_obj = SystemSettings.load()
        settings_obj.rfid_reader_mode = mode
        settings_obj.rfid_reader_status = f'{status}:{source}'[:40]
        settings_obj.save(update_fields=['rfid_reader_mode', 'rfid_reader_status', 'updated_at'])

    def send_reader_feedback(self, reader, feedback, enabled=True):
        if not enabled or feedback not in {'G', 'R'}:
            return
        try:
            reader.write(f'{feedback}\n'.encode('ascii'))
            reader.flush()
        except Exception as exc:
            self.stdout.write(self.style.WARNING(f'Could not send reader feedback: {exc}'))

    def get_scan_mode_feedback(self, scan):
        if scan.borrower:
            return 'G' if scan.borrower.active_status else 'R'
        if scan.item:
            return 'G' if scan.item.status == 'Available' and scan.item.available_quantity > 0 else 'R'
        return 'R'

    def enroll_uid(self, uid, options, replace_existing, source):
        if Borrower.objects.filter(rfid_uid__iexact=uid).exists() or Item.objects.filter(rfid_uid__iexact=uid).exists():
            raise CommandError(f'RFID UID "{uid}" is already assigned.')

        if options['mode'] == 'enroll-borrower':
            borrower_qs = Borrower.objects.filter(is_archived=False)
            borrower = (
                borrower_qs.filter(pk=options['borrower_id']).first()
                if options['borrower_id']
                else borrower_qs.filter(school_id__iexact=options['school_id']).first()
            )
            if not borrower:
                raise CommandError('Borrower was not found.')
            if borrower.rfid_uid and not replace_existing:
                raise CommandError('This borrower already has an RFID tag. Add --replace to replace it.')

            previous_uid = borrower.rfid_uid or ''
            borrower.rfid_uid = uid
            borrower.full_clean()
            borrower.save(update_fields=['rfid_uid', 'updated_at'])
            description = f'RFID UID "{uid}" enrolled to borrower "{borrower.full_name}" from {source}.'
            if previous_uid:
                description += f' Previous UID was "{previous_uid}".'
            ActivityLog.objects.create(action='RFID Enrollment', description=description)
            self.stdout.write(self.style.SUCCESS(f'Enrolled borrower tag: {borrower.full_name} <- {uid}'))
            return borrower

        item_qs = Item.objects.filter(is_archived=False)
        item = (
            item_qs.filter(pk=options['item_id']).first()
            if options['item_id']
            else item_qs.filter(item_code__iexact=options['item_code']).first()
        )
        if not item:
            raise CommandError('Item was not found.')
        if item.rfid_uid and not replace_existing:
            raise CommandError('This item already has an RFID tag. Add --replace to replace it.')

        previous_uid = item.rfid_uid or ''
        item.rfid_uid = uid
        item.full_clean()
        item.save(update_fields=['rfid_uid', 'updated_at'])
        description = f'RFID UID "{uid}" enrolled to item "{item.item_name}" ({item.item_code}) from {source}.'
        if previous_uid:
            description += f' Previous UID was "{previous_uid}".'
        ActivityLog.objects.create(action='RFID Enrollment', description=description)
        self.stdout.write(self.style.SUCCESS(f'Enrolled item tag: {item.item_name} <- {uid}'))
        return item

    def create_scan(self, uid, source, raw_line):
        borrower = Borrower.objects.filter(rfid_uid__iexact=uid, is_archived=False).first()
        item = Item.objects.filter(rfid_uid__iexact=uid, is_archived=False).first()
        target_type = 'Unknown'

        if borrower:
            target_type = 'Borrower'
        elif item:
            target_type = 'Item'

        scan = RFIDScanLog.objects.create(
            uid=uid,
            source=source,
            target_type=target_type,
            borrower=borrower,
            item=item,
            raw_payload=json.dumps({'serial_line': raw_line.decode('utf-8', errors='ignore')}),
        )
        ActivityLog.objects.create(
            action='RFID Scan',
            description=f'RFID UID "{uid}" scanned from {source}; matched {target_type}.',
        )
        return scan

    def update_scan(self, scan, event_type, message, transaction_record=None):
        scan.event_type = event_type
        scan.message = (message or '')[:255]
        scan.transaction = transaction_record
        scan.save(update_fields=['event_type', 'message', 'transaction', 'updated_at'])
        return scan

    def process_transaction_scan(
        self,
        scan,
        pending_borrower,
        pending_until,
        borrower_timeout,
        return_condition,
        source,
    ):
        now = timezone.now()
        if pending_until and now > pending_until:
            pending_borrower = None
            pending_until = None

        if scan.borrower:
            if not scan.borrower.active_status:
                message = f'Access denied: {scan.borrower.full_name} is inactive.'
                self.stdout.write(self.style.ERROR(message))
                self.update_scan(scan, 'Blocked', message)
                return None, None, 'R'

            pending_until = now + timedelta(seconds=borrower_timeout)
            self.stdout.write(
                self.style.SUCCESS(
                    f'Borrower ready: {scan.borrower.full_name}. Scan an available item within {borrower_timeout}s.'
                )
            )
            self.update_scan(
                scan,
                'Waiting',
                f'Access granted: {scan.borrower.full_name}. Scan an item tag to borrow.',
            )
            return scan.borrower, pending_until, 'G'

        if not scan.item:
            self.stdout.write(self.style.WARNING('Unknown RFID tag. Enroll it before using transaction mode.'))
            self.update_scan(scan, 'Unknown', 'Access denied: RFID UID not registered. Enroll this tag before using transactions.')
            return pending_borrower, pending_until, 'R'

        item = Item.objects.get(pk=scan.item_id)
        if not pending_borrower:
            pending_borrower, pending_until = self.find_recent_waiting_borrower(borrower_timeout)

        if pending_borrower:
            if item.status != 'Available' or item.available_quantity < 1:
                active_transaction = self.find_active_item_transaction(item)
                if active_transaction:
                    transaction_record, feedback = self.return_item_scan(scan, item, return_condition, source)
                    if transaction_record:
                        return None, None, feedback
                    return pending_borrower, pending_until, feedback

                message = f'Access denied: {item.item_name} is not available for borrowing.'
                self.stdout.write(self.style.ERROR(message))
                self.update_scan(scan, 'Blocked', message)
                return pending_borrower, pending_until, 'R'

            try:
                transaction_record = create_borrow_transaction(
                    pending_borrower,
                    item,
                    source=source,
                )
            except TransactionServiceError as exc:
                self.stdout.write(self.style.ERROR(f'Borrow blocked: {exc.message}'))
                self.update_scan(scan, 'Blocked', f'Access denied: {exc.message}')
                return pending_borrower, pending_until, 'R'

            self.stdout.write(
                self.style.SUCCESS(
                    f'Borrowed: {transaction_record.borrower.full_name} -> {transaction_record.item.item_name}'
                )
            )
            self.update_scan(
                scan,
                'Borrowed',
                f'Access granted: Borrowed {transaction_record.item.item_name} to {transaction_record.borrower.full_name}.',
                transaction_record,
            )
            self.consume_waiting_borrower(pending_borrower, transaction_record)
            return None, None, 'G'

        if item.status == 'Available' and item.available_quantity > 0:
            message = f'Access granted: {item.item_name} is available. Scan a borrower card first to borrow it.'
            self.stdout.write(self.style.SUCCESS(message))
            self.update_scan(scan, 'Scan', message)
            return None, None, 'G'

        transaction_record, feedback = self.return_item_scan(scan, item, return_condition, source)
        if not transaction_record:
            return pending_borrower, pending_until, feedback

        return None, None, feedback

    def return_item_scan(self, scan, item, return_condition, source):
        try:
            transaction_record = return_active_item_transaction(
                item,
                returned_condition=return_condition,
                source=source,
            )
        except TransactionServiceError as exc:
            self.stdout.write(self.style.WARNING(f'Return skipped: {exc.message}'))
            self.update_scan(scan, 'Blocked', f'Access denied: {exc.message}')
            return None, 'R'

        self.stdout.write(
            self.style.SUCCESS(
                f'Returned: {transaction_record.borrower.full_name} -> {transaction_record.item.item_name}'
            )
        )
        self.update_scan(
            scan,
            'Returned',
            f'Access granted: Returned {transaction_record.item.item_name} from {transaction_record.borrower.full_name}.',
            transaction_record,
        )
        return transaction_record, 'G'

    def find_active_item_transaction(self, item):
        return (
            Transaction.objects
            .filter(item=item, status__in=['Borrowed', 'Overdue'])
            .order_by('due_time', '-borrow_time')
            .first()
        )

    def find_recent_waiting_borrower(self, borrower_timeout):
        cutoff = timezone.now() - timedelta(seconds=borrower_timeout)
        waiting_scan = (
            RFIDScanLog.objects
            .select_related('borrower')
            .filter(
                borrower__isnull=False,
                event_type='Waiting',
                transaction__isnull=True,
                created_at__gte=cutoff,
            )
            .order_by('-created_at')
            .first()
        )
        if not waiting_scan:
            return None, None

        pending_until = waiting_scan.created_at + timedelta(seconds=borrower_timeout)
        return waiting_scan.borrower, pending_until

    def consume_waiting_borrower(self, borrower, transaction_record):
        waiting_scan = (
            RFIDScanLog.objects
            .filter(
                borrower=borrower,
                event_type='Waiting',
                transaction__isnull=True,
            )
            .order_by('-created_at')
            .first()
        )
        if waiting_scan:
            waiting_scan.transaction = transaction_record
            waiting_scan.save(update_fields=['transaction', 'updated_at'])

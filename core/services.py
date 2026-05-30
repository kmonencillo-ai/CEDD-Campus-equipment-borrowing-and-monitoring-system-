from datetime import timedelta

from django.db import transaction as db_transaction
from django.utils import timezone

from .models import ActivityLog, Borrower, Item, MaintenanceRecord, SystemSettings, Transaction


class TransactionServiceError(Exception):
    def __init__(self, message, code='invalid'):
        super().__init__(message)
        self.message = message
        self.code = code


def mark_overdue_transactions(now=None):
    settings_obj = SystemSettings.load()
    current_time = now or timezone.now()
    grace_days = max(int(settings_obj.overdue_grace_period_days or 0), 0)
    overdue_cutoff = current_time - timedelta(days=grace_days)
    updated_count = 0

    with db_transaction.atomic():
        overdue_transactions = Transaction.objects.select_for_update().filter(
            status='Borrowed',
            due_time__isnull=False,
            due_time__lt=overdue_cutoff,
            borrower__is_archived=False,
            item__is_archived=False,
        )

        for transaction_record in overdue_transactions:
            transaction_record.status = 'Overdue'
            transaction_record.save(update_fields=['status', 'updated_at'])
            updated_count += 1

    return updated_count


def get_default_due_time(now=None):
    settings_obj = SystemSettings.load()
    default_days = max(int(settings_obj.default_borrow_duration_days or 1), 1)
    return (now or timezone.now()) + timedelta(days=default_days)


def _processed_by_label(processed_by):
    if processed_by and getattr(processed_by, 'is_authenticated', False):
        return processed_by.username
    return 'RFID hardware'


def create_borrow_transaction(
    borrower,
    item,
    due_time=None,
    borrowed_condition='Good',
    notes='',
    processed_by=None,
    source='rfid-reader',
):
    mark_overdue_transactions()

    with db_transaction.atomic():
        locked_borrower = Borrower.objects.select_for_update().get(pk=borrower.pk, is_archived=False)
        locked_item = Item.objects.select_for_update().get(pk=item.pk, is_archived=False)

        if not locked_borrower.active_status:
            raise TransactionServiceError('Borrower is inactive or suspended.', code='inactive_borrower')

        if locked_item.status != 'Available' or locked_item.available_quantity < 1:
            raise TransactionServiceError('Item is not available for borrowing.', code='item_unavailable')

        settings_obj = SystemSettings.load()
        active_borrow_count = Transaction.objects.filter(
            borrower=locked_borrower,
            status__in=['Borrowed', 'Overdue'],
        ).count()
        if settings_obj.borrow_limit and active_borrow_count >= settings_obj.borrow_limit:
            raise TransactionServiceError(
                f'Borrow limit reached ({active_borrow_count}/{settings_obj.borrow_limit}).',
                code='borrow_limit_reached',
            )

        transaction_record = Transaction.objects.create(
            borrower=locked_borrower,
            item=locked_item,
            processed_by=processed_by if processed_by and getattr(processed_by, 'is_authenticated', False) else None,
            due_time=due_time or get_default_due_time(),
            borrowed_condition=borrowed_condition or 'Good',
            notes=notes or '',
            status='Borrowed',
            borrow_time=timezone.now(),
            return_time=None,
        )

        locked_item.available_quantity = max(locked_item.available_quantity - 1, 0)
        locked_item.sync_status_from_quantity()
        locked_item.save(update_fields=['available_quantity', 'status', 'updated_at'])

    due_time_text = timezone.localtime(transaction_record.due_time).strftime('%Y-%m-%d %H:%M')
    ActivityLog.objects.create(
        user=processed_by if processed_by and getattr(processed_by, 'is_authenticated', False) else None,
        action='RFID Borrow Item',
        description=(
            f'Borrower "{transaction_record.borrower.full_name}" borrowed '
            f'"{transaction_record.item.item_name}" through {source}. '
            f'Due on {due_time_text}. Processed by {_processed_by_label(processed_by)}.'
        ),
    )
    return transaction_record


def return_transaction_record(
    transaction_record,
    returned_condition='Good',
    notes='',
    processed_by=None,
    source='rfid-reader',
):
    with db_transaction.atomic():
        locked_transaction = (
            Transaction.objects.select_for_update()
            .select_related('borrower', 'item')
            .get(pk=transaction_record.pk)
        )

        if locked_transaction.status == 'Returned':
            raise TransactionServiceError('This item has already been returned.', code='already_returned')

        if locked_transaction.status not in {'Borrowed', 'Overdue'}:
            raise TransactionServiceError('Invalid return transaction.', code='invalid_return')

        locked_item = Item.objects.select_for_update().get(pk=locked_transaction.item_id)
        locked_transaction.returned_condition = returned_condition or 'Good'
        locked_transaction.notes = notes or ''
        locked_transaction.status = 'Returned'
        locked_transaction.return_time = timezone.now()
        locked_transaction.save(update_fields=['returned_condition', 'notes', 'status', 'return_time', 'updated_at'])

        if locked_transaction.returned_condition == 'Damaged':
            locked_item.status = 'Maintenance'
            locked_item.available_quantity = 0
            MaintenanceRecord.objects.create(
                item=locked_item,
                reported_by=processed_by if processed_by and getattr(processed_by, 'is_authenticated', False) else None,
                previous_status='Borrowed',
                new_status='Maintenance',
                notes=locked_transaction.notes or 'Returned in damaged condition.',
            )
            locked_item.save(update_fields=['available_quantity', 'status', 'updated_at'])
        elif locked_transaction.returned_condition == 'Lost':
            locked_item.status = 'Retired'
            locked_item.available_quantity = 0
            locked_item.save(update_fields=['available_quantity', 'status', 'updated_at'])
        else:
            locked_item.available_quantity = min(
                locked_item.available_quantity + 1,
                locked_item.total_quantity,
            )
            locked_item.sync_status_from_quantity()
            locked_item.save(update_fields=['available_quantity', 'status', 'updated_at'])

        locked_transaction.item = locked_item

    ActivityLog.objects.create(
        user=processed_by if processed_by and getattr(processed_by, 'is_authenticated', False) else None,
        action='RFID Return Item',
        description=(
            f'Borrower "{locked_transaction.borrower.full_name}" returned '
            f'"{locked_transaction.item.item_name}" through {source}. '
            f'Condition: {locked_transaction.returned_condition}. '
            f'Processed by {_processed_by_label(processed_by)}.'
        ),
    )
    return locked_transaction


def return_active_item_transaction(item, returned_condition='Good', notes='', processed_by=None, source='rfid-reader'):
    mark_overdue_transactions()
    transaction_record = (
        Transaction.objects.filter(
            item=item,
            status__in=['Borrowed', 'Overdue'],
            borrower__is_archived=False,
            item__is_archived=False,
        )
        .select_related('borrower', 'item')
        .order_by('due_time', '-borrow_time')
        .first()
    )
    if not transaction_record:
        raise TransactionServiceError('No active borrow transaction found for this item.', code='no_active_transaction')
    return return_transaction_record(
        transaction_record,
        returned_condition=returned_condition,
        notes=notes,
        processed_by=processed_by,
        source=source,
    )

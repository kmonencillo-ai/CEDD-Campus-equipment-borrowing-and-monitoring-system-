from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


def normalize_rfid_uid(value):
    if value is None:
        return None
    text = str(value).strip().upper()
    if 'UID' in text:
        text = text.split('UID', 1)[1]
    elif any(character not in '0123456789ABCDEF :-_\t\r\n' for character in text):
        return None
    normalized = ''.join(character for character in text if character in '0123456789ABCDEF')
    if len(normalized) < 4 or len(normalized) % 2:
        return None
    return normalized


class Borrower(models.Model):
    full_name = models.CharField(max_length=255)
    school_id = models.CharField(max_length=50, unique=True)
    rfid_uid = models.CharField(max_length=64, unique=True, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    program = models.CharField(max_length=100, blank=True, null=True)
    section = models.CharField(max_length=100, blank=True, null=True)
    active_status = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.full_name} ({self.school_id})"

    def clean(self):
        self.rfid_uid = normalize_rfid_uid(self.rfid_uid)
        if not self.full_name.strip():
            raise ValidationError({'full_name': 'Full name is required.'})
        if not self.school_id.strip():
            raise ValidationError({'school_id': 'School ID is required.'})


class Item(models.Model):
    STATUS_CHOICES = [
        ('Available', 'Available'),
        ('Borrowed', 'Borrowed'),
        ('Maintenance', 'Maintenance'),
        ('Retired', 'Retired'),
    ]

    item_code = models.CharField(max_length=50, unique=True)
    rfid_uid = models.CharField(max_length=64, unique=True, blank=True, null=True)
    item_name = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    total_quantity = models.PositiveIntegerField(default=1)
    available_quantity = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Available')
    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.item_name} ({self.item_code})"

    def clean(self):
        self.rfid_uid = normalize_rfid_uid(self.rfid_uid)
        errors = {}
        if not self.item_code.strip():
            errors['item_code'] = 'Item code is required.'
        if not self.item_name.strip():
            errors['item_name'] = 'Item name is required.'
        if not self.category.strip():
            errors['category'] = 'Category is required.'
        if self.total_quantity < 1:
            errors['total_quantity'] = 'Total quantity must be at least 1.'
        if self.available_quantity > self.total_quantity:
            errors['available_quantity'] = 'Available quantity cannot exceed total quantity.'
        if self.status in {'Maintenance', 'Retired'} and self.available_quantity:
            errors['available_quantity'] = 'Maintenance or retired items cannot have available units.'
        if errors:
            raise ValidationError(errors)

    def sync_status_from_quantity(self):
        if self.status in {'Maintenance', 'Retired'}:
            self.available_quantity = 0
        elif self.available_quantity > 0:
            self.status = 'Available'
        else:
            self.status = 'Borrowed'


class Transaction(models.Model):
    CONDITION_CHOICES = [
        ('Excellent', 'Excellent'),
        ('Good', 'Good'),
        ('Fair', 'Fair'),
        ('Damaged', 'Damaged'),
        ('Lost', 'Lost'),
    ]

    STATUS_CHOICES = [
        ('Borrowed', 'Borrowed'),
        ('Returned', 'Returned'),
        ('Overdue', 'Overdue'),
    ]

    borrower = models.ForeignKey(Borrower, on_delete=models.PROTECT)
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    processed_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    borrow_time = models.DateTimeField(auto_now_add=True)
    due_time = models.DateTimeField(blank=True, null=True)
    return_time = models.DateTimeField(blank=True, null=True)
    borrowed_condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, default='Good')
    returned_condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Borrowed')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['status'], name='core_tr_status_idx'),
            models.Index(fields=['borrow_time'], name='core_tr_borrow_idx'),
            models.Index(fields=['due_time'], name='core_tr_due_idx'),
            models.Index(fields=['return_time'], name='core_tr_return_idx'),
        ]
        constraints = []

    def __str__(self):
        return f"{self.borrower.full_name} - {self.item.item_name}"

    @property
    def days_overdue(self):
        if not self.due_time or self.status not in {'Borrowed', 'Overdue'}:
            return 0
        now = timezone.now()
        if now <= self.due_time:
            return 0
        local_due_date = timezone.localtime(self.due_time).date()
        local_today = timezone.localdate()
        return max((local_today - local_due_date).days, 1)

    def clean(self):
        errors = {}
        if self.return_time and self.borrow_time and self.return_time < self.borrow_time:
            errors['return_time'] = 'Return time cannot be earlier than borrow time.'
        if self.status == 'Returned' and not self.return_time:
            errors['return_time'] = 'Returned transactions must have a return time.'
        if self.status in {'Borrowed', 'Overdue'} and self.return_time:
            errors['return_time'] = 'Active borrow transactions cannot have a return time.'
        if errors:
            raise ValidationError(errors)


class NotificationLog(models.Model):
    CHANNEL_CHOICES = [
        ('Email', 'Email'),
        ('Telegram', 'Telegram'),
    ]

    STATUS_CHOICES = [
        ('Sent', 'Sent'),
        ('Failed', 'Failed'),
        ('Skipped', 'Skipped'),
    ]

    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    recipient = models.CharField(max_length=255, blank=True)
    event_type = models.CharField(max_length=100)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    error_message = models.TextField(blank=True)
    triggered_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    transaction = models.ForeignKey('Transaction', on_delete=models.SET_NULL, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.channel} - {self.event_type} - {self.status}"


class SystemSettings(models.Model):
    school_name = models.CharField(max_length=255, default='Campus Equipment Borrowing & Monitoring System')
    school_logo_url = models.URLField(blank=True)
    default_borrow_duration_days = models.PositiveIntegerField(default=1)
    borrow_limit = models.PositiveIntegerField(default=3)
    overdue_grace_period_days = models.PositiveIntegerField(default=0)
    reminder_days_before_due = models.PositiveIntegerField(default=1)
    rfid_reader_port = models.CharField(max_length=50, blank=True)
    rfid_reader_baud = models.PositiveIntegerField(default=9600)
    rfid_reader_last_seen_at = models.DateTimeField(blank=True, null=True)
    rfid_reader_mode = models.CharField(max_length=40, blank=True)
    rfid_reader_status = models.CharField(max_length=40, blank=True)
    item_categories = models.TextField(
        blank=True,
        help_text='Comma-separated list of item categories such as AV, Lab, Sports, Tools.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.school_name

    @classmethod
    def load(cls):
        settings_obj, _ = cls.objects.get_or_create(pk=1)
        return settings_obj


class ActivityLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    action = models.CharField(max_length=100)
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return self.action

    def save(self, *args, **kwargs):
        if self.pk and ActivityLog.objects.filter(pk=self.pk).exists():
            raise ValidationError('Activity log entries are immutable and cannot be edited.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Activity log entries are immutable and cannot be deleted.')


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('Admin', 'Admin'),
        ('Staff', 'Staff'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='Staff')
    profile_photo = models.ImageField(upload_to='profile_photos/', blank=True, null=True)
    notify_by_email = models.BooleanField(default=True)
    notify_by_telegram = models.BooleanField(default=True)
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(blank=True, null=True)
    last_failed_login_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"

    def is_login_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def clear_login_lock(self):
        self.failed_login_attempts = 0
        self.locked_until = None
        self.last_failed_login_at = None


class MaintenanceRecord(models.Model):
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name='maintenance_records')
    reported_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    previous_status = models.CharField(max_length=20)
    new_status = models.CharField(max_length=20)
    notes = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.item.item_name} - {self.new_status}"


class RFIDScanLog(models.Model):
    TARGET_CHOICES = [
        ('Borrower', 'Borrower'),
        ('Item', 'Item'),
        ('Unknown', 'Unknown'),
    ]
    EVENT_CHOICES = [
        ('Scan', 'Scan'),
        ('Waiting', 'Waiting'),
        ('Borrowed', 'Borrowed'),
        ('Returned', 'Returned'),
        ('Blocked', 'Blocked'),
        ('Unknown', 'Unknown'),
        ('Enrolled', 'Enrolled'),
    ]

    uid = models.CharField(max_length=64, db_index=True)
    source = models.CharField(max_length=100, blank=True)
    target_type = models.CharField(max_length=20, choices=TARGET_CHOICES, default='Unknown')
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES, default='Scan')
    message = models.CharField(max_length=255, blank=True)
    borrower = models.ForeignKey(Borrower, on_delete=models.SET_NULL, blank=True, null=True)
    item = models.ForeignKey(Item, on_delete=models.SET_NULL, blank=True, null=True)
    transaction = models.ForeignKey(Transaction, on_delete=models.SET_NULL, blank=True, null=True)
    raw_payload = models.TextField(blank=True)
    scanned_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['uid'], name='core_rfid_uid_idx'),
            models.Index(fields=['created_at'], name='core_rfid_created_idx'),
        ]

    def __str__(self):
        return f"{self.uid} - {self.target_type}"


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    if created:
        UserProfile.objects.get_or_create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, raw=False, **kwargs):
    if raw:
        return
    UserProfile.objects.get_or_create(user=instance)

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0015_transaction_processed_by'),
    ]

    operations = [
        migrations.AddField(
            model_name='rfidscanlog',
            name='event_type',
            field=models.CharField(
                choices=[
                    ('Scan', 'Scan'),
                    ('Waiting', 'Waiting'),
                    ('Borrowed', 'Borrowed'),
                    ('Returned', 'Returned'),
                    ('Blocked', 'Blocked'),
                    ('Unknown', 'Unknown'),
                    ('Enrolled', 'Enrolled'),
                ],
                default='Scan',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='rfidscanlog',
            name='message',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='rfidscanlog',
            name='transaction',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                to='core.transaction',
            ),
        ),
    ]

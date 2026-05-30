from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0016_rfidscanlog_event_details'),
    ]

    operations = [
        migrations.AddField(
            model_name='systemsettings',
            name='rfid_reader_last_seen_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='systemsettings',
            name='rfid_reader_mode',
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name='systemsettings',
            name='rfid_reader_status',
            field=models.CharField(blank=True, max_length=40),
        ),
    ]

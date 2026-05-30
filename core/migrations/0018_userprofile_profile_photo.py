from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0017_systemsettings_rfid_reader_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='profile_photo',
            field=models.ImageField(blank=True, null=True, upload_to='profile_photos/'),
        ),
    ]

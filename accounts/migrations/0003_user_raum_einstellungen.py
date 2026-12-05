from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_user_session_version'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='raum_einstellungen',
            field=models.JSONField(blank=True, default=dict, editable=False, verbose_name='Raumeinstellungen'),
        ),
    ]

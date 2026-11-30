from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('operations', '0004_m5_reports')]

    operations = [
        migrations.AddField(model_name='location', name='is_active', field=models.BooleanField(default=True)),
        migrations.AddField(model_name='complaint', name='location_detail', field=models.CharField(blank=True, max_length=240)),
    ]

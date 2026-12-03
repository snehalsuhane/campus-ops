from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('operations', '0005_location_catalog')]

    operations = [
        migrations.AddField(
            model_name='complaint',
            name='equipment_detail',
            field=models.CharField(blank=True, max_length=240),
        ),
    ]

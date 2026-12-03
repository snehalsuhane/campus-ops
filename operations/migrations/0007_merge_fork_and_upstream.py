"""Join both released migration paths without discarding either branch's fields."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('operations', '0005_notification_event_identity'),
        ('operations', '0006_complaint_equipment_detail'),
    ]

    operations = [
        # Both 0004 migrations fixed the same accessor using different names.
        # Set the final state explicitly regardless of which branch ran first.
        migrations.AlterField(
            model_name='maintenancefinding',
            name='checklist_result',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='finding_records',
                to='operations.checklistresult',
            ),
        ),
    ]

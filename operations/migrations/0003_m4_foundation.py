# Generated for M4 Sprint 0 — Asset/WorkOrder/Incident schema additions
# and Sprint B/C/D new models.

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0002_deliveryattempt_escalationevent_notification_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # ----------------------------------------------------------------
        # Sprint 0: Extend existing models
        # ----------------------------------------------------------------

        # Asset: metadata + soft-delete flag
        migrations.AddField(
            model_name='asset',
            name='manufacturer',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='asset',
            name='model_number',
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name='asset',
            name='installed_at',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='asset',
            name='is_active',
            field=models.BooleanField(
                default=True,
                help_text='Inactive assets are archived; historical work orders are preserved.',
            ),
        ),

        # Incident: canonical FK for incident merging
        migrations.AddField(
            model_name='incident',
            name='canonical',
            field=models.ForeignKey(
                blank=True,
                help_text='Set when this incident is merged into another.',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='duplicates',
                to='operations.incident',
            ),
        ),

        # WorkOrder: asset FK, root_cause, merged_into, new index
        migrations.AddField(
            model_name='workorder',
            name='asset',
            field=models.ForeignKey(
                blank=True,
                help_text='Populated for maintenance WOs; complaint WOs inherit via Complaint.asset.',
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='work_orders',
                to='operations.asset',
            ),
        ),
        migrations.AddField(
            model_name='workorder',
            name='root_cause',
            field=models.TextField(
                blank=True,
                help_text='Technician description of why the fault occurred.',
            ),
        ),
        migrations.AddField(
            model_name='workorder',
            name='merged_into',
            field=models.ForeignKey(
                blank=True,
                help_text='Points to the canonical WO when this one is merged.',
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='merged_orders',
                to='operations.workorder',
            ),
        ),
        migrations.AddIndex(
            model_name='workorder',
            index=models.Index(fields=['asset', 'state'], name='operations__asset_id_state_idx'),
        ),

        # ----------------------------------------------------------------
        # Sprint B: MaintenanceSchedule
        # ----------------------------------------------------------------
        migrations.CreateModel(
            name='MaintenanceSchedule',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('category', models.CharField(choices=[('lighting', 'Lighting'), ('electrical', 'Electrical'), ('hvac', 'Air conditioning'), ('plumbing', 'Water & plumbing'), ('safety', 'Fire & safety'), ('other', 'Other')], max_length=20)),
                ('title', models.CharField(max_length=160)),
                ('description', models.TextField(blank=True)),
                ('interval_days', models.PositiveIntegerField(help_text='Recurrence interval in days (7, 30, 90, 180, 365).')),
                ('checklist_template', models.JSONField(default=list, help_text='List of {id, label, required} items for the inspection checklist.')),
                ('start_date', models.DateField(help_text='Recurrence anchor — first scheduled date.')),
                ('next_due_date', models.DateField(help_text='Next expected occurrence date (maintained by generator).')),
                ('last_generated_at', models.DateTimeField(blank=True, null=True)),
                ('generation_policy', models.CharField(choices=[('catch_up', 'Generate all missed occurrences on catch-up'), ('skip_missed', 'Skip missed periods; resume from today')], default='catch_up', max_length=20)),
                ('version', models.PositiveSmallIntegerField(default=1, help_text='Incremented when schedule parameters change; historical occurrences retain their snapshot.')),
                ('active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('asset', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='schedules', to='operations.asset')),
                ('location', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='schedules', to='operations.location')),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='maintained_schedules', to=settings.AUTH_USER_MODEL)),
                ('created_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='created_schedules', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['next_due_date']},
        ),
        migrations.AddConstraint(
            model_name='maintenanceschedule',
            constraint=models.CheckConstraint(
                check=(
                    models.Q(asset__isnull=False, location__isnull=True) |
                    models.Q(asset__isnull=True, location__isnull=False)
                ),
                name='schedule_has_exactly_one_target',
            ),
        ),

        # Sprint B: MaintenanceOccurrence
        migrations.CreateModel(
            name='MaintenanceOccurrence',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('due_date', models.DateField()),
                ('status', models.CharField(choices=[('pending', 'Pending generation'), ('generated', 'Work order generated'), ('completed', 'Inspection completed'), ('skipped', 'Skipped')], default='pending', max_length=20)),
                ('schedule_version', models.PositiveSmallIntegerField(help_text='Snapshot of schedule.version at generation time.')),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('skipped_at', models.DateTimeField(blank=True, null=True)),
                ('skip_reason', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('schedule', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='occurrences', to='operations.maintenanceschedule')),
                ('work_order', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='maintenance_occurrence', to='operations.workorder')),
                ('completed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='completed_occurrences', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['due_date']},
        ),
        migrations.AddConstraint(
            model_name='maintenanceoccurrence',
            constraint=models.UniqueConstraint(
                fields=['schedule', 'due_date'],
                name='unique_occurrence_per_schedule_date',
            ),
        ),

        # ----------------------------------------------------------------
        # Sprint C: ChecklistResult + MaintenanceFinding
        # ----------------------------------------------------------------
        migrations.CreateModel(
            name='ChecklistResult',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('checklist_snapshot', models.JSONField(help_text='Copy of schedule.checklist_template at submission time.')),
                ('items', models.JSONField(help_text='List of {id, label, checked, note} — one entry per checklist item.')),
                ('completed_at', models.DateTimeField(auto_now_add=True)),
                ('findings', models.TextField(blank=True, help_text='Free-text summary of inspection findings; non-empty when has_findings is True.')),
                ('has_findings', models.BooleanField(default=False)),
                ('reopened_at', models.DateTimeField(blank=True, null=True)),
                ('reopen_reason', models.TextField(blank=True)),
                ('occurrence', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='checklist_result', to='operations.maintenanceoccurrence')),
                ('completed_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='checklist_results', to=settings.AUTH_USER_MODEL)),
                ('reopened_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reopened_checklists', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-completed_at']},
        ),
        migrations.CreateModel(
            name='MaintenanceFinding',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('description', models.TextField()),
                ('severity', models.CharField(choices=[('low', 'Low — monitor at next inspection'), ('medium', 'Medium — schedule repair soon'), ('high', 'High — repair within this week'), ('critical', 'Critical — repair immediately')], max_length=20)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('checklist_result', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='findings', to='operations.checklistresult')),
                ('asset', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='maintenance_findings', to='operations.asset')),
                ('repair_work_order', models.OneToOneField(blank=True, help_text='Repair WO generated from this finding (source=maintenance).', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='maintenance_finding', to='operations.workorder')),
            ],
            options={'ordering': ['-created_at']},
        ),

        # ----------------------------------------------------------------
        # Sprint D: IncidentLink
        # ----------------------------------------------------------------
        migrations.CreateModel(
            name='IncidentLink',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reason', models.TextField()),
                ('ack_deadline_before', models.DateTimeField()),
                ('ack_deadline_after', models.DateTimeField()),
                ('res_deadline_before', models.DateTimeField()),
                ('res_deadline_after', models.DateTimeField()),
                ('priority_before', models.CharField(max_length=20)),
                ('priority_after', models.CharField(max_length=20)),
                ('linked_at', models.DateTimeField(auto_now_add=True)),
                ('canonical', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='absorbed_incidents', to='operations.incident')),
                ('merged', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='merged_into_link', to='operations.incident')),
                ('linked_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='incident_links', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-linked_at']},
        ),
        migrations.AddConstraint(
            model_name='incidentlink',
            constraint=models.UniqueConstraint(
                fields=['canonical', 'merged'],
                name='unique_incident_link',
            ),
        ),
    ]


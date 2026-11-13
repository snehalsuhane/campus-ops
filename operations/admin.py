from django.contrib import admin
from .models import Profile, Location, StaffScope, Asset, ResponsibilityMapping, Complaint, WorkOrder, ActionLog, ReportRun

admin.site.site_header = 'CampusOps configuration'
admin.site.site_title = 'CampusOps'
for model in [Profile, Location, StaffScope, Asset, ResponsibilityMapping]:
    admin.site.register(model)

@admin.register(Complaint, WorkOrder, ActionLog, ReportRun)
class ReadOnlyOperationalAdmin(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


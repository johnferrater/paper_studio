"""Read-only Django Admin registration for AuditLog.

Audit records cannot be added, changed, or deleted through the admin site.
"""

from django.contrib import admin
from django.contrib.admin import ModelAdmin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(ModelAdmin):
    list_display = (
        "timestamp",
        "actor",
        "actor_role",
        "action",
        "object_repr",
        "ip_address",
        "success",
    )
    list_filter = ("action", "actor_role", "success", "timestamp")
    search_fields = ("actor__username", "object_repr", "action")
    date_hierarchy = "timestamp"
    readonly_fields = [f.name for f in AuditLog._meta.get_fields()]
    ordering = ["-timestamp"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
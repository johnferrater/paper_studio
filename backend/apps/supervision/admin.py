from django.contrib import admin

from .models import Supervision


@admin.register(Supervision)
class SupervisionAdmin(admin.ModelAdmin):
    list_display = ("teacher", "student", "project", "status", "updated_at")
    list_filter = ("status", "created_at", "teacher", "student")
    search_fields = (
        "teacher__username",
        "teacher__email",
        "student__username",
        "student__email",
        "project__title",
    )
    list_select_related = ("teacher", "student", "project")
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("teacher", "student", "project")

from django.contrib import admin

from .models import Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("title", "authors", "year", "source_type", "project", "created_at")
    list_filter = ("source_type", "created_at", "project")
    search_fields = ("title", "authors", "publisher", "doi", "notes", "project__title")
    list_select_related = ("project",)
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("project",)
    fields = (
        ("title", "authors"),
        ("source_type", "year"),
        ("publisher", "doi"),
        "url",
        "notes",
        ("project", "created_by"),
        ("created_at", "updated_at"),
    )

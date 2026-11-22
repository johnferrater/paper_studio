from django.contrib import admin

from .models import Citation


@admin.register(Citation)
class CitationAdmin(admin.ModelAdmin):
    list_display = ("source", "style", "project", "created_by", "created_at")
    list_filter = ("style", "created_at", "project")
    search_fields = ("source__title", "formatted_text", "project__title")
    list_select_related = ("source", "project")
    date_hierarchy = "created_at"
    readonly_fields = ("formatted_text", "created_at", "updated_at")
    autocomplete_fields = ("project", "source")
    fields = ("project", "source", "style", "formatted_text", "created_by", "created_at")

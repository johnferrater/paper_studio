from django.contrib import admin

from .models import ProjectMembership


@admin.register(ProjectMembership)
class ProjectMembershipAdmin(admin.ModelAdmin):
    list_display = ("project", "user", "role", "joined_at")
    list_filter = ("role", "joined_at", "project")
    search_fields = ("project__title", "user__username", "user__email")
    list_select_related = ("project", "user")
    date_hierarchy = "joined_at"
    readonly_fields = ("joined_at",)
    autocomplete_fields = ("project", "user")

from django.contrib import admin

from apps.collaboration.models import ProjectMembership
from apps.supervision.models import Supervision

from .models import Chapter, Project


class ChapterInline(admin.TabularInline):
    model = Chapter
    extra = 0
    fields = ("number", "title", "status")
    ordering = ("number",)
    show_change_link = True


class ProjectMembershipInline(admin.TabularInline):
    model = ProjectMembership
    extra = 0
    fields = ("user", "role", "joined_at")
    readonly_fields = ("joined_at",)
    autocomplete_fields = ("user",)
    show_change_link = True


class SupervisionInline(admin.TabularInline):
    model = Supervision
    extra = 0
    fields = ("teacher", "student", "status")
    autocomplete_fields = ("teacher", "student")
    show_change_link = True


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "adviser", "status", "deadline", "updated_at")
    list_filter = ("status", "created_at", "deadline")
    search_fields = (
        "title",
        "abstract",
        "owner__username",
        "owner__email",
        "adviser__username",
        "adviser__email",
    )
    list_select_related = ("owner", "adviser")
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("owner", "adviser")
    fieldsets = (
        (None, {"fields": ("title", "abstract", "status", "deadline")}),
        ("People", {"fields": ("owner", "adviser")}),
        ("Audit", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )
    inlines = [ChapterInline, ProjectMembershipInline, SupervisionInline]


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = ("project", "number", "title", "status", "updated_at")
    list_filter = ("status", "project")
    search_fields = ("title", "project__title")
    list_select_related = ("project",)
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("project",)
    ordering = ("project", "number")

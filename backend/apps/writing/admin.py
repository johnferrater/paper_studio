from django.contrib import admin

from .models import ChapterDraft, ChapterReview


@admin.register(ChapterDraft)
class ChapterDraftAdmin(admin.ModelAdmin):
    list_display = ("chapter", "version", "author", "is_submitted", "updated_at")
    list_filter = ("is_submitted", "created_at", "chapter__project")
    search_fields = ("chapter__title", "chapter__project__title", "author__username", "content")
    list_select_related = ("chapter", "chapter__project", "author")
    date_hierarchy = "created_at"
    readonly_fields = ("version", "created_at", "updated_at")
    autocomplete_fields = ("chapter", "author")
    ordering = ("chapter", "-version")


@admin.register(ChapterReview)
class ChapterReviewAdmin(admin.ModelAdmin):
    list_display = ("chapter", "reviewer", "decision", "draft", "created_at")
    list_filter = ("decision", "created_at", "chapter__project")
    search_fields = (
        "chapter__title",
        "chapter__project__title",
        "reviewer__username",
        "feedback",
    )
    list_select_related = ("chapter", "chapter__project", "reviewer", "draft")
    date_hierarchy = "created_at"
    readonly_fields = ("created_at",)
    autocomplete_fields = ("chapter", "reviewer", "draft")

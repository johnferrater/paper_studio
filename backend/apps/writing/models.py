from django.conf import settings
from django.db import models
from django.db.models import Max


class ChapterDraft(models.Model):
    """A single saved version of a chapter's content.

    Every save appends a new row with an incremented ``version`` so the
    writing history is preserved instead of being overwritten.
    """

    chapter = models.ForeignKey(
        "research.Chapter", on_delete=models.CASCADE, related_name="drafts"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chapter_drafts",
    )
    content = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=1)
    is_submitted = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["chapter", "version"], name="unique_draft_version_per_chapter"
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1),
                name="draft_version_starts_at_one",
            ),
        ]
        indexes = [
            models.Index(fields=["chapter", "-version"], name="draft_chapter_version_idx"),
        ]

    def __str__(self):
        return f"{self.chapter} - v{self.version}"

    def save(self, *args, **kwargs):
        if self._state.adding:
            latest = (
                ChapterDraft.objects.filter(chapter=self.chapter)
                .aggregate(Max("version"))
                .get("version__max")
            )
            if latest is not None and self.version <= latest:
                self.version = latest + 1
        super().save(*args, **kwargs)


class ChapterReview(models.Model):
    class Decision(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        REVISION = "REVISION", "Revision requested"

    chapter = models.ForeignKey(
        "research.Chapter", on_delete=models.CASCADE, related_name="reviews"
    )
    draft = models.ForeignKey(
        ChapterDraft,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        help_text="The draft version that was reviewed.",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chapter_reviews",
    )
    decision = models.CharField(max_length=20, choices=Decision.choices)
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["chapter", "-created_at"], name="review_chapter_idx"),
            models.Index(fields=["reviewer"], name="review_reviewer_idx"),
        ]

    def __str__(self):
        return f"{self.chapter} - {self.get_decision_display()}"

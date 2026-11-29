from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from .documents import private_document_upload_path
from .storage import PrivateDocumentStorage

private_document_storage = PrivateDocumentStorage()


def validate_publication_year(value):
    """Publication years cannot be in the future."""
    if value > timezone.now().year:
        raise ValidationError(
            "Publication year cannot be later than %(year)s.",
            code="future_year",
            params={"year": timezone.now().year},
        )


class Source(models.Model):
    class SourceType(models.TextChoices):
        BOOK = "BOOK", "Book"
        JOURNAL = "JOURNAL", "Journal article"
        WEBSITE = "WEBSITE", "Website"
        REPORT = "REPORT", "Report"
        THESIS = "THESIS", "Thesis"

    project = models.ForeignKey(
        "research.Project", on_delete=models.CASCADE, related_name="sources"
    )
    title = models.CharField(max_length=255)
    authors = models.CharField(max_length=255, help_text="e.g. Dela Cruz, J.; Santos, M.")
    year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1500), validate_publication_year],
    )
    source_type = models.CharField(
        max_length=20, choices=SourceType.choices, default=SourceType.JOURNAL
    )
    publisher = models.CharField(max_length=255, blank=True)
    url = models.URLField(blank=True)
    # Nullable so a project can hold several sources without a DOI while a
    # repeated DOI inside one project is rejected by the database.
    doi = models.CharField(max_length=255, blank=True, null=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sources",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(year__isnull=True) | models.Q(year__gte=1500),
                name="source_year_within_range",
            ),
            models.UniqueConstraint(
                fields=["project", "doi"],
                name="unique_doi_per_project",
            ),
        ]
        indexes = [
            models.Index(
                fields=["project", "source_type"], name="source_project_type_idx"
            ),
            models.Index(fields=["year"], name="source_year_idx"),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # A blank DOI is stored as NULL so the unique index on (project, doi)
        # can hold several sources without a DOI.
        if not self.doi:
            self.doi = None
        super().save(*args, **kwargs)


class ResearchDocument(models.Model):
    project = models.ForeignKey(
        "research.Project", on_delete=models.CASCADE, related_name="documents"
    )
    source = models.ForeignKey(
        Source,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="research_documents",
    )
    title = models.CharField(max_length=255)
    original_filename = models.CharField(max_length=255)
    file = models.FileField(
        upload_to=private_document_upload_path,
        storage=private_document_storage,
        max_length=255,
    )
    extracted_text = models.TextField(blank=True)
    page_count = models.PositiveSmallIntegerField(default=0)
    is_text_truncated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["project", "-created_at"],
                name="document_project_created_idx",
            ),
        ]

    def __str__(self):
        return self.title


@receiver(post_delete, sender=ResearchDocument)
def delete_research_document_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)

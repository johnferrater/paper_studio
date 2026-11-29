from django.conf import settings
from django.db import models
from django.urls import reverse


class Project(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        FOR_REVIEW = "FOR_REVIEW", "For review"
        APPROVED = "APPROVED", "Approved"
        ARCHIVED = "ARCHIVED", "Archived"

    BADGE_CLASSES = {
        Status.DRAFT: "badge--gray",
        Status.IN_PROGRESS: "badge--blue",
        Status.FOR_REVIEW: "badge--amber",
        Status.APPROVED: "badge--green",
        Status.ARCHIVED: "badge--gray",
    }

    title = models.CharField(max_length=255)
    abstract = models.TextField(blank=True)
    research_field = models.CharField(max_length=120, blank=True)
    objectives = models.TextField(blank=True)
    research_questions = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_projects",
    )
    adviser = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="advised_projects",
        limit_choices_to={"role": "TEACHER"},
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    deadline = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["status"], name="project_status_idx"),
            models.Index(fields=["deadline"], name="project_deadline_idx"),
            models.Index(fields=["owner", "-updated_at"], name="project_owner_idx"),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("research:project_detail", args=[self.pk])

    @property
    def badge_class(self):
        return self.BADGE_CLASSES.get(self.status, "badge--gray")

    @property
    def team_size(self):
        """Number of people on the project team.

        The owner is stored as a LEADERSHIP membership, so the membership
        count is the team size. Projects created before memberships existed
        fall back to the owner alone.
        """
        return self.memberships.count() or 1


class Chapter(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        FOR_REVIEW = "FOR_REVIEW", "For review"
        APPROVED = "APPROVED", "Approved"
        REVISION = "REVISION", "Revision required"

    BADGE_CLASSES = {
        Status.DRAFT: "badge--gray",
        Status.FOR_REVIEW: "badge--amber",
        Status.APPROVED: "badge--green",
        Status.REVISION: "badge--red",
    }

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="chapters"
    )
    number = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "number"], name="unique_chapter_number_per_project"
            ),
            models.CheckConstraint(
                condition=models.Q(number__gte=1),
                name="chapter_number_starts_at_one",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "status"], name="chapter_project_status_idx"),
            models.Index(fields=["status"], name="chapter_status_idx"),
        ]

    def __str__(self):
        return f"Chapter {self.number}: {self.title}"

    @property
    def badge_class(self):
        return self.BADGE_CLASSES.get(self.status, "badge--gray")

    @property
    def current_draft(self):
        """The most recent draft version of this chapter."""
        return self.drafts.first()

    @property
    def submitted_draft(self):
        """The most recent draft version that was submitted for review."""
        return self.drafts.filter(is_submitted=True).first()


class ResearchTask(models.Model):
    class Status(models.TextChoices):
        TODO = "TODO", "To do"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        DONE = "DONE", "Completed"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        NORMAL = "NORMAL", "Normal"
        HIGH = "HIGH", "High"

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="tasks"
    )
    chapter = models.ForeignKey(
        Chapter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.NORMAL,
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.TODO,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="research_tasks_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "-priority", "created_at"]
        indexes = [
            models.Index(
                fields=["project", "status", "due_date"],
                name="task_project_status_due_idx",
            ),
        ]

    def __str__(self):
        return self.title

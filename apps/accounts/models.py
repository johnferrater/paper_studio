from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        TEACHER = "TEACHER", "Teacher"
        ADMIN = "ADMIN", "Administrator"

    # Nullable so several accounts may exist without an email address while
    # every account that has one keeps a unique address (MySQL and SQLite both
    # allow repeated NULL values inside a unique index).
    email = models.EmailField("email address", blank=True, null=True, unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)

    class Meta(AbstractUser.Meta):
        verbose_name = "user"
        verbose_name_plural = "users"

    def save(self, *args, **kwargs):
        # Blank form input is stored as NULL so the unique index is not
        # violated by accounts without an email address.
        if not self.email:
            self.email = None
        super().save(*args, **kwargs)

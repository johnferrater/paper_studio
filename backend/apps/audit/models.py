"""Audit log model.

Records who performed an action, what happened, when, which record was
affected, old and new values, success or failure, and IP address.
Sensitive values such as passwords and tokens are never stored.
"""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


# Keys that must never be stored in the audit log.
SENSITIVE_KEYS = {
    "password",
    "password1",
    "password2",
    "token",
    "api_token",
    "access_token",
    "refresh_token",
    "secret",
    "api_key",
    "openai_api_key",
    "email",
}


def sanitize_values(data):
    """Return a copy of data with sensitive keys removed or redacted.

    Only top-level keys are checked. Nested dicts are passed through
    unchanged because they are not used for form data in this project.
    """
    if not isinstance(data, dict):
        return data
    clean = {}
    for key, value in data.items():
        if key.lower() in SENSITIVE_KEYS:
            clean[key] = "[REDACTED]"
        else:
            clean[key] = value
    return clean


class AuditLog(models.Model):
    """One row per audited action."""

    class Action(models.TextChoices):
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"
        LOGIN_FAILED = "LOGIN_FAILED", "Login failed"
        REGISTER = "REGISTER", "Register"
        PASSWORD_RESET_REQUESTED = "PASSWORD_RESET_REQUESTED", "Password reset requested"
        PROJECT_CREATE = "PROJECT_CREATE", "Project create"
        PROJECT_JOIN = "PROJECT_JOIN", "Project join"
        PROJECT_LEAVE = "PROJECT_LEAVE", "Project leave"
        CHAPTER_CREATE = "CHAPTER_CREATE", "Chapter create"
        CHAPTER_SAVE = "CHAPTER_SAVE", "Chapter save"
        CHAPTER_SUBMIT = "CHAPTER_SUBMIT", "Chapter submit"
        CHAPTER_REVIEW = "CHAPTER_REVIEW", "Chapter review"
        SOURCE_CREATE = "SOURCE_CREATE", "Source create"
        CITATION_CREATE = "CITATION_CREATE", "Citation create"
        AI_ASSISTANT_USE = "AI_ASSISTANT_USE", "AI assistant use"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor_role = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=30, choices=Action.choices)
    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, null=True, blank=True
    )
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")
    object_repr = models.CharField(max_length=255, blank=True)
    previous_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    success = models.BooleanField(default=True)
    error_message = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["actor", "-timestamp"]),
            models.Index(fields=["action", "-timestamp"]),
        ]

    def __str__(self):
        return f"{self.timestamp} {self.actor} {self.action}"


def get_client_ip(request):
    """Return the client IP address from the request.

    Uses REMOTE_ADDR. Trusts X-Forwarded-For only when the
    TRUSTED_PROXY setting is True.
    """
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for and getattr(settings, "TRUSTED_PROXY", False):
        # Take the first IP (closest to the client).
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_action(
    request,
    action,
    obj=None,
    previous_values=None,
    new_values=None,
    success=True,
    error_message="",
):
    """Create an AuditLog entry for an action performed in a view.

    Args:
        request: The current HttpRequest (to get user, IP, user agent).
        action: One of the Action choices.
        obj: The affected model instance (optional).
        previous_values: Dict of field values before the change (optional).
        new_values: Dict of field values after the change (optional).
        success: Whether the action succeeded (default True).
        error_message: Reason for failure, if any (optional).
    """
    user = request.user if request.user.is_authenticated else None
    content_type = None
    object_id = None
    object_repr = ""

    if obj is not None:
        content_type = ContentType.objects.get_for_model(obj)
        object_id = obj.pk
        object_repr = str(obj)[:255]

    # Sanitize sensitive values before storing.
    previous_values = sanitize_values(previous_values) if previous_values else None
    new_values = sanitize_values(new_values) if new_values else None

    AuditLog.objects.create(
        actor=user,
        actor_role=user.role if user else "",
        action=action,
        content_type=content_type,
        object_id=object_id,
        object_repr=object_repr,
        previous_values=previous_values,
        new_values=new_values,
        ip_address=get_client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
        success=success,
        error_message=error_message,
    )
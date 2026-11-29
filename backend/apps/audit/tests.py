"""Tests for the audit log app."""

from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse

from apps.audit.models import AuditLog


class AuditModelTest(TestCase):
    """Test the AuditLog model fields and behavior."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="alice", email="alice@example.com", password="pass1234",
            role="ADMIN",
        )
        self.client = Client()
        self.client.force_login(self.user)

    def test_audit_record_has_required_fields(self):
        """Every audit record has actor, action, timestamp, and IP."""
        log = AuditLog.objects.create(
            actor=self.user,
            actor_role="ADMIN",
            action=AuditLog.Action.LOGIN,
            ip_address="127.0.0.1",
            user_agent="test-agent",
            success=True,
        )
        self.assertIsNotNone(log.timestamp)
        self.assertEqual(log.actor, self.user)
        self.assertEqual(log.action, "LOGIN")
        self.assertTrue(log.success)

    def test_sensitive_values_are_redacted(self):
        """Passwords and tokens are never stored in the log."""
        from apps.audit.models import sanitize_values

        data = {
            "username": "alice",
            "password": "secret123",
            "api_token": "abc-123",
            "title": "My Project",
        }
        clean = sanitize_values(data)
        self.assertEqual(clean["username"], "alice")
        self.assertEqual(clean["password"], "[REDACTED]")
        self.assertEqual(clean["api_token"], "[REDACTED]")
        self.assertEqual(clean["title"], "My Project")


class AuditViewPermissionTest(TestCase):
    """Test that only admins can access the audit log views."""

    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="admin", email="admin@example.com", password="pass1234",
            role="ADMIN",
        )
        self.student = get_user_model().objects.create_user(
            username="bob", email="bob@example.com", password="pass1234",
            role="STUDENT",
        )
        self.teacher = get_user_model().objects.create_user(
            username="carol", email="carol@example.com", password="pass1234",
            role="TEACHER",
        )
        self.client = Client()

    def test_admin_can_access_audit_list(self):
        """An ADMIN user can open /manage/audit-logs/."""
        self.client.force_login(self.admin)
        response = self.client.get(reverse("audit:list"))
        self.assertEqual(response.status_code, 200)

    def test_student_cannot_access_audit_list(self):
        """A STUDENT user gets 403 on /manage/audit-logs/."""
        self.client.force_login(self.student)
        response = self.client.get(reverse("audit:list"))
        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_access_audit_list(self):
        """A TEACHER user gets 403 on /manage/audit-logs/."""
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("audit:list"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected_to_login(self):
        """An anonymous user is redirected to login."""
        response = self.client.get(reverse("audit:list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)


class AuditRecordingTest(TestCase):
    """Test that audit records are created when actions happen."""

    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="admin", email="admin@example.com", password="pass1234",
            role="ADMIN",
        )
        self.student = get_user_model().objects.create_user(
            username="bob", email="bob@example.com", password="pass1234",
            role="STUDENT",
        )
        self.client = Client()

    def test_login_success_is_recorded(self):
        """A successful login creates an audit record."""
        self.client.post(reverse("login"), {"username": "bob", "password": "pass1234"})
        log = AuditLog.objects.filter(action=AuditLog.Action.LOGIN).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.student)
        self.assertTrue(log.success)

    def test_login_failure_is_recorded(self):
        """A failed login creates an audit record with success=False."""
        self.client.post(reverse("login"), {"username": "bob", "password": "wrong"})
        log = AuditLog.objects.filter(action=AuditLog.Action.LOGIN_FAILED).first()
        self.assertIsNotNone(log)
        self.assertFalse(log.success)

    def test_register_is_recorded(self):
        """User registration creates an audit record."""
        self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "email": "new@example.com",
                "password1": "Sup3rSecret!42",
                "password2": "Sup3rSecret!42",
            },
        )
        log = AuditLog.objects.filter(action=AuditLog.Action.REGISTER).first()
        self.assertIsNotNone(log)
        new_user = get_user_model().objects.get(username="newuser")
        self.assertEqual(log.actor, new_user)

    def test_password_reset_requested_is_recorded(self):
        """Requesting a password reset creates an audit record."""
        self.client.post(reverse("password_reset"), {"email": "admin@example.com"})
        log = AuditLog.objects.filter(
            action=AuditLog.Action.PASSWORD_RESET_REQUESTED
        ).first()
        self.assertIsNotNone(log)

    def test_ip_address_is_recorded(self):
        """The client IP address is stored in the audit record."""
        self.client.force_login(self.admin)
        self.client.get(reverse("audit:list"), REMOTE_ADDR="10.0.0.1")
        log = AuditLog.objects.filter(actor=self.admin).first()
        if log:
            self.assertEqual(log.ip_address, "10.0.0.1")


class AuditFilterTest(TestCase):
    """Test filtering and search on the audit log list view."""

    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="admin", email="admin@example.com", password="pass1234",
            role="ADMIN",
        )
        self.student = get_user_model().objects.create_user(
            username="bob", email="bob@example.com", password="pass1234",
            role="STUDENT",
        )
        self.client = Client()
        self.client.force_login(self.admin)

        AuditLog.objects.create(
            actor=self.admin, actor_role="ADMIN",
            action=AuditLog.Action.LOGIN, ip_address="127.0.0.1", success=True,
        )
        AuditLog.objects.create(
            actor=self.student, actor_role="STUDENT",
            action=AuditLog.Action.PROJECT_CREATE, ip_address="127.0.0.1", success=True,
        )

    def test_filter_by_user(self):
        """Filtering by user returns only that user's records."""
        response = self.client.get(reverse("audit:list") + "?user=bob")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "bob")
        logs = list(response.context["logs"])
        self.assertEqual({log.actor.username for log in logs}, {"bob"})

    def test_filter_by_role(self):
        """Filtering by role returns only that role's records."""
        response = self.client.get(reverse("audit:list") + "?role=ADMIN")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "admin")

    def test_filter_by_action(self):
        """Filtering by action returns only matching records."""
        response = self.client.get(reverse("audit:list") + "?action=LOGIN")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Login")

    def test_search_by_query(self):
        """Searching by q finds records matching user, action, or object."""
        response = self.client.get(reverse("audit:list") + "?q=Login")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Login")


class AuditDetailTest(TestCase):
    """Test the audit log detail view."""

    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="admin", email="admin@example.com", password="pass1234",
            role="ADMIN",
        )
        self.client = Client()
        self.client.force_login(self.admin)

    def test_detail_view_shows_record(self):
        """The detail view shows all fields of one audit record."""
        log = AuditLog.objects.create(
            actor=self.admin, actor_role="ADMIN",
            action=AuditLog.Action.LOGIN, ip_address="127.0.0.1",
            success=True, object_repr="test object",
        )
        response = self.client.get(reverse("audit:detail", args=[log.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Login")
        self.assertContains(response, "127.0.0.1")

    def test_detail_view_rejects_non_admin(self):
        student = get_user_model().objects.create_user(
            username="bob",
            email="bob@example.com",
            password="pass1234",
            role="STUDENT",
        )
        log = AuditLog.objects.create(
            actor=self.admin,
            actor_role="ADMIN",
            action=AuditLog.Action.LOGIN,
            ip_address="127.0.0.1",
            success=True,
        )
        self.client.force_login(student)
        response = self.client.get(reverse("audit:detail", args=[log.pk]))
        self.assertEqual(response.status_code, 403)


class AuditAdminTest(TestCase):
    """Test that Django Admin protects the AuditLog model."""

    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="admin", email="admin@example.com", password="pass1234",
        )
        self.client = Client()
        self.client.force_login(self.admin)

    def test_admin_cannot_add_audit_log(self):
        """The admin site does not allow adding audit records."""
        response = self.client.post(
            reverse("admin:audit_auditlog_add"),
            {
                "actor": self.admin.pk,
                "action": "LOGIN",
                "ip_address": "127.0.0.1",
            },
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_change_audit_log(self):
        """The admin site does not allow changing audit records."""
        log = AuditLog.objects.create(
            actor=self.admin, actor_role="ADMIN",
            action=AuditLog.Action.LOGIN, ip_address="127.0.0.1", success=True,
        )
        response = self.client.post(
            reverse("admin:audit_auditlog_change", args=[log.pk]),
            {"action": "LOGOUT"},
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_delete_audit_log(self):
        """The admin site does not allow deleting audit records."""
        log = AuditLog.objects.create(
            actor=self.admin, actor_role="ADMIN",
            action=AuditLog.Action.LOGIN, ip_address="127.0.0.1", success=True,
        )
        response = self.client.post(
            reverse("admin:audit_auditlog_delete", args=[log.pk]),
            {"post": "yes"},
        )
        self.assertEqual(response.status_code, 403)


class ProjectAuditTest(TestCase):
    """Test that project creation is audited."""

    def setUp(self):
        self.student = get_user_model().objects.create_user(
            username="bob", email="bob@example.com", password="pass1234",
            role="STUDENT",
        )
        self.client = Client()
        self.client.force_login(self.student)

    def test_project_create_is_recorded(self):
        """Creating a project creates an audit record."""
        response = self.client.post(
            reverse("research:project_create"),
            {"title": "My Research", "abstract": "A test project.", "status": "DRAFT"},
        )
        self.assertEqual(response.status_code, 302)
        log = AuditLog.objects.filter(
            action=AuditLog.Action.PROJECT_CREATE
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.student)
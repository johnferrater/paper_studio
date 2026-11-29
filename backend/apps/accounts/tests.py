from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.tokens import (
    PasswordResetTokenGenerator,
    default_token_generator,
)
from django.core import mail
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.notifications.models import Notification
from apps.research.models import Chapter, Project
from apps.writing.models import ChapterReview

from . import services
from .models import User
from .views import home, home_for

OLD_PASSWORD = "OldPassw0rd!"
NEW_PASSWORD = "N3wS3cret!Passw0rd"


class FakeUser:
    def __init__(self, role, authenticated=True):
        self.role = role
        self.is_authenticated = authenticated


class HomeForTests(SimpleTestCase):
    def test_maps_each_role_to_its_dashboard(self):
        self.assertEqual(home_for(FakeUser("STUDENT")), "student_dashboard")
        self.assertEqual(home_for(FakeUser("TEACHER")), "teacher_dashboard")
        self.assertEqual(home_for(FakeUser("ADMIN")), "admin_dashboard")

    def test_unknown_role_falls_back_to_login(self):
        self.assertEqual(home_for(FakeUser("UNKNOWN")), "login")


class HomeViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_anonymous_user_is_redirected_to_login(self):
        request = self.factory.get("/")
        request.user = AnonymousUser()
        response = home(request)
        self.assertRedirects(
            response, reverse("login"), fetch_redirect_response=False
        )

    def test_authenticated_user_is_redirected_to_role_dashboard(self):
        request = self.factory.get("/")
        request.user = FakeUser("TEACHER")
        response = home(request)
        self.assertRedirects(
            response, reverse("teacher_dashboard"), fetch_redirect_response=False
        )


class RegistrationTests(TestCase):
    def test_self_registration_creates_a_student_and_logs_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newbie",
                "first_name": "New",
                "last_name": "Bee",
                "email": "new@example.com",
                "password1": "Sup3rSecret!42",
                "password2": "Sup3rSecret!42",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="newbie")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertIn("_auth_user_id", self.client.session)


class DashboardRenderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            "stud", password="pass12345", role="STUDENT"
        )
        cls.teacher = User.objects.create_user(
            "teach", password="pass12345", role="TEACHER"
        )
        cls.admin = User.objects.create_user(
            "admin", password="pass12345", role="ADMIN"
        )
        cls.project = Project.objects.create(
            title="Live project", owner=cls.student, adviser=cls.teacher
        )
        cls.chapter = Chapter.objects.create(
            project=cls.project,
            number=1,
            title="Introduction",
            status=Chapter.Status.FOR_REVIEW,
        )
        Notification.objects.create(recipient=cls.student, message="Welcome")

    def test_student_dashboard_renders(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("student_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your AI research assistant")

    def test_student_dashboard_shows_chapter_progress_and_next_step(self):
        Chapter.objects.create(
            project=self.project,
            number=2,
            title="Literature review",
            status=Chapter.Status.APPROVED,
        )
        Chapter.objects.create(
            project=self.project,
            number=3,
            title="Methodology",
            status=Chapter.Status.DRAFT,
        )
        self.client.force_login(self.student)

        response = self.client.get(reverse("student_dashboard"))

        project = response.context["projects"][0]
        self.assertEqual(project.progress_percent, 33)
        self.assertEqual(project.next_step, "Continue drafting a chapter")
        self.assertContains(response, "Continue writing")

    def test_student_dashboard_shows_upcoming_deadlines_and_teacher_feedback(self):
        self.project.deadline = timezone.localdate() + timedelta(days=5)
        self.project.save(update_fields=["deadline"])
        review = ChapterReview.objects.create(
            chapter=self.chapter,
            reviewer=self.teacher,
            decision=ChapterReview.Decision.REVISION,
            feedback="Please clarify the study scope.",
        )
        self.client.force_login(self.student)

        response = self.client.get(reverse("student_dashboard"))

        self.assertEqual(response.context["upcoming_deadlines"][0], self.project)
        self.assertEqual(response.context["teacher_feedback"][0], review)
        self.assertContains(response, "Please clarify the study scope.")

    def test_teacher_dashboard_renders(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("teacher_dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_admin_dashboard_renders(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(response.status_code, 200)


class PasswordResetRequestTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_registered_email_generates_and_sends_email(self):
        user = User.objects.create_user(
            username="resetme",
            email="resetme@example.com",
            password=OLD_PASSWORD,
        )
        response = self.client.post(
            reverse("password_reset"), {"email": user.email}
        )
        self.assertRedirects(
            response, reverse("password_reset_done"), fetch_redirect_response=False
        )
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [user.email])
        self.assertIn("Paper Studio", message.subject)
        self.assertIn("Paper Studio", message.body)

    def test_unregistered_email_returns_generic_success(self):
        response = self.client.post(
            reverse("password_reset"), {"email": "ghost@example.com"}
        )
        self.assertRedirects(
            response, reverse("password_reset_done"), fetch_redirect_response=False
        )
        self.assertEqual(len(mail.outbox), 0)


class PasswordResetEmailTests(TestCase):
    def test_email_generation_builds_link_with_uid_and_token(self):
        user = User.objects.create_user(
            username="gen",
            email="gen@example.com",
            password=OLD_PASSWORD,
        )
        form = PasswordResetForm(data={"email": user.email})
        self.assertTrue(form.is_valid())
        form.save(
            subject_template_name="accounts/password_reset_subject.txt",
            email_template_name="accounts/password_reset_email.html",
            use_https=True,
            domain_override="example.com",
        )
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        links = [
            line.strip()
            for line in message.body.splitlines()
            if line.strip().startswith("https://")
        ]
        self.assertEqual(len(links), 1)
        parsed = urlsplit(links[0])
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.netloc, "example.com")
        parts = parsed.path.strip("/").split("/")
        self.assertEqual(parts[0], "reset")
        self.assertEqual(urlsafe_base64_decode(parts[1]).decode(), str(user.pk))
        self.assertTrue(default_token_generator.check_token(user, parts[2]))


class PasswordResetTokenTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="tok",
            email="tok@example.com",
            password=OLD_PASSWORD,
        )
        self.uid = urlsafe_base64_encode(force_bytes(self.user.pk))

    def _confirm_url(self, token):
        return reverse(
            "password_reset_confirm", kwargs={"uidb64": self.uid, "token": token}
        )

    def test_invalid_token_is_rejected(self):
        response = self.client.get(self._confirm_url("invalid-token"))
        self.assertContains(response, "Link expired")

    def test_expired_token_is_rejected(self):
        with mock.patch.object(
            PasswordResetTokenGenerator,
            "_now",
            return_value=datetime.now() - timedelta(days=4),
        ):
            token = default_token_generator.make_token(self.user)
        response = self.client.get(self._confirm_url(token))
        self.assertContains(response, "Link expired")


class PasswordResetSuccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="victim",
            email="victim@example.com",
            password=OLD_PASSWORD,
        )
        self.uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        self.token = default_token_generator.make_token(self.user)

    def _confirm_url(self, token):
        return reverse(
            "password_reset_confirm", kwargs={"uidb64": self.uid, "token": token}
        )

    def test_successful_reset_and_login_with_new_password(self):
        response = self.client.get(self._confirm_url(self.token))
        self.assertRedirects(
            response,
            self._confirm_url("set-password"),
            fetch_redirect_response=False,
        )
        response = self.client.get(self._confirm_url("set-password"))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            self._confirm_url("set-password"),
            {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
        )
        self.assertRedirects(
            response,
            reverse("password_reset_complete"),
            fetch_redirect_response=False,
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertFalse(self.user.check_password(OLD_PASSWORD))
        self.assertIsNotNone(
            authenticate(username="victim", password=NEW_PASSWORD)
        )
        self.assertIsNone(authenticate(username="victim", password=OLD_PASSWORD))

    def test_reset_token_is_single_use(self):
        response = self.client.get(self._confirm_url(self.token))
        self.assertEqual(response.status_code, 302)
        response = self.client.post(
            self._confirm_url("set-password"),
            {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertFalse(default_token_generator.check_token(self.user, self.token))
        response = self.client.get(self._confirm_url(self.token))
        self.assertContains(response, "Link expired")


class PasswordResetRepeatTests(TestCase):
    def test_repeated_reset_requests_send_multiple_emails(self):
        user = User.objects.create_user(
            username="repeat",
            email="repeat@example.com",
            password=OLD_PASSWORD,
        )
        for _ in range(2):
            response = self.client.post(
                reverse("password_reset"), {"email": user.email}
            )
            self.assertRedirects(
                response,
                reverse("password_reset_done"),
                fetch_redirect_response=False,
            )
        self.assertEqual(len(mail.outbox), 2)


class PasswordResetRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_rate_limit_blocks_repeated_requests_for_an_email(self):
        User.objects.create_user(
            username="limited",
            email="limited@example.com",
            password=OLD_PASSWORD,
        )
        limit = settings.PASSWORD_RESET_RATE_LIMIT
        for _ in range(limit):
            response = self.client.post(
                reverse("password_reset"), {"email": "limited@example.com"}
            )
            self.assertRedirects(
                response,
                reverse("password_reset_done"),
                fetch_redirect_response=False,
            )
        response = self.client.post(
            reverse("password_reset"), {"email": "limited@example.com"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Too many password reset requests")
        self.assertEqual(len(mail.outbox), limit)

    def test_rate_limit_blocks_requests_for_unknown_emails(self):
        limit = settings.PASSWORD_RESET_RATE_LIMIT
        for _ in range(limit):
            response = self.client.post(
                reverse("password_reset"), {"email": "ghost@example.com"}
            )
            self.assertRedirects(
                response,
                reverse("password_reset_done"),
                fetch_redirect_response=False,
            )
        response = self.client.post(
            reverse("password_reset"), {"email": "ghost@example.com"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Too many password reset requests")
        self.assertEqual(len(mail.outbox), 0)

    def test_rate_limit_expires_after_the_period(self):
        User.objects.create_user(
            username="expired",
            email="expired@example.com",
            password=OLD_PASSWORD,
        )
        email = "expired@example.com"
        for _ in range(settings.PASSWORD_RESET_RATE_LIMIT):
            self.client.post(reverse("password_reset"), {"email": email})
        self.assertEqual(
            self.client.post(
                reverse("password_reset"), {"email": email}
            ).status_code,
            200,
        )
        future = timezone.now() + timedelta(
            seconds=settings.PASSWORD_RESET_RATE_LIMIT_PERIOD + 1
        )
        with mock.patch.object(services.timezone, "now", return_value=future):
            response = self.client.post(
                reverse("password_reset"), {"email": email}
            )
        self.assertRedirects(
            response,
            reverse("password_reset_done"),
            fetch_redirect_response=False,
        )

"""Database layer tests: relationships, constraints, signals and cascades."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.forms import StudentSignUpForm
from apps.accounts.models import User
from apps.assistant.models import AssistantMessage
from apps.citations.models import Citation
from apps.collaboration.models import ProjectMembership
from apps.notifications.models import Notification
from apps.research.models import Chapter, Project
from apps.sources.forms import SourceForm
from apps.sources.models import Source
from apps.supervision.models import Supervision
from apps.writing.models import ChapterDraft, ChapterReview


class DatabaseTestMixin:
    def make_users(self):
        self.student = User.objects.create_user(
            "dbstudent", password="pass12345", role=User.Role.STUDENT
        )
        self.other_student = User.objects.create_user(
            "dbother", password="pass12345", role=User.Role.STUDENT
        )
        self.teacher = User.objects.create_user(
            "dbteacher", password="pass12345", role=User.Role.TEACHER
        )

    def make_project(self, **kwargs):
        defaults = {
            "title": "Database project",
            "owner": self.student,
            "adviser": self.teacher,
        }
        defaults.update(kwargs)
        return Project.objects.create(**defaults)


class ConstraintTests(DatabaseTestMixin, TestCase):
    def setUp(self):
        self.make_users()
        self.project = self.make_project()

    def test_duplicate_chapter_number_is_rejected(self):
        Chapter.objects.create(project=self.project, number=1, title="One")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Chapter.objects.create(project=self.project, number=1, title="Two")

    def test_chapter_number_must_start_at_one(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Chapter.objects.create(project=self.project, number=0, title="Zero")

    def test_duplicate_citation_per_source_and_style_is_rejected(self):
        source = Source.objects.create(
            project=self.project, title="Source", authors="Author"
        )
        Citation.objects.create(
            project=self.project, source=source, style=Citation.Style.APA
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Citation.objects.create(
                    project=self.project, source=source, style=Citation.Style.APA
                )

    def test_same_source_can_be_cited_in_two_styles(self):
        source = Source.objects.create(
            project=self.project, title="Source", authors="Author"
        )
        Citation.objects.create(
            project=self.project, source=source, style=Citation.Style.APA
        )
        Citation.objects.create(
            project=self.project, source=source, style=Citation.Style.MLA
        )
        self.assertEqual(source.citations.count(), 2)

    def test_duplicate_doi_per_project_is_rejected(self):
        Source.objects.create(
            project=self.project, title="A", authors="Author", doi="10.1000/abc"
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Source.objects.create(
                    project=self.project,
                    title="B",
                    authors="Author",
                    doi="10.1000/abc",
                )

    def test_blank_doi_is_allowed_more_than_once(self):
        Source.objects.create(
            project=self.project, title="A", authors="Author", doi=""
        )
        Source.objects.create(
            project=self.project, title="B", authors="Author", doi=""
        )
        self.assertEqual(self.project.sources.count(), 2)

    def test_source_year_below_1500_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Source.objects.create(
                    project=self.project, title="Old", authors="Author", year=1200
                )

    def test_source_form_rejects_future_year(self):
        form = SourceForm(
            {
                "title": "Future",
                "authors": "Author",
                "year": 3000,
                "source_type": Source.SourceType.JOURNAL,
                "publisher": "",
                "url": "",
                "doi": "",
                "notes": "",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("year", form.errors)

    def test_duplicate_membership_is_rejected(self):
        ProjectMembership.objects.create(project=self.project, user=self.other_student)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProjectMembership.objects.create(
                    project=self.project, user=self.other_student
                )

    def test_duplicate_draft_version_is_rejected(self):
        chapter = Chapter.objects.create(
            project=self.project, number=1, title="Introduction"
        )
        ChapterDraft.objects.create(chapter=chapter, author=self.student, content="v1")
        duplicate = ChapterDraft.objects.create(
            chapter=chapter, author=self.student, content="v2"
        )
        # The database rejects two rows with the same version for a chapter.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ChapterDraft.objects.filter(pk=duplicate.pk).update(version=1)

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user(
            "dbmail", password="pass12345", role=User.Role.STUDENT, email="dup@uni.edu"
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    "dbmail2",
                    password="pass12345",
                    role=User.Role.STUDENT,
                    email="dup@uni.edu",
                )

    def test_several_accounts_may_have_no_email(self):
        first = User.objects.create_user(
            "noemail1", password="pass12345", role=User.Role.STUDENT, email=""
        )
        second = User.objects.create_user(
            "noemail2", password="pass12345", role=User.Role.STUDENT, email=""
        )
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNone(first.email)
        self.assertIsNone(second.email)

    def test_signup_form_rejects_duplicate_email(self):
        User.objects.create_user(
            "dbmail3", password="pass12345", role=User.Role.STUDENT, email="taken@uni.edu"
        )
        form = StudentSignUpForm(
            {
                "username": "newmail",
                "first_name": "New",
                "last_name": "Mail",
                "email": "taken@uni.edu",
                "password1": "Sup3rSecret!42",
                "password2": "Sup3rSecret!42",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)


class RelationshipTests(DatabaseTestMixin, TestCase):
    def setUp(self):
        self.make_users()
        self.author = User.objects.create_user(
            "dbauthor", password="pass12345", role=User.Role.STUDENT
        )
        self.project = self.make_project()
        self.chapter = Chapter.objects.create(
            project=self.project, number=1, title="Introduction"
        )
        self.source = Source.objects.create(
            project=self.project, title="Source", authors="Author"
        )
        self.citation = Citation.objects.create(
            project=self.project, source=self.source, style=Citation.Style.APA
        )
        self.draft = ChapterDraft.objects.create(
            chapter=self.chapter, author=self.author, content="Draft"
        )
        self.review = ChapterReview.objects.create(
            chapter=self.chapter,
            draft=self.draft,
            reviewer=self.teacher,
            decision=ChapterReview.Decision.APPROVED,
        )
        self.message = AssistantMessage.objects.create(
            project=self.project,
            user=self.author,
            role=AssistantMessage.Role.USER,
            content="Hello",
        )
        self.notification = Notification.objects.create(
            recipient=self.author, message="Ping"
        )

    def test_deleting_project_cascades_to_related_rows(self):
        supervisions = Supervision.objects.filter(project=self.project).count()
        self.project.delete()
        self.assertEqual(Chapter.objects.count(), 0)
        self.assertEqual(Source.objects.count(), 0)
        self.assertEqual(Citation.objects.count(), 0)
        self.assertEqual(ProjectMembership.objects.count(), 0)
        self.assertEqual(ChapterDraft.objects.count(), 0)
        self.assertEqual(ChapterReview.objects.count(), 0)
        self.assertEqual(AssistantMessage.objects.count(), 0)
        # Supervision pairings are kept as history but lose the project link.
        self.assertEqual(Supervision.objects.count(), supervisions)
        self.assertFalse(
            Supervision.objects.filter(project__isnull=False).exists()
        )

    def test_deleting_user_keeps_writing_records(self):
        self.author.delete()
        self.draft.refresh_from_db()
        self.message.refresh_from_db()
        self.assertIsNone(self.draft.author)
        self.assertIsNone(self.message.user)
        self.assertEqual(self.draft.content, "Draft")
        self.assertEqual(self.message.content, "Hello")

    def test_deleting_the_reviewer_keeps_the_review(self):
        self.teacher.delete()
        self.review.refresh_from_db()
        self.assertIsNone(self.review.reviewer)
        self.assertEqual(self.review.decision, ChapterReview.Decision.APPROVED)
        self.assertEqual(self.review.feedback, "")

    def test_deleting_user_removes_their_notifications(self):
        self.author.delete()
        self.assertEqual(Notification.objects.count(), 0)

    def test_deleting_the_project_owner_removes_the_project(self):
        # The owner relationship is a hard link: a project cannot outlive it.
        self.project.owner.delete()
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
        self.assertEqual(Chapter.objects.count(), 0)

    def test_review_can_point_at_the_reviewed_version(self):
        self.assertEqual(self.review.draft_id, self.draft.pk)
        self.assertEqual(self.draft.reviews.count(), 1)

    def test_project_team_size_counts_memberships(self):
        self.assertEqual(self.project.team_size, 1)
        ProjectMembership.objects.create(project=self.project, user=self.other_student)
        self.assertEqual(self.project.team_size, 2)


class SignalTests(DatabaseTestMixin, TestCase):
    def setUp(self):
        self.make_users()

    def test_new_project_gets_a_leader_membership(self):
        project = self.make_project()
        membership = ProjectMembership.objects.get(project=project)
        self.assertEqual(membership.user_id, self.student.pk)
        self.assertEqual(membership.role, ProjectMembership.Role.LEADER)

    def test_new_project_with_adviser_creates_supervision(self):
        project = self.make_project()
        supervision = Supervision.objects.get(project=project)
        self.assertEqual(supervision.teacher_id, self.teacher.pk)
        self.assertEqual(supervision.student_id, self.student.pk)
        self.assertEqual(supervision.status, Supervision.Status.ACTIVE)

    def test_project_without_adviser_has_no_supervision(self):
        project = self.make_project(adviser=None)
        self.assertEqual(Supervision.objects.filter(project=project).count(), 0)

    def test_changing_the_adviser_syncs_supervision(self):
        project = self.make_project()
        new_teacher = User.objects.create_user(
            "dbteacher2", password="pass12345", role=User.Role.TEACHER
        )
        project.adviser = new_teacher
        project.save()
        old = Supervision.objects.get(
            project=project, teacher=self.teacher, student=self.student
        )
        self.assertEqual(old.status, Supervision.Status.COMPLETED)
        fresh = Supervision.objects.get(project=project, teacher=new_teacher)
        self.assertEqual(fresh.status, Supervision.Status.ACTIVE)

    def test_clearing_the_adviser_completes_supervision(self):
        project = self.make_project()
        project.adviser = None
        project.save()
        supervision = Supervision.objects.get(project=project)
        self.assertEqual(supervision.status, Supervision.Status.COMPLETED)

    def test_member_joining_creates_supervision(self):
        project = self.make_project()
        ProjectMembership.objects.create(project=project, user=self.other_student)
        supervision = Supervision.objects.get(
            project=project, student=self.other_student
        )
        self.assertEqual(supervision.status, Supervision.Status.ACTIVE)

    def test_member_leaving_completes_supervision(self):
        project = self.make_project()
        membership = ProjectMembership.objects.create(
            project=project, user=self.other_student
        )
        membership.delete()
        supervision = Supervision.objects.get(
            project=project, student=self.other_student
        )
        self.assertEqual(supervision.status, Supervision.Status.COMPLETED)

    def test_editing_a_source_refreshes_its_citations(self):
        project = self.make_project()
        source = Source.objects.create(
            project=project, title="Original title", authors="Author", year=2024
        )
        citation = Citation.objects.create(
            project=project, source=source, style=Citation.Style.APA
        )
        original = citation.formatted_text
        source.title = "Corrected title"
        source.save()
        citation.refresh_from_db()
        self.assertNotEqual(citation.formatted_text, original)
        self.assertIn("Corrected title", citation.formatted_text)


class DraftVersioningTests(DatabaseTestMixin, TestCase):
    def setUp(self):
        self.make_users()
        self.project = self.make_project()
        self.chapter = Chapter.objects.create(
            project=self.project, number=1, title="Introduction"
        )

    def test_versions_increment_automatically(self):
        first = ChapterDraft.objects.create(
            chapter=self.chapter, author=self.student, content="One"
        )
        second = ChapterDraft.objects.create(
            chapter=self.chapter, author=self.student, content="Two"
        )
        third = ChapterDraft.objects.create(
            chapter=self.chapter, author=self.student, content="Three"
        )
        self.assertEqual(
            [first.version, second.version, third.version], [1, 2, 3]
        )

    def test_current_draft_is_the_latest_version(self):
        ChapterDraft.objects.create(
            chapter=self.chapter, author=self.student, content="One"
        )
        latest = ChapterDraft.objects.create(
            chapter=self.chapter, author=self.student, content="Two"
        )
        self.assertEqual(self.chapter.current_draft.pk, latest.pk)

    def test_submitted_draft_is_the_latest_submitted_version(self):
        ChapterDraft.objects.create(
            chapter=self.chapter,
            author=self.student,
            content="One",
            is_submitted=True,
        )
        latest = ChapterDraft.objects.create(
            chapter=self.chapter, author=self.student, content="Two"
        )
        self.assertEqual(self.chapter.submitted_draft.version, 1)
        self.assertNotEqual(self.chapter.submitted_draft.pk, latest.pk)


class AuthenticationBackendTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "dbauth",
            password="pass12345",
            role=User.Role.STUDENT,
            email="dbauth@uni.edu",
        )

    def test_login_with_username_works(self):
        self.assertTrue(
            self.client.login(username="dbauth", password="pass12345")
        )

    def test_login_with_email_works(self):
        self.assertTrue(
            self.client.login(username="dbauth@uni.edu", password="pass12345")
        )

    def test_login_with_wrong_password_fails(self):
        self.assertFalse(
            self.client.login(username="dbauth@uni.edu", password="nope")
        )

    def test_unknown_email_fails(self):
        self.assertFalse(
            self.client.login(username="missing@uni.edu", password="pass12345")
        )


class ModelMetadataTests(DatabaseTestMixin, TestCase):
    def setUp(self):
        self.make_users()

    def test_str_representations_are_readable(self):
        project = self.make_project()
        chapter = Chapter.objects.create(
            project=project, number=1, title="Introduction"
        )
        source = Source.objects.create(
            project=project, title="Source", authors="Author"
        )
        citation = Citation.objects.create(
            project=project, source=source, style=Citation.Style.APA
        )
        draft = ChapterDraft.objects.create(
            chapter=chapter, author=self.student, content="Draft"
        )
        review = ChapterReview.objects.create(
            chapter=chapter,
            reviewer=self.teacher,
            decision=ChapterReview.Decision.APPROVED,
        )
        membership = ProjectMembership.objects.get(project=project)
        supervision = Supervision.objects.get(project=project)
        self.assertEqual(str(project), "Database project")
        self.assertEqual(str(chapter), "Chapter 1: Introduction")
        self.assertEqual(str(source), "Source")
        self.assertIn("Source", str(citation))
        self.assertEqual(str(draft), "Chapter 1: Introduction - v1")
        self.assertIn("Approved", str(review))
        self.assertIn("Database project", str(membership))
        self.assertIn("supervises", str(supervision))

    def test_badge_classes_map_to_status_values(self):
        project = self.make_project(status=Project.Status.IN_PROGRESS)
        chapter = Chapter.objects.create(
            project=project, number=1, title="Introduction"
        )
        self.assertEqual(project.badge_class, "badge--blue")
        self.assertEqual(chapter.badge_class, "badge--gray")

    def test_validation_error_is_raised_for_invalid_year(self):
        source = Source(
            project=self.make_project(), title="T", authors="A", year=3000
        )
        with self.assertRaises(ValidationError):
            source.full_clean()

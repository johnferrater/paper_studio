from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.collaboration.models import ProjectMembership

from .models import Chapter, Project


class ProjectAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            "owner", password="pass12345", role="STUDENT"
        )
        cls.other = User.objects.create_user(
            "other", password="pass12345", role="STUDENT"
        )
        cls.teacher = User.objects.create_user(
            "teach", password="pass12345", role="TEACHER"
        )
        cls.project = Project.objects.create(
            title="Paper", owner=cls.owner, adviser=cls.teacher
        )

    def test_owner_can_view_project(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.project.get_absolute_url())
        self.assertEqual(response.status_code, 200)

    def test_non_member_cannot_view_project(self):
        self.client.force_login(self.other)
        response = self.client.get(self.project.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_member_can_view_project(self):
        ProjectMembership.objects.create(project=self.project, user=self.other)
        self.client.force_login(self.other)
        response = self.client.get(self.project.get_absolute_url())
        self.assertEqual(response.status_code, 200)

    def test_adviser_can_view_project(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.project.get_absolute_url())
        self.assertEqual(response.status_code, 200)

    def test_demoted_adviser_cannot_view_project_by_adviser_assignment(self):
        self.teacher.role = User.Role.STUDENT
        self.teacher.save(update_fields=["role"])
        self.client.force_login(self.teacher)

        response = self.client.get(self.project.get_absolute_url())

        self.assertEqual(response.status_code, 404)

    def test_visible_member_cannot_set_chapter_workflow_status(self):
        ProjectMembership.objects.create(project=self.project, user=self.other)
        self.client.force_login(self.other)

        for number, forged_status in enumerate(
            (Chapter.Status.APPROVED, Chapter.Status.FOR_REVIEW), start=1
        ):
            response = self.client.post(
                reverse("research:chapter_create", args=[self.project.pk]),
                {
                    "number": number,
                    "title": f"Chapter {number}",
                    "status": forged_status,
                },
            )
            self.assertEqual(response.status_code, 302)
            chapter = Chapter.objects.get(project=self.project, number=number)
            self.assertEqual(chapter.status, Chapter.Status.DRAFT)

    def test_student_can_create_project(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("research:project_create"),
            {"title": "New paper", "abstract": "", "deadline": ""},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Project.objects.filter(title="New paper", owner=self.owner).exists()
        )

    def test_teacher_cannot_create_project(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("research:project_create"),
            {"title": "Nope", "abstract": "", "deadline": ""},
        )
        self.assertEqual(response.status_code, 403)

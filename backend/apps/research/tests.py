from unittest import mock

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.collaboration.models import ProjectMembership
from apps.writing.models import ChapterDraft

from .models import Chapter, Project, ResearchTask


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
            {
                "title": "New paper",
                "research_field": "Education",
                "abstract": "Study context",
                "objectives": "Understand the topic",
                "research_questions": "What factors matter?",
                "deadline": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        project = Project.objects.get(title="New paper", owner=self.owner)
        self.assertEqual(project.research_field, "Education")
        self.assertEqual(project.objectives, "Understand the topic")
        self.assertEqual(project.research_questions, "What factors matter?")

    def test_teacher_cannot_create_project(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("research:project_create"),
            {"title": "Nope", "abstract": "", "deadline": ""},
        )
        self.assertEqual(response.status_code, 403)


class ResearchTaskWorkflowTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            "task-owner", password="pass12345", role="STUDENT"
        )
        self.other = User.objects.create_user(
            "task-other", password="pass12345", role="STUDENT"
        )
        self.teacher = User.objects.create_user(
            "task-teacher", password="pass12345", role="TEACHER"
        )
        self.project = Project.objects.create(
            title="Task project",
            owner=self.owner,
            adviser=self.teacher,
        )
        self.chapter = Chapter.objects.create(
            project=self.project,
            title="Background",
            number=1,
        )

    def test_student_can_create_and_update_chapter_task(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("research:task_create", args=[self.project.pk]),
            {
                "title": "Review the evidence",
                "description": "Compare the supplied studies.",
                "chapter": self.chapter.pk,
                "due_date": "2027-01-15",
                "priority": ResearchTask.Priority.HIGH,
                "status": ResearchTask.Status.TODO,
            },
        )
        self.assertEqual(response.status_code, 302)
        task = ResearchTask.objects.get(title="Review the evidence")
        self.assertEqual(task.project, self.project)
        self.assertEqual(task.chapter, self.chapter)
        self.assertEqual(task.created_by, self.owner)

        response = self.client.post(
            reverse(
                "research:task_update",
                args=[self.project.pk, task.pk],
            ),
            {
                "title": task.title,
                "description": task.description,
                "chapter": task.chapter.pk,
                "due_date": task.due_date.isoformat(),
                "priority": task.priority,
                "status": ResearchTask.Status.DONE,
            },
        )
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, ResearchTask.Status.DONE)

    def test_task_cannot_be_assigned_to_chapter_in_another_project(self):
        other_project = Project.objects.create(title="Other", owner=self.other)
        other_chapter = Chapter.objects.create(
            project=other_project,
            title="Other chapter",
            number=1,
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("research:task_create", args=[self.project.pk]),
            {
                "title": "Cross-project task",
                "chapter": other_chapter.pk,
                "priority": ResearchTask.Priority.NORMAL,
                "status": ResearchTask.Status.TODO,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            ResearchTask.objects.filter(title="Cross-project task").exists()
        )

    def test_teacher_cannot_create_student_tasks(self):
        self.client.force_login(self.teacher)

        response = self.client.get(
            reverse("research:task_create", args=[self.project.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_nonmember_cannot_update_project_task(self):
        task = ResearchTask.objects.create(
            project=self.project,
            title="Private project task",
        )
        self.client.force_login(self.other)

        response = self.client.get(
            reverse(
                "research:task_update",
                args=[self.project.pk, task.pk],
            )
        )

        self.assertEqual(response.status_code, 404)


class ResearchQualityCheckTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            "quality-student", password="pass12345", role="STUDENT"
        )
        self.teacher = User.objects.create_user(
            "quality-teacher", password="pass12345", role="TEACHER"
        )
        self.project = Project.objects.create(
            title="Quality project",
            owner=self.student,
            adviser=self.teacher,
            objectives="Describe the research process",
            research_questions="How do participants describe it?",
        )
        self.chapter = Chapter.objects.create(
            project=self.project,
            title="Methodology",
            number=3,
        )
        ChapterDraft.objects.create(
            chapter=self.chapter,
            author=self.student,
            content="The study uses interviews with participants.",
        )
        self.url = reverse("research:quality_check", args=[self.project.pk])

    def test_student_can_request_actionable_quality_recommendations(self):
        self.client.force_login(self.student)
        with mock.patch(
            "apps.assistant.services.ask_assistant",
            return_value="Clarify how the methods answer the question.",
        ) as assistant:
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Clarify how the methods answer the question.")
        prompt = assistant.call_args.args[2]
        self.assertIn("How do participants describe it?", prompt)
        self.assertIn("The study uses interviews", prompt)
        self.assertEqual(assistant.call_args.kwargs["focus"], "quality_review")

    def test_teacher_cannot_run_student_quality_check(self):
        self.client.force_login(self.teacher)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_provider_failure_is_reported_without_saving_a_result(self):
        self.client.force_login(self.student)
        with mock.patch(
            "apps.assistant.services.ask_assistant",
            return_value="The AI assistant is unavailable right now (APIConnectionError).",
        ):
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"AI recommendations", response.content)

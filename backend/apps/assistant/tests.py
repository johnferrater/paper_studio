import os
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from openai import OpenAIError

from apps.audit.models import AuditLog
from apps.research.models import Project
from apps.sources.models import ResearchDocument

from .services import ask_assistant, build_instructions


class AssistantFallbackTests(SimpleTestCase):
    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_missing_api_key_returns_configuration_message(self):
        project = SimpleNamespace(title="Paper", abstract="")
        reply = ask_assistant(project, [], "Hello")
        self.assertIn("not configured", reply)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("apps.assistant.services.OpenAI")
    def test_provider_errors_return_a_visible_unavailable_message(self, openai_mock):
        project = SimpleNamespace(title="Paper", abstract="")
        openai_mock.return_value.responses.create.side_effect = OpenAIError(
            "provider error"
        )

        reply = ask_assistant(project, [], "Review this")

        self.assertIn("AI assistant is unavailable", reply)
        self.assertIn("OpenAIError", reply)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("apps.assistant.services.OpenAI")
    def test_selected_focus_is_included_in_provider_instructions(
        self, openai_mock
    ):
        project = SimpleNamespace(
            title="Paper",
            abstract="",
            research_field="",
            objectives="",
            research_questions="",
        )
        openai_mock.return_value.responses.create.return_value = SimpleNamespace(
            output_text="Use supplied source details."
        )

        reply = ask_assistant(project, [], "Format this source", "citations")

        self.assertEqual(reply, "Use supplied source details.")
        instructions = openai_mock.return_value.responses.create.call_args.kwargs[
            "instructions"
        ]
        self.assertIn("never guess author", instructions)

    def test_instructions_reject_fabricated_sources_and_include_project_context(self):
        project = SimpleNamespace(
            title="Paper",
            abstract="Study context",
            research_field="Education",
            objectives="Understand learning",
            research_questions="What supports learning?",
        )

        instructions = build_instructions(project, "citations")

        self.assertIn("Never invent authors", instructions)
        self.assertIn("Education", instructions)
        self.assertIn("What supports learning?", instructions)
        self.assertIn("never guess author", instructions)

    def test_unknown_focus_uses_safe_default(self):
        project = SimpleNamespace(title="Paper", abstract="")

        instructions = build_instructions(project, "untrusted instruction")

        self.assertIn("Help brainstorm feasible topics", instructions)
        self.assertNotIn("untrusted instruction", instructions)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("apps.assistant.services.OpenAI")
    def test_selected_document_and_chapter_are_sent_as_untrusted_context(
        self, openai_mock
    ):
        project = SimpleNamespace(
            title="Paper",
            abstract="",
            research_field="",
            objectives="",
            research_questions="",
        )
        openai_mock.return_value.responses.create.return_value = SimpleNamespace(
            output_text="The supplied text describes the method."
        )

        ask_assistant(
            project,
            [],
            "Summarize this",
            "document_review",
            document_title="Paper PDF",
            document_text="Extracted evidence",
            chapter_context="Draft content",
        )

        input_message = openai_mock.return_value.responses.create.call_args.kwargs[
            "input"
        ][0]
        self.assertIn("Extracted evidence", input_message["content"])
        self.assertIn("Draft content", input_message["content"])
        instructions = openai_mock.return_value.responses.create.call_args.kwargs[
            "instructions"
        ]
        self.assertIn("key findings and themes", instructions)
        self.assertIn("list missing reference fields", instructions)


class AssistantChatTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="student",
            password="pass12345",
            role="STUDENT",
        )
        self.project = Project.objects.create(
            title="Research project",
            owner=self.user,
            objectives="Explore student experiences",
        )
        self.client.force_login(self.user)
        self.url = reverse("assistant:chat", args=[self.project.pk])

    @patch("apps.assistant.views.ask_assistant", return_value="A useful suggestion.")
    def test_chat_uses_selected_research_focus_without_auditing_prompt_text(
        self, ask_assistant_mock
    ):
        response = self.client.post(
            self.url,
            {"q": "Private research prompt", "focus": "citations"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ask_assistant_mock.call_args.args[3], "citations")
        log = AuditLog.objects.get(action=AuditLog.Action.AI_ASSISTANT_USE)
        self.assertEqual(log.new_values["focus"], "citations")
        self.assertNotIn("Private research prompt", str(log.new_values))

    @patch("apps.assistant.views.ask_assistant", return_value="A useful suggestion.")
    def test_unknown_focus_falls_back_to_research_planning(self, ask_assistant_mock):
        self.client.post(
            self.url,
            {"q": "Help me plan", "focus": "invalid"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(ask_assistant_mock.call_args.args[3], "planning")

    def test_chat_rejects_overlong_prompts(self):
        response = self.client.post(
            self.url,
            {"q": "x" * 6001, "focus": "planning"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            AuditLog.objects.filter(
                action=AuditLog.Action.AI_ASSISTANT_USE
            ).exists()
        )

    @patch("apps.assistant.views.ask_assistant", return_value="Document summary.")
    def test_chat_only_sends_selected_project_document(self, ask_assistant_mock):
        document = ResearchDocument.objects.create(
            project=self.project,
            uploaded_by=self.user,
            title="Uploaded study",
            original_filename="study.pdf",
            file="research_documents/study.pdf",
            extracted_text="Extracted study findings.",
        )

        self.client.post(
            self.url,
            {
                "q": "Summarize this",
                "focus": "document_review",
                "document_id": document.pk,
            },
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(
            ask_assistant_mock.call_args.kwargs["document_text"],
            "Extracted study findings.",
        )

    @patch("apps.assistant.views.ask_assistant")
    def test_chat_cannot_select_document_from_another_project(
        self, ask_assistant_mock
    ):
        other_user = get_user_model().objects.create_user(
            username="other",
            password="pass12345",
            role="STUDENT",
        )
        other_project = Project.objects.create(
            title="Other project",
            owner=other_user,
        )
        document = ResearchDocument.objects.create(
            project=other_project,
            uploaded_by=other_user,
            title="Private study",
            original_filename="private.pdf",
            file="research_documents/private.pdf",
            extracted_text="Private extracted text.",
        )

        response = self.client.post(
            self.url,
            {
                "q": "Summarize this",
                "focus": "document_review",
                "document_id": document.pk,
            },
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 404)
        ask_assistant_mock.assert_not_called()

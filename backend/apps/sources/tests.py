from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.research.models import Project

from .models import Source


from pathlib import Path
import pymupdf
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.research.models import Project

from .documents import MAX_PDF_SIZE, extract_pdf_text
from .models import ResearchDocument, Source


class ResearchDocumentUploadTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student = user_model.objects.create_user(
            username="document-student",
            password="pass12345",
            role="STUDENT",
        )
        self.other = user_model.objects.create_user(
            username="document-other",
            password="pass12345",
            role="STUDENT",
        )
        self.teacher = user_model.objects.create_user(
            username="document-teacher",
            password="pass12345",
            role="TEACHER",
        )
        self.project = Project.objects.create(
            title="Document project",
            owner=self.student,
            adviser=self.teacher,
        )
        self.other_project = Project.objects.create(
            title="Other document project",
            owner=self.other,
        )
        self.source = Source.objects.create(
            project=self.project,
            title="Methods paper",
            authors="A. Researcher",
            year=2020,
        )

    def tearDown(self):
        for document in ResearchDocument.objects.filter(
            project__owner__in=(self.student, self.other)
        ):
            if document.file:
                document.file.delete(save=False)
        super().tearDown()

    @staticmethod
    def make_pdf(text="Evidence from the uploaded study."):
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((72, 72), text)
        content = pdf.tobytes()
        pdf.close()
        return content

    def upload(self, project, title="Uploaded study", source=""):
        self.client.force_login(project.owner)
        return self.client.post(
            reverse("sources:document_upload", args=[project.pk]),
            {
                "title": title,
                "source": source,
                "file": SimpleUploadedFile(
                    "study.pdf",
                    self.make_pdf(),
                    content_type="application/pdf",
                ),
            },
        )

    def test_student_upload_extracts_text_and_links_project_source(self):
        response = self.upload(self.project, source=str(self.source.pk))

        self.assertEqual(response.status_code, 302)
        document = ResearchDocument.objects.get(project=self.project)
        self.assertEqual(document.source, self.source)
        self.assertEqual(document.page_count, 1)
        self.assertIn("Evidence from the uploaded study", document.extracted_text)
        self.assertNotIn(
            str(settings.MEDIA_ROOT).lower(),
            str(Path(document.file.path)).lower(),
        )
        with self.assertRaises(ValueError):
            document.file.storage.url(document.file.name)

    def test_non_pdf_content_is_rejected(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("sources:document_upload", args=[self.project.pk]),
            {
                "title": "Invalid paper",
                "source": "",
                "file": SimpleUploadedFile(
                    "not-a-pdf.pdf",
                    b"not a PDF file",
                    content_type="application/pdf",
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not a valid PDF")
        self.assertFalse(ResearchDocument.objects.exists())

    def test_over_limit_upload_is_rejected(self):
        uploaded_file = SimpleUploadedFile(
            "large.pdf",
            b"%PDF-" + b"x" * MAX_PDF_SIZE,
            content_type="application/pdf",
        )

        with self.assertRaisesMessage(ValidationError, "15 MB or smaller"):
            extract_pdf_text(uploaded_file)

    def test_source_from_another_project_cannot_be_linked(self):
        other_source = Source.objects.create(
            project=self.other_project,
            title="Unrelated paper",
            authors="B. Author",
            year=2021,
        )
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("sources:document_upload", args=[self.project.pk]),
            {
                "title": "Study",
                "source": str(other_source.pk),
                "file": SimpleUploadedFile(
                    "study.pdf", self.make_pdf(), content_type="application/pdf"
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ResearchDocument.objects.exists())

    def test_teacher_cannot_upload_but_assigned_teacher_can_download(self):
        response = self.upload(self.project)
        document = ResearchDocument.objects.get(project=self.project)
        self.client.force_login(self.teacher)

        upload_response = self.client.get(
            reverse("sources:document_upload", args=[self.project.pk])
        )
        download_response = self.client.get(
            reverse("sources:document_download", args=[document.pk])
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(upload_response.status_code, 403)
        try:
            self.assertEqual(download_response.status_code, 200)
            self.assertEqual(download_response["X-Content-Type-Options"], "nosniff")
            self.assertIn("attachment", download_response["Content-Disposition"])
        finally:
            download_response.close()

    def test_nonmember_cannot_download_project_document(self):
        self.upload(self.project)
        document = ResearchDocument.objects.get(project=self.project)
        self.client.force_login(self.other)

        response = self.client.get(
            reverse("sources:document_download", args=[document.pk])
        )

        self.assertEqual(response.status_code, 404)


class SourceListQualityChecksTests(TestCase):
    def setUp(self):
        self.student = get_user_model().objects.create_user(
            username="student",
            password="pass12345",
            role="STUDENT",
        )
        self.project = Project.objects.create(
            title="Research",
            owner=self.student,
        )
        self.client.force_login(self.student)

    def test_source_list_flags_duplicates_and_missing_years(self):
        first = Source.objects.create(
            project=self.project,
            title="Research methods",
            authors="A. Researcher",
            year=None,
        )
        duplicate = Source.objects.create(
            project=self.project,
            title="research methods",
            authors="a. researcher",
            year=2020,
        )
        unique = Source.objects.create(
            project=self.project,
            title="Other study",
            authors="B. Scholar",
            year=2021,
        )

        response = self.client.get(reverse("sources:source_list"))

        sources = {source.pk: source for source in response.context["sources"]}
        self.assertTrue(sources[first.pk].possible_duplicate)
        self.assertTrue(sources[duplicate.pk].possible_duplicate)
        self.assertFalse(sources[unique.pk].possible_duplicate)
        self.assertContains(response, "Possible duplicate")
        self.assertContains(response, "Year missing")

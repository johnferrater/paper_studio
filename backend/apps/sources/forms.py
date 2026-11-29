from django import forms
from django.core.exceptions import ValidationError

from apps.core.forms import StyledModelForm

from .documents import extract_pdf_text
from .models import ResearchDocument, Source


class SourceForm(StyledModelForm):
    class Meta:
        model = Source
        fields = (
            "title",
            "authors",
            "year",
            "source_type",
            "publisher",
            "url",
            "doi",
            "notes",
        )

    def clean_doi(self):
        """Store a missing DOI as NULL so the unique index stays usable."""
        doi = (self.cleaned_data.get("doi") or "").strip()
        return doi or None


class ResearchDocumentForm(StyledModelForm):
    class Meta:
        model = ResearchDocument
        fields = ("title", "file", "source")

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].required = False
        self.fields["source"].queryset = Source.objects.filter(project=project)

    def clean_file(self):
        uploaded_file = self.cleaned_data["file"]
        try:
            self.pdf_metadata = extract_pdf_text(uploaded_file)
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc
        return uploaded_file

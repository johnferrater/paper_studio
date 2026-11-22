from django import forms

from apps.core.forms import StyledModelForm

from .models import Source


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

"""Keep formatted citations in sync with the sources they are built from."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.sources.models import Source

from .formatting import format_citation
from .models import Citation


@receiver(post_save, sender=Source)
def refresh_citations_for_source(sender, instance, **kwargs):
    """Re-format every citation that points at an edited source."""
    for citation in Citation.objects.filter(source=instance):
        text = format_citation(instance, citation.style)
        if text == citation.formatted_text:
            continue
        citation.formatted_text = text
        citation.save(update_fields=["formatted_text", "updated_at"])

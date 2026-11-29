from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateDocumentStorage(FileSystemStorage):
    def __init__(self):
        location = getattr(
            settings,
            "PRIVATE_DOCUMENT_ROOT",
            Path(settings.BASE_DIR).parent / "private_uploads",
        )
        super().__init__(location=location)

    def url(self, name):
        raise ValueError("Private research documents are not available by URL.")

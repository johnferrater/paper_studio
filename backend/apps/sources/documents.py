import uuid

import pymupdf
from django.core.exceptions import ValidationError

MAX_PDF_SIZE = 15 * 1024 * 1024
MAX_PDF_PAGES = 250
MAX_EXTRACTED_TEXT_CHARS = 250_000


def private_document_upload_path(instance, filename):
    return f"research_documents/{instance.project_id}/{uuid.uuid4().hex}.pdf"


def extract_pdf_text(uploaded_file):
    if uploaded_file.size > MAX_PDF_SIZE:
        raise ValidationError("PDF files must be 15 MB or smaller.")
    if not uploaded_file.name.lower().endswith(".pdf"):
        raise ValidationError("Upload a PDF file.")

    uploaded_file.seek(0)
    if b"%PDF-" not in uploaded_file.read(1024):
        raise ValidationError("The uploaded file is not a valid PDF.")

    uploaded_file.seek(0)
    document = None
    page_count = 0
    try:
        document = pymupdf.open(
            stream=uploaded_file.read(),
            filetype="pdf",
        )
        if document.needs_pass:
            raise ValidationError("Password-protected PDFs are not supported.")
        if document.page_count > MAX_PDF_PAGES:
            raise ValidationError(
                f"PDF files must have {MAX_PDF_PAGES} pages or fewer."
            )
        page_count = document.page_count

        text_parts = []
        text_length = 0
        is_truncated = False
        for page in document:
            remaining = MAX_EXTRACTED_TEXT_CHARS - text_length
            if remaining <= 0:
                is_truncated = True
                break
            page_text = page.get_text("text")
            if len(page_text) > remaining:
                page_text = page_text[:remaining]
                is_truncated = True
            text_parts.append(page_text)
            text_length += len(page_text)
            if is_truncated:
                break
    except ValidationError:
        raise
    except (
        pymupdf.FileDataError,
        pymupdf.EmptyFileError,
        RuntimeError,
        ValueError,
    ) as exc:
        raise ValidationError("The PDF could not be opened or read.") from exc
    finally:
        if document is not None:
            document.close()
        uploaded_file.seek(0)

    return {
        "extracted_text": "".join(text_parts),
        "page_count": page_count,
        "is_text_truncated": is_truncated,
    }

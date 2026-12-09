"""Read resume documents stored in S3 and extract their text content."""

from __future__ import annotations

import io

from docx import Document
from pypdf import PdfReader

from file_downloader.downloader import download_from_presigned_url

_PDF_MAGIC = b"%PDF"
_ZIP_MAGIC = b"PK\x03\x04"  # .docx files are zip archives

# Below this many non-whitespace characters there is no resume to read: a PDF
# made of images (a scan, or a design tool exporting the page as a picture)
# yields an empty string, and a model handed an empty resume fills the schema
# from the prompt's own example instead of failing.
MIN_READABLE_CHARS = 50


class UnreadableResumeError(ValueError):
    """The document opened, but it carries no text that can be read."""


def read_resume(presigned_url: str) -> str:
    """Download a resume from a presigned S3 URL and return its text content.

    Supports PDF and DOCX documents.

    Args:
        presigned_url: A presigned S3 URL pointing to a .pdf or .docx file.

    Returns:
        The extracted text content as a single string.

    Raises:
        UnreadableResumeError: the document has no selectable text (for
            example, a scanned or image-only PDF).
        ValueError: the document is neither a PDF nor a DOCX.
    """
    content = download_from_presigned_url(presigned_url)

    if content.startswith(_PDF_MAGIC):
        return _require_text(_read_pdf(content))
    if content.startswith(_ZIP_MAGIC):
        return _require_text(_read_docx(content))
    raise ValueError("Unsupported document format; expected PDF or DOCX.")


def _require_text(text: str) -> str:
    if len("".join(text.split())) < MIN_READABLE_CHARS:
        raise UnreadableResumeError(
            "The document has no readable text; it may be a scanned or image-only "
            "file. Upload a PDF or DOCX whose text can be selected."
        )
    return text


def _read_pdf(content: bytes) -> str:
    """Extract text from PDF bytes."""
    reader = PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_docx(content: bytes) -> str:
    """Extract text from DOCX bytes."""
    document = Document(io.BytesIO(content))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)
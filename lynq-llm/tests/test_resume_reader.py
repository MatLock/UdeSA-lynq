"""Tests for ``read_resume``'s refusal of documents without readable text."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

from pypdf import PdfWriter

from file_reader.resume_reader import UnreadableResumeError, read_resume

_URL = "https://bucket.s3/cv.pdf?X-Amz-Signature=get"


def _blank_pdf() -> bytes:
    """A valid one-page PDF with no text, like a scan or a page exported as an image."""
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class ReadResumeTests(unittest.TestCase):

    def test_rejects_a_pdf_without_readable_text(self) -> None:
        with patch("file_reader.resume_reader.download_from_presigned_url",
                   return_value=_blank_pdf()):
            with self.assertRaises(UnreadableResumeError):
                read_resume(_URL)

    def test_an_unreadable_document_is_still_a_value_error(self) -> None:
        # Callers that only handle ValueError keep refusing the document.
        self.assertTrue(issubclass(UnreadableResumeError, ValueError))

    def test_returns_the_text_when_there_is_enough_of_it(self) -> None:
        text = "Senior accountant with ten years of experience in audit and tax."
        with patch("file_reader.resume_reader.download_from_presigned_url",
                   return_value=b"%PDF-1.7 placeholder"), \
             patch("file_reader.resume_reader._read_pdf", return_value=text):
            self.assertEqual(read_resume(_URL), text)

    def test_rejects_text_made_only_of_whitespace(self) -> None:
        with patch("file_reader.resume_reader.download_from_presigned_url",
                   return_value=b"%PDF-1.7 placeholder"), \
             patch("file_reader.resume_reader._read_pdf", return_value=" \n \n\t "):
            with self.assertRaises(UnreadableResumeError):
                read_resume(_URL)

    def test_still_rejects_an_unsupported_format(self) -> None:
        with patch("file_reader.resume_reader.download_from_presigned_url",
                   return_value=b"GIF89a"):
            with self.assertRaises(ValueError) as caught:
                read_resume(_URL)
        self.assertNotIsInstance(caught.exception, UnreadableResumeError)


if __name__ == "__main__":
    unittest.main()

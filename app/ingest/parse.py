"""Turn an uploaded file into pages of text. Every failure becomes an IngestError with a
message a person can act on."""
from __future__ import annotations

import io
import zipfile
from pathlib import PurePath

from docx import Document
from docx.table import Table
from pypdf import PdfReader


class IngestError(Exception):
    pass


MAX_PDF_PAGES = 1000
MAX_DOCX_UNZIPPED = 100 * 1024 * 1024


def parse(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    """Return (page_number, text) pairs. page_number is None for DOCX and TXT."""
    ext = PurePath(filename).suffix.lower()
    if ext not in {".pdf", ".docx", ".txt"}:
        raise IngestError("Unsupported file type. Upload a PDF, DOCX or TXT file.")
    if not data:
        raise IngestError("The file is empty.")

    if ext == ".txt":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise IngestError("The text file is not valid UTF-8.")
        if "\x00" in text:
            raise IngestError("The file looks binary, not plain text.")
        pages = [(None, text)]
    elif ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if len(reader.pages) > MAX_PDF_PAGES:
                raise IngestError(f"The PDF has more than {MAX_PDF_PAGES} pages.")
            pages = [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
        except IngestError:
            raise
        except Exception as exc:
            raise IngestError("The PDF is corrupt or password-protected.") from exc
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_DOCX_UNZIPPED:
                    raise IngestError("The DOCX expands to an unreasonable size.")
            doc = Document(io.BytesIO(data))
            blocks = []
            for item in doc.iter_inner_content():  # keeps paragraphs and tables in order
                if isinstance(item, Table):
                    blocks.extend(" | ".join(c.text for c in row.cells) for row in item.rows)
                else:
                    blocks.append(item.text)
            pages = [(None, "\n".join(blocks))]
        except IngestError:
            raise
        except Exception as exc:
            raise IngestError("The DOCX is corrupt.") from exc

    if not any(text.strip() for _, text in pages):
        if ext == ".pdf":
            raise IngestError("No text found. This looks like an image-only PDF, and OCR is not supported.")
        raise IngestError("The file contains no text.")
    return pages

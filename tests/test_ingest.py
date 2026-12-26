import io

import pytest
from reportlab.pdfgen import canvas

from app.ingest.chunk import chunk_pages
from app.ingest.clean import clean, strip_headers_footers, unwrap
from app.ingest.parse import IngestError, parse
from app.ingest.service import DuplicateError


def test_headers_footers_and_page_numbers_removed():
    pages = [f"ACME Handbook\nBody text for section {w}.\nPage {i} of 4" for i, w in
             enumerate(["alpha", "beta", "gamma", "delta"], 1)]
    out = strip_headers_footers(pages)
    assert out[0] == "Body text for section alpha."
    assert all("ACME" not in p and "Page" not in p for p in out)


def test_broken_line_wraps_are_joined_but_paragraphs_stay():
    text = "This sentence was wrapped by the editor because it was too\nlong for one line.\n\nNext para-\ngraph."
    assert unwrap(text) == ("This sentence was wrapped by the editor because it was too long for one line."
                            "\n\nNext paragraph.")


def test_single_page_number_body_is_kept():
    assert clean([(None, "2024")])[0][1] == "2024"


def test_chunks_respect_size_and_carry_metadata():
    chunks = chunk_pages("d1", "a.pdf", [(1, "word " * 500), (2, "other " * 50)], size=200, overlap=40)
    assert all(len(c.text) <= 200 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].source == "a.pdf (page 1)" and chunks[-1].page == 2


def test_overlap_must_be_smaller_than_size():
    with pytest.raises(ValueError):
        chunk_pages("d", "a.txt", [(None, "x")], size=100, overlap=100)


def blank_pdf():
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.rect(10, 10, 50, 50, fill=1)
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.mark.parametrize("name,data,message", [
    ("a.txt", b"", "empty"), ("a.exe", b"x", "Unsupported"), ("a.pdf", b"not a pdf", "corrupt"),
    ("a.docx", b"not a zip", "corrupt"), ("a.pdf", blank_pdf(), "image-only"), ("a.txt", b"  \n ", "no text"),
])
def test_bad_files_give_clear_errors(name, data, message):
    with pytest.raises(IngestError, match=message):
        parse(name, data)


def test_duplicate_rejected_by_hash_and_delete_removes_chunks(loaded):
    from tests.conftest import DOC
    with pytest.raises(DuplicateError, match="already uploaded"):
        loaded.documents.ingest("copy.txt", DOC)
    doc_id = loaded.documents.list()[0]["id"]
    assert loaded.documents.delete(doc_id)
    assert loaded.store.search("annual leave") == []


def test_headings_and_fields_are_not_joined_when_blank_lines_are_lost():
    text = ("Resolution: https://mail.python.org/archives/a-long-thread-id\nAbstract\n========\n"
            "Author: Benjamin Peterson <benjamin@python.org>\nStatus: Active")
    assert unwrap(text).split("\n") == text.split("\n")

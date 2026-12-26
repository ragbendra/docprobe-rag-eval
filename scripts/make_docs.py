"""Build docs/ from a checkout of github.com/python/peps (all chosen PEPs are public domain).
Usage: python scripts/make_docs.py /path/to/peps/peps docs
Most stay TXT; one becomes a DOCX and one a paged PDF with a running header and page numbers,
so the loaders and the cleaning step are exercised on real layouts."""
import sys
from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

TXT = ["0008", "0257", "0387", "0498", "0518", "0572", "0621", "3333"]


def main(src: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for n in TXT:
        (out / f"pep-{n}.txt").write_text((src / f"pep-{n}.rst").read_text(encoding="utf-8"), encoding="utf-8")

    doc = Document()
    for block in (src / "pep-0405.rst").read_text(encoding="utf-8").split("\n\n"):
        doc.add_paragraph(block)
    doc.core_properties.author = "python/peps"
    doc.save(out / "pep-0405.docx")

    width, height = A4
    pdf = canvas.Canvas(str(out / "pep-0602.pdf"), pagesize=A4, invariant=1)
    lines = (src / "pep-0602.rst").read_text(encoding="utf-8").split("\n")
    per_page = 58
    pages = range(0, len(lines), per_page)
    for page, start in enumerate(pages, 1):
        pdf.setFont("Courier", 8)
        pdf.drawString(50, height - 30, "PEP 602 - Annual Release Cycle for Python")
        for i, line in enumerate(lines[start:start + per_page]):
            pdf.drawString(50, height - 60 - i * 12, line.replace("\u0141", "L").encode("latin-1", "replace").decode("latin-1"))
        pdf.drawString(width / 2, 30, f"Page {page} of {len(pages)}")
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

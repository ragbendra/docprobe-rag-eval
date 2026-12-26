"""Remove repeated headers and footers, page numbers and broken line wraps."""
from __future__ import annotations

import re
from collections import Counter

PAGE_NUMBER = re.compile(r"^\s*(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?\s*$|^\s*-\s*\d{1,4}\s*-\s*$", re.I)
NEW_BLOCK = re.compile(r"^\s*(?:[-*•]|\d+[.)]|[a-z][.)]|#|\||>>>|\.\.)\s")
FIELD = re.compile(r"^[A-Z][A-Za-z-]{1,30}: ")  # "Author: ...", "Status: ..."
UNDERLINE = re.compile(r"^([=\-~^*#])\1{2,}$")
EDGE = 3  # lines at the top and bottom of a page that may be a header or footer


def _key(line: str) -> str:
    return re.sub(r"\d+", "#", " ".join(line.split()).lower())


def strip_headers_footers(pages: list[str]) -> list[str]:
    split = [[ln for ln in p.split("\n")] for p in pages]
    if len(split) >= 3:
        seen: Counter[str] = Counter()
        for lines in split:
            filled = [ln for ln in lines if ln.strip()]
            seen.update({_key(ln) for ln in filled[:EDGE] + filled[-EDGE:]})
        repeated = {k for k, n in seen.items() if n >= max(3, int(len(split) * 0.6))}
    else:
        repeated = set()
    out = []
    for lines in split:
        filled = [i for i, ln in enumerate(lines) if ln.strip()]
        edges = set(filled[:EDGE] + filled[-EDGE:])
        out.append("\n".join(
            ln for i, ln in enumerate(lines)
            if not (i in edges and (_key(ln) in repeated or (len(split) > 1 and PAGE_NUMBER.match(ln))))))
    return out


def unwrap(text: str) -> str:
    """Join lines that were only wrapped for width. Blank lines, lists and indented code stay."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00ad", "")
    text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", text)  # hy-\nphenated
    out: list[str] = []
    lines = [ln.rstrip() for ln in text.split("\n")]
    for i, line in enumerate(lines):
        # PDF extraction drops blank lines, so headings and fields need their own guards
        heading = i + 1 < len(lines) and UNDERLINE.match(lines[i + 1])
        prev = out[-1] if out else ""
        joinable = (prev and line and len(prev) >= 40 and not prev.endswith((".", ":", "?", "!"))
                    and not line.startswith((" ", "\t")) and not NEW_BLOCK.match(line)
                    and not heading and not FIELD.match(line)
                    and not set(line) <= set("=-~^*#") and not set(prev) <= set("=-~^*#"))
        if joinable:
            out[-1] = f"{prev} {line}"
        else:
            out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def clean(pages: list[tuple[int | None, str]]) -> list[tuple[int | None, str]]:
    texts = strip_headers_footers([t.replace("\r\n", "\n") for _, t in pages])
    return [(number, unwrap(text)) for (number, _), text in zip(pages, texts)]

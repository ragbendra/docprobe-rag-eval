"""Chunking is done per page so every chunk can cite one page number."""
from __future__ import annotations

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass
class Chunk:
    id: str
    doc_id: str
    filename: str
    page: int | None
    index: int
    text: str

    @property
    def source(self) -> str:
        where = f"page {self.page}" if self.page is not None else f"chunk {self.index}"
        return f"{self.filename} ({where})"


def chunk_pages(doc_id: str, filename: str, pages: list[tuple[int | None, str]],
                size: int = 800, overlap: int = 120) -> list[Chunk]:
    if overlap >= size:
        raise ValueError("chunk overlap must be smaller than chunk size")
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    chunks: list[Chunk] = []
    for page, text in pages:
        for piece in splitter.split_text(text):
            index = len(chunks)
            chunks.append(Chunk(f"{doc_id}:{index}", doc_id, filename, page, index, piece))
    return chunks

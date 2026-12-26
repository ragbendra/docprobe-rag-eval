def norm(text: str) -> str:
    return " ".join(text.lower().split())


def has_passage(source: dict, chunk: dict) -> bool:
    """chunk carries "filename" (ours) or only "source" (an external bot)."""
    name = chunk.get("filename") or chunk.get("source", "")
    return source["filename"] in name and norm(source["passage"]) in norm(chunk.get("text", ""))


def first_rank(source: dict, chunks: list[dict]) -> int | None:
    return next((i for i, c in enumerate(chunks, 1) if has_passage(source, c)), None)

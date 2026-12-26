"""The three tools. Arguments are validated with Pydantic; a bad call returns an error
string to the model instead of raising."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent.summarize import merge_chunks, summarize


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=2000, description="What to search for")


class SummarizeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(min_length=1, max_length=200, description="Exact filename from list_documents")


class ListArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


TOOLS = {
    "search_documents": (SearchArgs, "Find passages in the uploaded documents."),
    "summarize_document": (SummarizeArgs, "Summarize one uploaded document."),
    "list_documents": (ListArgs, "List the uploaded documents."),
}

SPECS = [{"type": "function", "function": {"name": name, "description": desc,
                                           "parameters": model.model_json_schema()}}
         for name, (model, desc) in TOOLS.items()]


class ToolError(Exception):
    pass


class Toolbox:
    def __init__(self, documents, llm, settings, mode: str):
        self.documents, self.llm, self.s, self.mode = documents, llm, settings, mode
        self.retrieved: dict[str, dict] = {}
        self.extra_tokens = [0, 0]

    def run(self, name: str, args: dict) -> str:
        if name not in TOOLS:
            raise ToolError(f"Unknown tool {name!r}. Available: {', '.join(TOOLS)}.")
        try:
            parsed = TOOLS[name][0].model_validate(args)
        except ValidationError as exc:
            err = exc.errors()[0]
            raise ToolError(f"Invalid argument {'.'.join(map(str, err['loc']))}: {err['msg']}")
        return getattr(self, "_" + name)(parsed)

    def _record(self, chunk, score: float | None) -> None:
        self.retrieved.setdefault(chunk.id, {
            "chunk_id": chunk.id, "source": chunk.source, "filename": chunk.filename,
            "page": chunk.page, "chunk_index": chunk.index, "text": chunk.text, "score": score})

    def _search_documents(self, a: SearchArgs) -> str:
        hits = self.documents.store.search(a.query, self.s.top_k, self.mode)
        if not hits:
            return "No passages found."
        blocks = []
        for chunk, score in hits:
            self._record(chunk, round(score, 4))
            body = chunk.text.replace("</chunk>", "").replace("<chunk", "")  # a file cannot close its own wrapper
            blocks.append(f'<chunk id="{chunk.id}" source="{chunk.source.replace(chr(34), "")}">\n{body}\n</chunk>')
        return "\n".join(blocks)

    def _summarize_document(self, a: SummarizeArgs) -> str:
        doc = next((d for d in self.documents.list() if d["filename"].lower() == a.filename.lower()), None)
        if not doc:
            raise ToolError(f"No document named {a.filename!r}. Call list_documents for exact names.")
        chunks = self.documents.store.document_chunks(doc["id"])
        out = summarize(self.llm, merge_chunks([c.text for c in chunks]))
        self.extra_tokens[0] += out["input_tokens"]
        self.extra_tokens[1] += out["output_tokens"]
        return out["overview"] + "\n" + "\n".join(f"- {p}" for p in out["key_points"])

    def _list_documents(self, a: ListArgs) -> str:
        docs = self.documents.list()
        return "\n".join(d["filename"] for d in docs) or "No documents uploaded."

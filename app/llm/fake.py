"""Offline stand-in for a model. It is deterministic word matching, NOT a language model.
It exists so the app, the tester and the tests run without an API key. Numbers produced
with it say nothing about a real model's quality."""
from __future__ import annotations

import json
import re

STOP = set("""a an and are as at be been by can do does for from has have how i if in is it its many
much not of on or should that the their there this to was what when where which who why will with
you your must may according pep python document documents""".split())


def words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9_.]+", text.lower()):
        w = w.strip(".")
        if w and w not in STOP:
            out.add(w[:-1] if len(w) > 3 and w.endswith("s") else w)
    return out


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
    return [" ".join(p.split()) for p in parts if len(p.split()) >= 4]


def overlap(question: str, text: str) -> float:
    q = words(question)
    return len(q & words(text)) / len(q) if q else 0.0


def respond(task: str, messages: list[dict], tools):
    from app.llm.client import LLMResponse, ToolCall

    if task == "summary":
        body = messages[-1]["content"]
        body = body.split("<document>", 1)[-1].rsplit("</document>", 1)[0]
        found = sentences(body)
        return LLMResponse(content=json.dumps({"overview": " ".join(found[:2]), "key_points": found[2:9]}))
    if task == "section":
        body = messages[-1]["content"].split("<document>", 1)[-1]
        return LLMResponse(content=" ".join(sentences(body)[:3]))

    question = next(m["content"] for m in messages if m["role"] == "user")
    tool_results = [m for m in messages if m["role"] == "tool"]
    if not tool_results:
        low = question.lower()
        named = re.search(r"[\w\-]+\.(?:txt|pdf|docx)", question)
        if re.search(r"(which|what|list).{0,20}(files|documents)", low):
            name, args = "list_documents", {}
        elif "summar" in low and named:
            name, args = "summarize_document", {"filename": named.group(0)}
        else:
            name, args = "search_documents", {"query": question}
        return LLMResponse(tool_calls=[ToolCall("call_1", name, json.dumps(args))])

    last = tool_results[-1]["content"]
    name = next(m for m in reversed(messages) if m.get("tool_calls"))["tool_calls"][-1]["function"]["name"]
    if name != "search_documents":
        return LLMResponse(content=json.dumps({"found": True, "answer": last[:1500], "citations": []}))

    best = (0.0, "", "")
    for block in re.finditer(r'<chunk id="([^"]+)"[^>]*>\n(.*?)\n</chunk>', last, re.S):
        for sentence in sentences(block.group(2)):
            score = overlap(question, sentence)
            if score > best[0]:
                best = (score, sentence, block.group(1))
    if best[0] < 0.4:
        return LLMResponse(content=json.dumps({"found": False, "answer": "Not found in documents.", "citations": []}))
    return LLMResponse(content=json.dumps({"found": True, "answer": best[1], "citations": [best[2]]}))

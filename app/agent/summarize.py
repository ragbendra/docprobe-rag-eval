"""Short documents take one call. Long ones are summarized section by section, then combined."""
from __future__ import annotations

from app.agent.jsonio import extract_json
from app.agent.prompts import SECTION, SUMMARY
from app.llm.client import LLMClient

ONE_CALL_LIMIT = 12_000
SECTION_SIZE = 8_000


def merge_chunks(texts: list[str]) -> str:
    """Join chunks back, dropping the overlap each one shares with the previous one."""
    out = ""
    for text in texts:
        cut = next((n for n in range(min(len(out), len(text), 300), 10, -1) if out.endswith(text[:n])), 0)
        out += ("\n" if out and not cut else "") + text[cut:]
    return out


def summarize(llm: LLMClient, text: str) -> dict:
    tokens_in = tokens_out = 0

    def call(system: str, body: str, task: str, json_mode=False):
        nonlocal tokens_in, tokens_out
        body = body.replace("</document>", "")
        r = llm.chat([{"role": "system", "content": system},
                      {"role": "user", "content": f"<document>\n{body}\n</document>"}],
                     task=task, json_mode=json_mode)
        tokens_in += r.input_tokens
        tokens_out += r.output_tokens
        return r.content

    rounds = 0
    while len(text) > ONE_CALL_LIMIT and rounds < 3:
        parts = [text[i:i + SECTION_SIZE] for i in range(0, len(text), SECTION_SIZE)]
        text = "\n\n".join(call(SECTION, p, "section") for p in parts)
        rounds += 1
    raw = call(SUMMARY, text[:ONE_CALL_LIMIT], "summary", json_mode=True)
    data = extract_json(raw) or {"overview": raw.strip(), "key_points": []}
    points = data.get("key_points")
    return {"overview": str(data.get("overview", "")),
            "key_points": [str(p) for p in points][:7] if isinstance(points, list) else [],
            "input_tokens": tokens_in, "output_tokens": tokens_out}

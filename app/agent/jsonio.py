from __future__ import annotations

import json


def extract_json(text: str) -> dict | None:
    """Models often wrap JSON in prose or code fences; take the first object that parses."""
    decoder = json.JSONDecoder()
    start = text.find("{")
    while start != -1:
        try:
            value, _ = decoder.raw_decode(text[start:])
            if isinstance(value, dict):
                return value
        except ValueError:
            pass
        start = text.find("{", start + 1)
    return None

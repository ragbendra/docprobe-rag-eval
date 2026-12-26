"""All settings come from the environment, so one bot "version" is just one set of variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: str = ".env") -> None:
    """Tiny .env reader; real environment variables win."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


@dataclass
class Settings:
    llm_mode: str = field(default_factory=lambda: _env("LLM_MODE", "fake"))
    llm_base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", ""))
    llm_api_key: str = field(default_factory=lambda: _env("LLM_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL", ""))
    judge_model: str = field(default_factory=lambda: _env("JUDGE_MODEL", ""))
    llm_timeout: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT", "30")))
    llm_retries: int = field(default_factory=lambda: int(_env("LLM_RETRIES", "3")))
    price_input_per_m: float = field(default_factory=lambda: float(_env("PRICE_INPUT_PER_M", "0")))
    price_output_per_m: float = field(default_factory=lambda: float(_env("PRICE_OUTPUT_PER_M", "0")))
    embedder: str = field(default_factory=lambda: _env("EMBEDDER", "hash"))
    embed_model: str = field(default_factory=lambda: _env("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"))
    retrieval_mode: str = field(default_factory=lambda: _env("RETRIEVAL_MODE", "vector"))
    prompt_version: str = field(default_factory=lambda: _env("PROMPT_VERSION", "v1"))
    chunk_size: int = field(default_factory=lambda: int(_env("CHUNK_SIZE", "800")))
    chunk_overlap: int = field(default_factory=lambda: int(_env("CHUNK_OVERLAP", "120")))
    data_dir: str = field(default_factory=lambda: _env("DATA_DIR", "data"))
    seed_demo: bool = field(default_factory=lambda: _env("SEED_DEMO", "false").lower() == "true")
    demo_mode: bool = field(default_factory=lambda: _env("DEMO_MODE", "false").lower() == "true")
    demo_per_minute: int = field(default_factory=lambda: int(_env("DEMO_PER_MINUTE", "10")))
    demo_per_day: int = field(default_factory=lambda: int(_env("DEMO_PER_DAY", "200")))
    top_k: int = 5
    max_tool_calls: int = 4
    max_upload_bytes: int = 10 * 1024 * 1024
    max_question_chars: int = 2000

    @property
    def model_name(self) -> str:
        return "offline-stand-in" if self.llm_mode == "fake" else self.llm_model

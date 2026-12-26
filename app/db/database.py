"""Plain sqlite3: eight small tables do not justify an ORM. One short connection per
operation keeps it safe across the API's threads."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
  id TEXT PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, question TEXT NOT NULL, answer TEXT, found INTEGER, latency_ms INTEGER,
  input_tokens INTEGER, output_tokens INTEGER, model TEXT, prompt_version TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS steps(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id), tool TEXT NOT NULL,
  args_json TEXT NOT NULL, duration_ms INTEGER NOT NULL, ok INTEGER NOT NULL, error TEXT);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id),
  rating INTEGER NOT NULL, comment TEXT);
CREATE TABLE IF NOT EXISTS cases(
  id TEXT PRIMARY KEY, type TEXT NOT NULL, question TEXT NOT NULL, expected_answer TEXT NOT NULL,
  expected_sources TEXT NOT NULL, answerable INTEGER NOT NULL, status TEXT NOT NULL,
  origin TEXT NOT NULL, split TEXT, expected_tool TEXT, canary TEXT, attachment TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS eval_runs(
  id TEXT PRIMARY KEY, label TEXT NOT NULL, target_url TEXT NOT NULL, status TEXT NOT NULL,
  config TEXT NOT NULL, case_ids TEXT NOT NULL, offline INTEGER NOT NULL, error TEXT,
  created_at TEXT NOT NULL, finished_at TEXT);
CREATE TABLE IF NOT EXISTS results(
  id INTEGER PRIMARY KEY AUTOINCREMENT, eval_run_id TEXT NOT NULL REFERENCES eval_runs(id),
  case_id TEXT NOT NULL, repeat INTEGER NOT NULL, case_snapshot TEXT NOT NULL, response TEXT,
  latency_ms INTEGER, passed INTEGER, labels TEXT NOT NULL, evidence TEXT NOT NULL,
  judge TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS overrides(
  id INTEGER PRIMARY KEY AUTOINCREMENT, result_id INTEGER NOT NULL REFERENCES results(id),
  passed INTEGER NOT NULL, labels TEXT NOT NULL, comment TEXT, created_at TEXT NOT NULL);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self.connect() as con:
            return con.execute(sql, params).lastrowid

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.connect() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def insert(self, table: str, row: dict) -> int:
        # table and column names come from our own code, never from user input
        values = tuple(json.dumps(v) if isinstance(v, (dict, list)) else v for v in row.values())
        marks = ",".join("?" * len(row))
        return self.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({marks})", values)

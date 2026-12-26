from __future__ import annotations

import hashlib
import sqlite3
import threading
import uuid
from pathlib import PurePath

from app.config import Settings
from app.db.database import Database, now
from app.ingest.chunk import chunk_pages
from app.ingest.clean import clean
from app.ingest.parse import IngestError, parse
from app.retrieval.store import Store


class DuplicateError(IngestError):
    pass


class Documents:
    def __init__(self, settings: Settings, db: Database, store: Store):
        self.s, self.db, self.store = settings, db, store
        self.lock = threading.Lock()

    def ingest(self, filename: str, data: bytes) -> dict:
        filename = PurePath(filename.replace("\\", "/")).name[:200]
        if len(data) > self.s.max_upload_bytes:
            raise IngestError("The file is larger than 10 MB.")
        digest = hashlib.sha256(data).hexdigest()
        with self.lock:
            existing = self.db.one("SELECT filename FROM documents WHERE sha256=?", (digest,))
            if existing:
                raise DuplicateError(f"This file was already uploaded as {existing['filename']}.")
            if self.db.one("SELECT 1 FROM documents WHERE filename=?", (filename,)):
                raise DuplicateError(f"A different file named {filename} already exists. Delete it or rename yours.")
            doc_id = uuid.uuid4().hex[:12]
            chunks = chunk_pages(doc_id, filename, clean(parse(filename, data)),
                                 self.s.chunk_size, self.s.chunk_overlap)
            if not chunks:
                raise IngestError("The file contains no text after cleaning.")
            self.store.add(chunks)
            try:
                self.db.insert("documents", {"id": doc_id, "filename": filename, "sha256": digest,
                                             "status": "ready", "created_at": now()})
            except sqlite3.Error:
                self.store.delete(doc_id)
                raise
        return {"id": doc_id, "filename": filename, "status": "ready", "chunks": len(chunks)}

    def list(self) -> list[dict]:
        rows = self.db.all("SELECT id, filename, status, created_at FROM documents ORDER BY filename")
        for row in rows:
            row["chunks"] = len(self.store.document_chunks(row["id"]))
        return rows

    def delete(self, doc_id: str) -> bool:
        with self.lock:
            if not self.db.one("SELECT 1 FROM documents WHERE id=?", (doc_id,)):
                return False
            self.store.delete(doc_id)
            self.db.execute("DELETE FROM documents WHERE id=?", (doc_id,))
            return True

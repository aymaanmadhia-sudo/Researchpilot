"""Database and Storage abstraction for ResearchPilot.

Uses local SQLite + local disk storage for the hackathon MVP when SUPABASE_URL
is not configured, and optionally connects to Supabase PostgreSQL + Storage
when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are provided.
All records and storage objects are strictly scoped to owner_id.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from backend.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalDatabase:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS researcher_profiles (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    education_level TEXT NOT NULL,
                    academic_background TEXT NOT NULL,
                    programming_skills TEXT NOT NULL,
                    math_knowledge TEXT NOT NULL,
                    ml_knowledge TEXT NOT NULL,
                    research_interests TEXT NOT NULL,
                    weekly_hours INTEGER NOT NULL,
                    gpu_resources TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS papers (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    external_id TEXT,
                    doi TEXT,
                    title TEXT NOT NULL,
                    abstract TEXT,
                    authors TEXT NOT NULL,
                    publication_year INTEGER,
                    venue TEXT,
                    pdf_url TEXT,
                    storage_path TEXT,
                    is_open_access INTEGER NOT NULL DEFAULT 0,
                    processing_status TEXT NOT NULL DEFAULT 'pending',
                    processing_stage TEXT,
                    processing_error TEXT,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    ocr_pages_count INTEGER NOT NULL DEFAULT 0,
                    sections TEXT NOT NULL DEFAULT '[]',
                    extracted_info TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_papers_owner ON papers(owner_id);

                CREATE TABLE IF NOT EXISTS paper_chunks (
                    id TEXT PRIMARY KEY,
                    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
                    owner_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    page_number INTEGER NOT NULL,
                    section_name TEXT NOT NULL,
                    text TEXT NOT NULL,
                    token_count INTEGER NOT NULL DEFAULT 0,
                    faiss_vector_id INTEGER,
                    scibert_role TEXT,
                    entities TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_paper ON paper_chunks(paper_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_owner ON paper_chunks(owner_id);

                CREATE TABLE IF NOT EXISTS analysis_reports (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    report_type TEXT NOT NULL,
                    paper_ids TEXT NOT NULL,
                    input_payload TEXT NOT NULL,
                    result_payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # --- Profiles ---
    def upsert_profile(self, owner_id: str, data: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        existing = self.get_profile(owner_id)
        profile_id = existing["id"] if existing else str(uuid.uuid4())
        created_at = existing["created_at"] if existing else now

        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO researcher_profiles (
                    id, owner_id, full_name, education_level, academic_background,
                    programming_skills, math_knowledge, ml_knowledge, research_interests,
                    weekly_hours, gpu_resources, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(owner_id) DO UPDATE SET
                    full_name=excluded.full_name,
                    education_level=excluded.education_level,
                    academic_background=excluded.academic_background,
                    programming_skills=excluded.programming_skills,
                    math_knowledge=excluded.math_knowledge,
                    ml_knowledge=excluded.ml_knowledge,
                    research_interests=excluded.research_interests,
                    weekly_hours=excluded.weekly_hours,
                    gpu_resources=excluded.gpu_resources,
                    updated_at=excluded.updated_at
                """,
                (
                    profile_id,
                    owner_id,
                    data["full_name"],
                    data["education_level"],
                    data["academic_background"],
                    json.dumps(data["programming_skills"]),
                    data["math_knowledge"],
                    data["ml_knowledge"],
                    json.dumps(data["research_interests"]),
                    int(data["weekly_hours"]),
                    data["gpu_resources"],
                    created_at,
                    now,
                ),
            )
        return self.get_profile(owner_id)  # type: ignore[return-value]

    def get_profile(self, owner_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM researcher_profiles WHERE owner_id = ?", (owner_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["programming_skills"] = json.loads(d["programming_skills"])
        d["research_interests"] = json.loads(d["research_interests"])
        return d

    # --- Papers ---
    def create_paper(self, owner_id: str, data: dict[str, Any]) -> dict[str, Any]:
        paper_id = data.get("id") or str(uuid.uuid4())
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO papers (
                    id, owner_id, source, external_id, doi, title, abstract, authors,
                    publication_year, venue, pdf_url, storage_path, is_open_access,
                    processing_status, processing_stage, processing_error,
                    page_count, ocr_pages_count, sections, extracted_info,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    paper_id,
                    owner_id,
                    data["source"],
                    data.get("external_id"),
                    data.get("doi"),
                    data["title"],
                    data.get("abstract"),
                    json.dumps(data.get("authors", [])),
                    data.get("publication_year"),
                    data.get("venue"),
                    data.get("pdf_url"),
                    data.get("storage_path"),
                    1 if data.get("is_open_access") else 0,
                    data.get("processing_status", "queued"),
                    data.get("processing_stage", "queued"),
                    data.get("processing_error"),
                    int(data.get("page_count", 0)),
                    int(data.get("ocr_pages_count", 0)),
                    json.dumps(data.get("sections", [])),
                    json.dumps(data.get("extracted_info", {})),
                    now,
                    now,
                ),
            )
        return self.get_paper(paper_id, owner_id)  # type: ignore[return-value]

    def _deserialize_paper(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["authors"] = json.loads(d["authors"] or "[]")
        d["is_open_access"] = bool(d["is_open_access"])
        d["sections"] = json.loads(d["sections"] or "[]")
        d["extracted_info"] = json.loads(d["extracted_info"] or "{}")
        return d

    def get_paper(self, paper_id: str, owner_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM papers WHERE id = ? AND owner_id = ?", (paper_id, owner_id)
            ).fetchone()
        return self._deserialize_paper(row) if row else None

    def list_papers(self, owner_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM papers WHERE owner_id = ? ORDER BY created_at DESC",
                (owner_id,),
            ).fetchall()
        return [self._deserialize_paper(r) for r in rows]

    def update_paper(self, paper_id: str, owner_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        if not updates:
            return self.get_paper(paper_id, owner_id)
        serialized: dict[str, Any] = {}
        for k, v in updates.items():
            if k in {"authors", "sections", "extracted_info"}:
                serialized[k] = json.dumps(v)
            elif k == "is_open_access":
                serialized[k] = 1 if v else 0
            else:
                serialized[k] = v
        serialized["updated_at"] = utc_now()

        assignments = ", ".join(f"{col} = ?" for col in serialized.keys())
        values = list(serialized.values()) + [paper_id, owner_id]
        with self.connect() as conn:
            conn.execute(
                f"UPDATE papers SET {assignments} WHERE id = ? AND owner_id = ?",
                values,
            )
        return self.get_paper(paper_id, owner_id)

    def delete_paper(self, paper_id: str, owner_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM papers WHERE id = ? AND owner_id = ?", (paper_id, owner_id)
            )
            return cur.rowcount > 0

    # --- Chunks ---
    def replace_paper_chunks(
        self, paper_id: str, owner_id: str, chunks: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                "DELETE FROM paper_chunks WHERE paper_id = ? AND owner_id = ?",
                (paper_id, owner_id),
            )
            for idx, ch in enumerate(chunks):
                chunk_id = ch.get("id") or str(uuid.uuid4())
                ch["id"] = chunk_id
                conn.execute(
                    """
                    INSERT INTO paper_chunks (
                        id, paper_id, owner_id, chunk_index, page_number,
                        section_name, text, token_count, faiss_vector_id,
                        scibert_role, entities, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk_id,
                        paper_id,
                        owner_id,
                        idx,
                        int(ch["page_number"]),
                        ch.get("section_name", "Body"),
                        ch["text"],
                        int(ch.get("token_count", len(ch["text"].split()))),
                        ch.get("faiss_vector_id"),
                        ch.get("scibert_role"),
                        json.dumps(ch.get("entities", [])),
                        now,
                    ),
                )
        return self.get_paper_chunks(paper_id, owner_id)

    def get_paper_chunks(self, paper_id: str, owner_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM paper_chunks WHERE paper_id = ? AND owner_id = ? ORDER BY chunk_index ASC",
                (paper_id, owner_id),
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["entities"] = json.loads(d["entities"] or "[]")
            result.append(d)
        return result

    def get_chunks_for_papers(self, paper_ids: list[str], owner_id: str) -> list[dict[str, Any]]:
        if not paper_ids:
            return []
        placeholders = ",".join("?" for _ in paper_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM paper_chunks WHERE owner_id = ? AND paper_id IN ({placeholders}) ORDER BY paper_id, chunk_index ASC",
                [owner_id, *paper_ids],
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["entities"] = json.loads(d["entities"] or "[]")
            result.append(d)
        return result

    def get_chunk_count(self, paper_id: str, owner_id: str) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM paper_chunks WHERE paper_id = ? AND owner_id = ?",
                (paper_id, owner_id),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    # --- Reports ---
    def save_report(
        self, owner_id: str, report_type: str, paper_ids: list[str], input_payload: dict[str, Any], result_payload: dict[str, Any]
    ) -> str:
        report_id = str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO analysis_reports (id, owner_id, report_type, paper_ids, input_payload, result_payload, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    owner_id,
                    report_type,
                    json.dumps(paper_ids),
                    json.dumps(input_payload),
                    json.dumps(result_payload),
                    utc_now(),
                ),
            )
        return report_id

    def list_reports(self, owner_id: str, limit: int = 10) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM analysis_reports WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?",
                (owner_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["paper_ids"] = json.loads(d["paper_ids"])
            d["input_payload"] = json.loads(d["input_payload"])
            d["result_payload"] = json.loads(d["result_payload"])
            out.append(d)
        return out


class StorageManager:
    """Owner-isolated PDF storage (local disk MVP + optional Supabase Storage mirror)."""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir

    def save_pdf(self, owner_id: str, paper_id: str, pdf_bytes: bytes) -> str:
        safe_owner = "".join(c for c in owner_id if c.isalnum() or c in "-_") or "default"
        rel_path = f"{safe_owner}/{paper_id}.pdf"
        full_path = self.root_dir / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(pdf_bytes)

        # Optional Supabase Storage upload when configured
        if settings.supabase_url and settings.supabase_service_role_key:
            try:
                from supabase import create_client

                client = create_client(settings.supabase_url, settings.supabase_service_role_key)
                client.storage.from_(settings.supabase_storage_bucket).upload(
                    rel_path, pdf_bytes, {"content-type": "application/pdf", "upsert": "true"}
                )
            except Exception:
                # Keep local copy authoritative for MVP resilience
                pass

        return rel_path

    def get_pdf_path(self, storage_path: str) -> Path:
        return self.root_dir / storage_path

    def delete_pdf(self, storage_path: Optional[str]) -> None:
        if not storage_path:
            return
        full_path = self.root_dir / storage_path
        if full_path.exists():
            full_path.unlink()


db = LocalDatabase(settings.sqlite_path)
storage = StorageManager(settings.storage_dir)

"""Document indexing, removal and incremental reindex."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from config import WORKSPACE_ROOT
from core.docs.parsing import read_md, get_title, extract_dates
from core.docs.parsing import _extract_tags_from_text, _extract_status_from_text
from core.index.constants import EMBED_BATCH_SIZE
from core.index.corpus import _content_hash, _source_type_for, collect_rag_files
from core.index.embedding import _serialize_f32
from core.index.constants import logger
from core.index.corpus import _extract_project, _extract_work_id, _infer_doc_type


COMMIT_EVERY = 25


class IndexerMixin:
    """IndexerMixin."""

    def _document_metadata(self, rel_path: str, md_text: str) -> dict:
        dates = extract_dates(md_text)
        return {
            "path": rel_path,
            "title": get_title(md_text, Path(rel_path).stem.replace("-", " ").title()),
            "work_id": _extract_work_id(md_text),
            "doc_type": _infer_doc_type(rel_path),
            "source_type": _source_type_for(rel_path),
            "project": _extract_project(md_text),
            "status": _extract_status_from_text(md_text),
            "tags": _extract_tags_from_text(md_text),
            "updated": dates.get("updated") or dates.get("created"),
        }

    def _delete_document(self, rel_path: str) -> int:
        """Delete all chunks for a path. Returns the number of chunk rows removed.

        The returned count feeds the VACUUM cadence: vec0 and FTS5 deletes leave
        tombstones that do not shrink the file, so accumulated deletions are the
        signal for when a full-file VACUUM is worth its cost.
        """
        db = self.db
        rows = db.execute("SELECT id FROM chunks WHERE path = ?", (rel_path,)).fetchall()
        for (chunk_id,) in rows:
            db.execute("DELETE FROM vec_chunks WHERE rowid = ?", (chunk_id,))
            db.execute("DELETE FROM fts_chunks WHERE rowid = ?", (chunk_id,))
        db.execute("DELETE FROM chunks WHERE path = ?", (rel_path,))
        self._deletes_since_vacuum += len(rows)
        self._rows_since_compact += len(rows)
        return len(rows)

    def index_document(self, rel_path: str, commit: bool = True, force: bool = False) -> int:
        """Index (or re-index) a single document. Returns chunks written.

        Unchanged content is skipped unless force=True. The file watcher fires
        on events that do not change content - on Windows, watchdog subscribes
        to last-access updates, so merely reading a file reports it as
        modified - and re-embedding on each of those turns any bulk read of the
        corpus into a full re-embed of it.
        """
        full_path = WORKSPACE_ROOT / rel_path
        if not full_path.exists():
            self.remove_document(rel_path)
            return 0

        try:
            md_text = read_md(full_path)
        except (OSError, UnicodeDecodeError):
            logger.warning("unreadable file skipped: %s", rel_path)
            return 0

        if not force:
            stored = self.db.execute(
                "SELECT content_hash FROM doc_hashes WHERE path = ?", (rel_path,)
            ).fetchone()
            if stored is not None and stored[0] == _content_hash(md_text):
                return 0

        meta = self._document_metadata(rel_path, md_text)
        pieces = self.chunk_document(md_text)
        if not pieces:
            with self._write_txn(commit):
                self._delete_document(rel_path)
            if commit:
                self._maybe_compact()
            return 0

        embed_texts = [
            self._build_embed_text(meta["title"], section, body, meta["work_id"])
            for section, body in pieces
        ]
        vectors = list(self.model.embed(embed_texts, batch_size=EMBED_BATCH_SIZE))

        with self._write_txn(commit) as db:
            self._delete_document(rel_path)

            tags_json = json.dumps(meta["tags"])
            for (section, body), embed_text, vector in zip(pieces, embed_texts, vectors):
                cur = db.execute(
                    """
                    INSERT INTO chunks (
                        path, title, section, content, doc_type,
                        source_type, project, status, tags, updated, token_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rel_path,
                        meta["title"],
                        section,
                        body,
                        meta["doc_type"],
                        meta["source_type"],
                        meta["project"],
                        meta["status"],
                        tags_json,
                        meta["updated"],
                        self.count_tokens(embed_text),
                    ),
                )
                chunk_id = cur.lastrowid
                db.execute(
                    "INSERT INTO vec_chunks(rowid, embedding) VALUES (?, ?)",
                    (chunk_id, _serialize_f32(vector)),
                )
                # Title (with work item ID) and section get their own weighted
                # columns so identifier and heading lookups resolve on the
                # keyword arm.
                fts_title = " ".join(p for p in (meta["work_id"], meta["title"]) if p)
                db.execute(
                    "INSERT INTO fts_chunks(rowid, title, section, content) "
                    "VALUES (?, ?, ?, ?)",
                    (chunk_id, fts_title, section or "", body),
                )

            db.execute(
                """
                INSERT INTO doc_hashes (path, content_hash, indexed_at)
                VALUES (?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    content_hash = excluded.content_hash,
                    indexed_at = excluded.indexed_at
                """,
                (rel_path, _content_hash(md_text), datetime.now().strftime("%Y-%m-%dT%H:%M")),
            )
            self._rows_since_compact += len(pieces)
        if commit:
            self._maybe_compact()
        return len(pieces)

    def remove_document(self, rel_path: str):
        with self._write_txn() as db:
            self._delete_document(rel_path)
            db.execute("DELETE FROM doc_hashes WHERE path = ?", (rel_path,))
        self._maybe_compact()

    def reindex_changed(self, force: bool = False) -> dict:
        """Index new/changed documents and drop deleted ones.

        Content-hash comparison keeps unchanged documents from being re-embedded.
        """
        with self._lock:
            if self._indexing:
                return {"status": "already_running"}
            self._indexing = True

        try:
            db = self.db
            known = {
                path: h
                for path, h in db.execute("SELECT path, content_hash FROM doc_hashes")
            }
            on_disk = collect_rag_files()

            indexed = skipped = removed = chunks_written = 0

            # Determine the work set first so progress can be reported. Embedding
            # runs at roughly 6-9 chunks/s on CPU, so a cold build over the full
            # corpus takes minutes - silence would look like a hang.
            to_index: list[str] = []
            for rel_path in on_disk:
                full = WORKSPACE_ROOT / rel_path
                try:
                    md_text = read_md(full)
                except (OSError, UnicodeDecodeError):
                    logger.warning("unreadable file skipped: %s", rel_path)
                    continue
                if not force and known.get(rel_path) == _content_hash(md_text):
                    skipped += 1
                else:
                    to_index.append(rel_path)

            if to_index:
                logger.info(
                    "indexing %d document(s) (%d unchanged)",
                    len(to_index),
                    skipped,
                )

            report_every = max(1, len(to_index) // 10)
            for position, rel_path in enumerate(to_index, start=1):
                chunks_written += self.index_document(rel_path, commit=False, force=True)
                indexed += 1
                if position % COMMIT_EVERY == 0 and self.db.in_transaction:
                    self.db.commit()  # keep progress if the process stops mid-build
                if position % report_every == 0 or position == len(to_index):
                    logger.info(
                        "%d/%d documents, %d chunks",
                        position,
                        len(to_index),
                        chunks_written,
                    )

            with self._write_txn() as db:
                for stale in set(known) - set(on_disk):
                    self._delete_document(stale)
                    db.execute("DELETE FROM doc_hashes WHERE path = ?", (stale,))
                    removed += 1

            # Reclaim space proportional to what just changed. Gated on actual
            # churn so a no-op reindex does no maintenance work; the VACUUM
            # inside is itself cadenced on accumulated deletions.
            if indexed + removed > 0:
                try:
                    self._compact(churn_rows=indexed + removed)
                except sqlite3.Error as exc:
                    logger.warning("compaction after reindex failed: %s", exc)

            result = {
                "status": "ok",
                "documents_indexed": indexed,
                "documents_skipped": skipped,
                "documents_removed": removed,
                "chunks_written": chunks_written,
                "total_chunks": self.chunk_count(),
            }
            logger.info(
                "reindex complete - %d indexed, %d skipped, %d removed, %d chunks",
                indexed,
                skipped,
                removed,
                result["total_chunks"],
            )
            return result
        finally:
            with self._lock:
                self._indexing = False

    def chunk_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def is_empty(self) -> bool:
        return self.chunk_count() == 0

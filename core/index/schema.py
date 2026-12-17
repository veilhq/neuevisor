"""SQLite connection, schema, metadata and write transactions."""

import sqlite3
from contextlib import contextmanager
from core.index.constants import EMBEDDING_DIM, SCHEMA_VERSION
from core.index.constants import logger


class SchemaMixin:
    """SchemaMixin."""

    @property
    def db(self) -> sqlite3.Connection:
        if self._db is None:
            try:
                self._open()
            except sqlite3.DatabaseError as exc:
                if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
                    raise
                self._discard_corrupt(exc)
                self._open()
        return self._db

    def _open(self):
        """Open the database, load sqlite-vec, set WAL and make sure the schema exists."""
        import sqlite_vec

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(self.db_path), check_same_thread=False)
        try:
            db.enable_load_extension(True)
            sqlite_vec.load(db)
            db.enable_load_extension(False)
            # busy_timeout first so schema setup waits for another process.
            db.execute("PRAGMA busy_timeout=5000")
            # WAL lets readers run beside one writer; switch only when needed
            # because changing the journal mode takes an exclusive lock.
            mode = db.execute("PRAGMA journal_mode").fetchone()[0]
            if mode.lower() != "wal":
                db.execute("PRAGMA journal_mode=WAL")
            self._db = db
            self._init_schema()
            self._deletes_since_vacuum = self._read_meta_int("deletes_since_vacuum", 0)
        except BaseException:
            self._db = None
            db.close()
            raise

    def _discard_corrupt(self, exc):
        """Delete an unreadable index file and its WAL and shm; it is rebuilt from the documents."""
        logger.warning("index database unreadable (%s); recreating", exc)
        for suffix in ("", "-wal", "-shm"):
            path = self.db_path.with_name(self.db_path.name + suffix)
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    def _init_schema(self):
        db = self._db
        db.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS chunks (
                id           INTEGER PRIMARY KEY,
                path         TEXT NOT NULL,
                title        TEXT,
                section      TEXT,
                content      TEXT NOT NULL,
                doc_type     TEXT,
                source_type  TEXT,
                project      TEXT,
                status       TEXT,
                tags         TEXT,
                updated      TEXT,
                token_count  INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_chunks_path ON chunks(path);
            CREATE INDEX IF NOT EXISTS idx_chunks_doc_type ON chunks(doc_type);

            CREATE TABLE IF NOT EXISTS doc_hashes (
                path          TEXT PRIMARY KEY,
                content_hash  TEXT NOT NULL,
                indexed_at    TEXT
            );

            -- Small key/value store for maintenance state that must survive a
            -- process restart - currently the running count of row deletions
            -- since the last VACUUM, which drives the compaction cadence.
            CREATE TABLE IF NOT EXISTS rag_meta (
                key    TEXT PRIMARY KEY,
                value  TEXT
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(
                embedding float[{EMBEDDING_DIM}] distance_metric=cosine
            );

            """
        )
        db.commit()
        self._migrate_fts()
        self._repair_orphans()

    def _migrate_fts(self):
        """Create the FTS table, rebuilding it first when the schema version moved.

        A rebuild drops the keyword index and clears doc_hashes, so the next
        reindex_changed re-embeds and re-indexes every document under the new
        layout. A brand-new database just records the version.
        """
        db = self._db
        stored = self._read_meta_int("schema_version", 0)
        if stored != SCHEMA_VERSION:
            db.execute("BEGIN IMMEDIATE")
            # Re-check under the write lock: another process may have rebuilt
            # while this one waited, and a second rebuild would wipe its work.
            if self._read_meta_int("schema_version", 0) != SCHEMA_VERSION:
                existing = db.execute("SELECT COUNT(*) FROM doc_hashes").fetchone()[0]
                logger.info(
                    "schema version %s -> %s (rebuilding fts, %d docs)",
                    stored, SCHEMA_VERSION, existing,
                )
                db.execute("DROP TABLE IF EXISTS fts_chunks")
                db.execute("DELETE FROM doc_hashes")
                self._write_meta("schema_version", SCHEMA_VERSION)
            db.commit()
        db.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS fts_chunks USING fts5("
            "title, section, content, tokenize='porter unicode61')"
        )
        db.commit()
        self._check_model_id()

    def _check_model_id(self):
        """Wipe every indexed row when the stored embedding model differs from this one."""
        db = self._db
        stored = self._read_meta_str("model_id")
        if stored is not None and stored != self.model_name:
            logger.info("embedding model %s -> %s (rebuilding index)", stored, self.model_name)
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM chunks")
            db.execute("DELETE FROM doc_hashes")
            db.execute("DELETE FROM fts_chunks")
            for (rid,) in db.execute("SELECT rowid FROM vec_chunks").fetchall():
                db.execute("DELETE FROM vec_chunks WHERE rowid = ?", (rid,))
            db.commit()
        if stored != self.model_name:
            self._write_meta("model_id", self.model_name)
            db.commit()

    def _repair_orphans(self):
        """Remove vec_chunks/fts_chunks rows whose rowid has no matching chunks row.

        This state can occur if a prior crash left partial writes uncommitted
        (or committed the chunks INSERT but crashed before vec_chunks INSERT,
        leaving the inverse inconsistency on the next attempt).
        """
        db = self._db
        # vec0 doesn't support subquery-based DELETE, so fetch orphan IDs first.
        orphans = db.execute(
            "SELECT v.rowid FROM vec_chunks v "
            "WHERE v.rowid NOT IN (SELECT id FROM chunks)"
        ).fetchall()
        if orphans:
            logger.info("repairing %d orphan vec_chunks rows", len(orphans))
            for (rid,) in orphans:
                db.execute("DELETE FROM vec_chunks WHERE rowid = ?", (rid,))
            db.commit()

        fts_orphans = db.execute(
            "SELECT rowid FROM fts_chunks "
            "WHERE rowid NOT IN (SELECT id FROM chunks)"
        ).fetchall()
        if fts_orphans:
            logger.info("repairing %d orphan fts_chunks rows", len(fts_orphans))
            for (rid,) in fts_orphans:
                db.execute("DELETE FROM fts_chunks WHERE rowid = ?", (rid,))
            db.commit()

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None

    @contextmanager
    def _write_txn(self, commit: bool = True, begin: bool = True):
        """Run a write section atomically under SQLite's write lock.

        The MCP service and the desktop app each hold a connection to this
        database and both index every save, so two writers routinely touch the
        same document. BEGIN IMMEDIATE takes the write lock before the section
        reads anything: without it, the chunk ids read by _delete_document can
        go stale under the other writer, the delete misses a row, and the next
        INSERT reuses that rowid and fails on the vec0 primary key.

        Any exception rolls back. A transaction left open after a failure keeps
        holding the write lock - every other connection then fails with
        "database is locked" - and pins the WAL so checkpoints cannot truncate
        it. With commit=False the caller commits (batched writes), but a failure
        still rolls back rather than leaving the transaction open. begin=False
        is for maintenance that manages its own transactions (VACUUM cannot run
        inside one) but still needs the lock and the rollback guarantee.
        """
        with self._write_lock:
            db = self.db
            if begin and not db.in_transaction:
                db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                if db.in_transaction:
                    db.rollback()
                raise
            if commit:
                db.commit()

    def _read_meta_int(self, key: str, default: int) -> int:
        """Read an integer value from rag_meta, falling back to default."""
        row = self._db.execute(
            "SELECT value FROM rag_meta WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return default
        try:
            return int(row[0])
        except (TypeError, ValueError):
            return default

    def _read_meta_str(self, key: str):
        """Read a text value from rag_meta, or None when absent."""
        row = self._db.execute("SELECT value FROM rag_meta WHERE key = ?", (key,)).fetchone()
        return None if row is None else row[0]

    def _write_meta(self, key: str, value) -> None:
        """Upsert a value into rag_meta (stored as text)."""
        self._db.execute(
            """
            INSERT INTO rag_meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, str(value)),
        )

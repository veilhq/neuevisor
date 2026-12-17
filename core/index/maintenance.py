"""Index compaction."""

import sqlite3
from core.index.constants import COMPACT_ROW_THRESHOLD, VACUUM_DELETE_THRESHOLD
from core.index.constants import logger


class MaintenanceMixin:
    """MaintenanceMixin."""

    def _compact(self, churn_rows: int) -> dict:
        """Reclaim index and file space after a reindex that changed rows.

        Three operations with very different costs, so they run on different
        cadences:

        - FTS5 'optimize' merges the full-text index segments left behind by
          per-save delete+reinsert churn. Cost is proportional to the churn
          just written, so it runs on every changed reindex.
        - wal_checkpoint(TRUNCATE) folds the WAL back into the main database and
          truncates it, keeping the -wal file from growing without bound. Also
          cheap and run every changed reindex. In WAL mode this MUST come after
          VACUUM (not before): VACUUM writes the entire rebuilt database into
          the WAL, so without a trailing TRUNCATE checkpoint the bloat simply
          moves from the db file to the WAL for no net reclaim.
        - VACUUM is a full-file rewrite that actually releases tombstoned pages
          from vec0/FTS5 deletes. Expensive, so it is gated on accumulated
          deletions crossing VACUUM_DELETE_THRESHOLD rather than running every
          time.

        VACUUM cannot run inside a transaction, so each DML step is committed
        before it is issued.
        """
        db = self.db
        did_vacuum = False
        with self._write_txn(commit=False, begin=False):
            # Each DML step takes the write lock up front (BEGIN IMMEDIATE). In
            # a deferred transaction the statement reads first and upgrades to
            # a write later; if the other process committed in between, SQLite
            # fails immediately with "database is locked" instead of waiting on
            # busy_timeout. The commits also close each transaction so VACUUM,
            # which cannot run inside one, is free to run.
            # FTS segment merge - cheap, proportional to churn.
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO fts_chunks(fts_chunks) VALUES('optimize')")
            db.commit()

            if self._deletes_since_vacuum >= VACUUM_DELETE_THRESHOLD:
                logger.info(
                    "VACUUM: %d deletions since last run (threshold %d)",
                    self._deletes_since_vacuum,
                    VACUUM_DELETE_THRESHOLD,
                )
                # Rebuilds the file in compacted form, writing the result into
                # the WAL.
                db.execute("VACUUM")
                self._deletes_since_vacuum = 0
                did_vacuum = True

            # Persist the running counter so the cadence survives restarts.
            db.execute("BEGIN IMMEDIATE")
            self._write_meta("deletes_since_vacuum", self._deletes_since_vacuum)
            db.commit()

            # Fold the WAL (including anything VACUUM just wrote) back into the
            # main file and truncate it. Must follow VACUUM to realize reclaim.
            # Returns (busy, wal_frames, checkpointed_frames). busy=1 means
            # another connection (e.g. the desktop app) held an open read
            # transaction, so the WAL could not be fully folded and truncated.
            # That is non-fatal - the next compaction retries - but it is logged
            # so a persistently blocked checkpoint is visible.
            busy, wal_frames, checkpointed = db.execute(
                "PRAGMA wal_checkpoint(TRUNCATE)"
            ).fetchone()
            # Reset only once every step succeeded, so a failed compaction is
            # retried on the next save rather than silently forgotten.
            self._rows_since_compact = 0

        if busy:
            logger.warning(
                "WAL checkpoint blocked by a concurrent reader - "
                "%d of %d frames checkpointed",
                checkpointed,
                wal_frames,
            )
        logger.info(
            "compaction done - churn=%d rows, vacuum=%s, deletes_since_vacuum=%d",
            churn_rows,
            did_vacuum,
            self._deletes_since_vacuum,
        )
        return {
            "vacuumed": did_vacuum,
            "checkpoint_busy": bool(busy),
            "deletes_since_vacuum": self._deletes_since_vacuum,
        }

    def _maybe_compact(self) -> dict | None:
        """Compact after a standalone save once enough rows have churned.

        Skipped while reindex_changed is running: it shares this connection,
        holds an uncommitted batch across documents, and compacts once at the
        end anyway - and VACUUM raises if statements are in flight. Failures are
        logged rather than raised so maintenance can never break a save; the
        counters are left intact, so the next save retries.
        """
        if self._indexing or self._rows_since_compact < COMPACT_ROW_THRESHOLD:
            return None
        try:
            return self._compact(churn_rows=self._rows_since_compact)
        except sqlite3.Error as exc:
            logger.warning("compaction after save failed: %s", exc)
            return None

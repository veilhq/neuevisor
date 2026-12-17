"""Index library: build, search, rebuild on version or model change, corrupt file, read-only view."""
import sqlite3
import sys
import unittest

from tests.support import bootstrap
from tests.support.fakes import FakeRAG

import config
from core.index import constants
from core.index.readonly import ReadOnlyIndex


WI = "WI" + "-"


def fresh(name: str, model_name: str = constants.MODEL_NAME) -> FakeRAG:
    return FakeRAG(db_path=bootstrap.TMP / "idx" / f"{name}.db", model_name=model_name)


class BuildAndSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rag = fresh("main")
        cls.report = cls.rag.reindex_changed()

    @classmethod
    def tearDownClass(cls):
        cls.rag.close()

    def test_builds_chunks(self):
        self.assertGreater(self.rag.chunk_count(), 10)
        self.assertGreater(self.rag.stats()["documents"], 10)

    def test_second_pass_skips_unchanged(self):
        again = self.rag.reindex_changed()
        self.assertEqual(again.get("indexed", 0), 0)

    def test_search_returns_hits(self):
        hits = self.rag.search("search", top_k=5)
        self.assertTrue(hits)
        self.assertEqual(len({h["path"] for h in hits}), len(hits))

    def test_filter_by_doc_type(self):
        hits = self.rag.search("search", top_k=5, doc_type="idea")
        self.assertTrue(all(h["doc_type"] == "idea" for h in hits))

    def test_exact_id_pins_first(self):
        hits = self.rag.search(WI + "1", top_k=3)
        self.assertEqual(hits[0]["matched_by"], "id")

    def test_remove_document(self):
        path = self.rag.search("search", top_k=1)[0]["path"]
        self.rag.remove_document(path)
        self.assertNotIn(path, {h["path"] for h in self.rag.search("search", top_k=20)})


class Rebuild(unittest.TestCase):
    def test_schema_version_mismatch_clears_hashes(self):
        rag = fresh("schema")
        rag.reindex_changed()
        with rag._write_txn():
            rag._write_meta("schema_version", 0)
        rag.close()
        again = fresh("schema")
        self.assertEqual(again.db.execute("SELECT COUNT(*) FROM doc_hashes").fetchone()[0], 0)
        self.assertEqual(again._read_meta_int("schema_version", 0), constants.SCHEMA_VERSION)
        again.reindex_changed()
        self.assertGreater(again.chunk_count(), 0)
        again.close()

    def test_model_change_wipes_index(self):
        rag = fresh("model", "model-a")
        rag.reindex_changed()
        self.assertGreater(rag.chunk_count(), 0)
        rag.close()
        other = fresh("model", "model-b")
        self.assertEqual(other.chunk_count(), 0)
        self.assertEqual(other.db.execute("SELECT COUNT(*) FROM vec_chunks").fetchone()[0], 0)
        self.assertEqual(other._read_meta_str("model_id"), "model-b")
        other.reindex_changed()
        self.assertGreater(other.chunk_count(), 0)
        other.close()

    def test_same_model_keeps_index(self):
        rag = fresh("keep", "model-a")
        rag.reindex_changed()
        count = rag.chunk_count()
        rag.close()
        again = fresh("keep", "model-a")
        self.assertEqual(again.chunk_count(), count)
        again.close()

    def test_corrupt_file_is_recreated(self):
        path = bootstrap.TMP / "idx" / "corrupt.db"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"this is not a sqlite database" * 200)
        rag = FakeRAG(db_path=path)
        self.assertEqual(rag.chunk_count(), 0)
        rag.reindex_changed()
        self.assertGreater(rag.chunk_count(), 0)
        rag.close()


class ReadOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rag = fresh("ro")
        cls.rag.reindex_changed()
        cls.ro = ReadOnlyIndex(cls.rag.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.ro.close()
        cls.rag.close()

    def test_keyword_search(self):
        hits = self.ro.search("search", top_k=5)
        self.assertTrue(hits)
        self.assertTrue(all(h["matched_by"] in ("keyword", "id") for h in hits))

    def test_exact_id(self):
        self.assertEqual(self.ro.search(WI + "1", top_k=3)[0]["matched_by"], "id")

    def test_cannot_write(self):
        with self.assertRaises(sqlite3.OperationalError):
            self.ro.db.execute("DELETE FROM chunks")

    def test_missing_file_is_empty(self):
        ro = ReadOnlyIndex(bootstrap.TMP / "idx" / "none.db")
        self.assertFalse(ro.available)
        self.assertEqual(ro.search("search"), [])

    def test_never_loads_the_model(self):
        self.assertNotIn("fastembed", sys.modules)
        self.assertNotIn("onnxruntime", sys.modules)


class Location(unittest.TestCase):
    def test_default_index_lives_in_data_dir(self):
        self.assertEqual(constants.DB_PATH, config.INDEX_DIR / "rag.db")
        self.assertTrue(config.INDEX_DIR.is_relative_to(bootstrap.DATA.resolve()))


if __name__ == "__main__":
    unittest.main()

"""A 10,000 document tree: catalog, validation and index search stay within budget."""
import os
import time

os.environ["NV_TEST_DOCS"] = "10000"

import unittest  # noqa: E402

from tests.support import bootstrap  # noqa: E402
from tests.support.fakes import FakeRAG  # noqa: E402

from core.docs.catalog import rebuild_index  # noqa: E402
from core.index.readonly import ReadOnlyIndex  # noqa: E402
from core.search.search import search_hyperspace  # noqa: E402
from core.validate.validation import validate_all  # noqa: E402

# search and keyword are the one-second standard; the others carry about 2x headroom over measured runs
# (catalog 3 to 7 s, validate 6 to 11 s, index 8 s with the fake model) on this machine.
BUDGET_SECONDS = {"catalog": 15, "search": 1, "validate": 25, "index": 60, "keyword": 1}
TIMES: dict[str, float] = {}


def timed(name, fn):
    start = time.perf_counter()
    out = fn()
    TIMES[name] = time.perf_counter() - start
    return out


class ScaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rag = FakeRAG(db_path=bootstrap.TMP / "scale.db")

    @classmethod
    def tearDownClass(cls):
        cls.rag.close()
        print("timings:", {k: round(v, 2) for k, v in TIMES.items()})

    def test_1_tree_size(self):
        count = sum(1 for _ in bootstrap.WORKSPACE.rglob("*.md"))
        self.assertGreaterEqual(count, 10000)

    def test_2_catalog_and_search(self):
        # First reads of freshly written files are slow under real-time virus scanning; warm them.
        timed("cold_read", lambda: [p.read_bytes() for p in bootstrap.WORKSPACE.rglob("*.md")])
        timed("catalog", rebuild_index)
        self.assertLess(TIMES["catalog"], BUDGET_SECONDS["catalog"])
        res = timed("search", lambda: search_hyperspace(query="search", limit=20))
        self.assertTrue(res)
        self.assertLess(TIMES["search"], BUDGET_SECONDS["search"])

    def test_3_validate_all(self):
        res = timed("validate", validate_all)
        self.assertGreaterEqual(res["total_documents"], 5000)
        self.assertLess(TIMES["validate"], BUDGET_SECONDS["validate"])

    def test_4_index_and_keyword_search(self):
        timed("index", self.rag.reindex_changed)
        self.assertLess(TIMES["index"], BUDGET_SECONDS["index"])
        self.assertGreater(self.rag.chunk_count(), 10000)
        ro = ReadOnlyIndex(self.rag.db_path)
        hits = timed("keyword", lambda: ro.search("authentication", top_k=10))
        ro.close()
        self.assertTrue(hits)
        self.assertLess(TIMES["keyword"], BUDGET_SECONDS["keyword"])


if __name__ == "__main__":
    unittest.main()

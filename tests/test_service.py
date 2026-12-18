"""Index service: Origin and Host checks, keyword path while loading, incremental reindex, rebuilds."""
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import unittest

from tests.support import bootstrap
from tests.support.fakes import FakeRAG

import config
from core.index import access, constants
from core.service import client
from core.service.app import IndexServer
from core.service.host import IndexHost

WI = "WI" + "-"


class GatedRAG(FakeRAG):
    """Fake engine whose model load waits for a test to release it."""

    gate = threading.Event()

    def _make_model(self):
        self.gate.wait(30)
        return super()._make_model()


def serve(name: str, rag_class=FakeRAG, model_name: str = constants.MODEL_NAME, **start):
    rag = rag_class(db_path=bootstrap.TMP / "svc" / f"{name}.db", model_name=model_name)
    host = IndexHost(rag)
    server = IndexServer(host, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    thread = host.start(**start)
    return server, host, thread


def stop(server, host):
    server.shutdown()
    server.server_close()
    host.close()


def raw(server, method="GET", path="/health", headers=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=20)
    conn.putrequest(method, path, skip_host=True)
    for key, value in {"Host": f"127.0.0.1:{server.port}", **(headers or {})}.items():
        if value is not None:
            conn.putheader(key, value)
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(len(data)))
    conn.endheaders(data)
    response = conn.getresponse()
    data = response.read()
    try:
        payload = json.loads(data or b"{}")
    except ValueError:
        payload = {"error": data.decode("utf-8", "replace")}
    conn.close()
    return response.status, payload


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.host, thread = serve("guard")
        thread.join(60)

    @classmethod
    def tearDownClass(cls):
        stop(cls.server, cls.host)

    def test_own_host_allowed(self):
        self.assertEqual(raw(self.server)[0], 200)
        self.assertEqual(raw(self.server, headers={"Host": f"localhost:{self.server.port}"})[0], 200)

    def test_foreign_host_rejected(self):
        for host in ("evil.example", f"evil.example:{self.server.port}", "127.0.0.1:9", "127.0.0.1", ""):
            status, body = raw(self.server, headers={"Host": host})
            self.assertEqual((status, body["error"]), (403, "host not allowed"), host)

    def test_missing_host_rejected(self):
        # The HTTP parser refuses a request with no Host before the guard sees it.
        self.assertIn(raw(self.server, headers={"Host": None})[0], (400, 403))

    def test_foreign_origin_rejected(self):
        for origin in ("http://evil.example", "http://127.0.0.1:9", "null", "https://127.0.0.1:%d" % self.server.port):
            status, body = raw(self.server, headers={"Origin": origin})
            self.assertEqual((status, body["error"]), (403, "origin not allowed"), origin)

    def test_own_origin_allowed(self):
        origin = f"http://127.0.0.1:{self.server.port}"
        self.assertEqual(raw(self.server, headers={"Origin": origin})[0], 200)

    def test_post_with_foreign_origin_does_no_work(self):
        before = self.host.last_reindex
        status, _ = raw(self.server, "POST", "/reindex", {"Origin": "http://evil.example"}, {"force": True})
        self.assertEqual(status, 403)
        self.assertEqual(self.host.last_reindex, before)

    def test_every_method_is_guarded(self):
        for method in ("PUT", "DELETE", "OPTIONS"):
            self.assertEqual(raw(self.server, method, headers={"Host": "evil.example"})[0], 403)
            self.assertEqual(raw(self.server, method)[0], 405)

    def test_bad_requests(self):
        self.assertEqual(raw(self.server, "POST", "/search", body={"query": ""})[0], 400)
        self.assertEqual(raw(self.server, "POST", "/search", body={"query": "x", "top_k": 500})[0], 400)
        self.assertEqual(raw(self.server, "POST", "/reindex", body={"paths": ["../x.md"]})[0], 400)
        self.assertEqual(raw(self.server, "POST", "/reindex", body={"paths": ["/etc/a.md"]})[0], 400)
        self.assertEqual(raw(self.server, "GET", "/nope")[0], 404)

    def test_no_cors_headers(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port)
        conn.request("GET", "/health")
        response = conn.getresponse()
        response.read()
        self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
        conn.close()


class KeywordWhileLoading(unittest.TestCase):
    def test_keyword_serves_until_the_model_is_ready(self):
        seed = FakeRAG(db_path=bootstrap.TMP / "svc" / "loading.db")
        seed.reindex_changed()
        seed.close()
        GatedRAG.gate.clear()
        server, host, thread = serve("loading", GatedRAG)
        try:
            self.assertEqual(client.health(server.port)["state"], "loading")
            first = client.search("search", 5, server.port)
            self.assertEqual(first["mode"], "keyword")
            self.assertTrue(first["hits"])
            self.assertEqual(client.search(WI + "1", 3, server.port)["hits"][0]["matched_by"], "id")
            self.assertNotIn("fastembed", sys.modules)
            GatedRAG.gate.set()
            thread.join(60)
            self.assertEqual(client.health(server.port)["state"], "ready")
            self.assertEqual(client.search("search", 5, server.port)["mode"], "semantic")
            self.assertEqual(client.keyword("search", 5, server.port)["mode"], "keyword")
        finally:
            GatedRAG.gate.set()
            stop(server, host)

    def test_model_load_failure_keeps_keyword_search(self):
        class Broken(FakeRAG):
            def _make_model(self):
                raise RuntimeError("no model")

        FakeRAG(db_path=bootstrap.TMP / "svc" / "broken.db").reindex_changed()
        server, host, thread = serve("broken", Broken)
        try:
            thread.join(30)
            info = client.health(server.port)
            self.assertEqual(info["state"], "failed")
            self.assertIn("no model", info["error"])
            self.assertEqual(client.search("search", 5, server.port)["mode"], "keyword")
        finally:
            stop(server, host)


class Incremental(unittest.TestCase):
    def test_reindex_touches_only_changed_documents(self):
        server, host, thread = serve("incr")
        try:
            thread.join(120)
            first = host.last_reindex
            self.assertGreater(first["documents_indexed"], 10)
            again = client.reindex(port=server.port)
            self.assertEqual((again["documents_indexed"], again["documents_removed"]), (0, 0))
            self.assertEqual(again["documents_skipped"], first["documents_indexed"])
            target = next(p for p in sorted(config.WORKSPACE_ROOT.rglob("*.md")) if "work" in p.parts)
            target.write_text(target.read_text(encoding="utf-8") + "\n\nzebracorn uniquemarker\n", encoding="utf-8")
            changed = client.reindex(port=server.port)
            self.assertEqual(changed["documents_indexed"], 1)
            hit = client.keyword("zebracorn", 3, server.port)["hits"]
            self.assertTrue(hit)
            self.assertEqual(hit[0]["path"], target.relative_to(config.WORKSPACE_ROOT).as_posix())
            target.unlink()
            removed = client.reindex(port=server.port)
            self.assertEqual(removed["documents_removed"], 1)
            self.assertEqual(client.keyword("zebracorn", 3, server.port)["hits"], [])
        finally:
            stop(server, host)

    def test_reindex_by_path(self):
        server, host, thread = serve("paths")
        try:
            thread.join(120)
            target = next(p for p in sorted(config.WORKSPACE_ROOT.rglob("*.md")) if "ideas" in p.parts)
            rel = target.relative_to(config.WORKSPACE_ROOT).as_posix()
            target.write_text(target.read_text(encoding="utf-8") + "\n\nquokkaword\n", encoding="utf-8")
            result = client.reindex([rel], port=server.port)
            self.assertEqual(result["documents"], 1)
            self.assertGreater(result["chunks_written"], 0)
            self.assertTrue(client.keyword("quokkaword", 3, server.port)["hits"])
            self.assertEqual(client.reindex([rel], port=server.port)["chunks_written"], 0)
        finally:
            stop(server, host)


class BatchedCommit(unittest.TestCase):
    def test_interrupted_build_keeps_committed_batches(self):
        from core.index import indexer

        class Dies(FakeRAG):
            calls = 0

            def index_document(self, rel_path, commit=True, force=False):
                Dies.calls += 1
                if Dies.calls == 8:
                    raise RuntimeError("stopped")
                return super().index_document(rel_path, commit, force)

        path = bootstrap.TMP / "svc" / "interrupted.db"
        saved, indexer.COMMIT_EVERY = indexer.COMMIT_EVERY, 3
        try:
            rag = Dies(db_path=path)
            with self.assertRaises(RuntimeError):
                rag.reindex_changed()
            rag.close()
        finally:
            indexer.COMMIT_EVERY = saved
        again = FakeRAG(db_path=path)
        self.assertEqual(again.db.execute("SELECT COUNT(*) FROM doc_hashes").fetchone()[0], 6)
        again.close()


class Rebuild(unittest.TestCase):
    def test_service_rebuilds_on_model_mismatch(self):
        server, host, thread = serve("mm", model_name="model-a")
        thread.join(120)
        stop(server, host)
        server, host, thread = serve("mm", model_name="model-b", initial_reindex=False)
        try:
            thread.join(60)
            self.assertEqual(client.health(server.port)["chunks"], 0)
            self.assertEqual(client.search("search", 5, server.port)["hits"], [])
            client.reindex(port=server.port)
            self.assertGreater(client.health(server.port)["chunks"], 0)
        finally:
            stop(server, host)

    def test_service_recovers_from_corrupt_file(self):
        path = bootstrap.TMP / "svc" / "corrupt.db"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"garbage, not sqlite " * 300)
        server, host, thread = serve("corrupt")
        try:
            thread.join(120)
            self.assertEqual(client.health(server.port)["state"], "ready")
            self.assertGreater(client.health(server.port)["chunks"], 0)
        finally:
            stop(server, host)

    def test_second_server_cannot_share_the_port(self):
        server, host, thread = serve("port", initial_reindex=False)
        try:
            with self.assertRaises(OSError):
                IndexServer(host, port=server.port)
        finally:
            stop(server, host)


class Related(unittest.TestCase):
    def _seed(self, name):
        seed = FakeRAG(db_path=bootstrap.TMP / "svc" / f"{name}.db")
        seed.reindex_changed()
        seed.close()
        row = FakeRAG(db_path=bootstrap.TMP / "svc" / f"{name}.db")
        path = row.db.execute("SELECT path FROM chunks WHERE path LIKE 'work/%' LIMIT 1").fetchone()[0]
        row.close()
        return path

    def test_keyword_fallback_while_the_model_loads(self):
        path = self._seed("related-loading")
        GatedRAG.gate.clear()
        server, host, thread = serve("related-loading", GatedRAG)
        try:
            found = client.related(path, 4, server.port)
            self.assertEqual(found["mode"], "keyword")
            self.assertTrue(found["hits"])
            self.assertNotIn(path, [h["path"] for h in found["hits"]])
            self.assertTrue({"path", "title", "score"} <= set(found["hits"][0]))
        finally:
            GatedRAG.gate.set()
            stop(server, host)

    def test_stored_vectors_once_ready(self):
        path = self._seed("related-ready")
        server, host, thread = serve("related-ready")
        try:
            thread.join(60)
            found = client.related(path, 5, server.port)
            self.assertEqual(found["mode"], "semantic")
            self.assertTrue(found["hits"])
            self.assertLessEqual(len(found["hits"]), 5)
            self.assertNotIn(path, [h["path"] for h in found["hits"]])
            scores = [h["score"] for h in found["hits"]]
            self.assertEqual(scores, sorted(scores, reverse=True))
        finally:
            stop(server, host)

    def test_bad_paths_and_unknown_documents(self):
        server, host, thread = serve("related-bad")
        try:
            thread.join(60)
            self.assertEqual(raw(server, "POST", "/related", body={"path": "../x.md"})[0], 400)
            self.assertEqual(raw(server, "POST", "/related", body={"path": "work/nope.md", "top_k": 0})[0], 400)
            status, payload = raw(server, "POST", "/related", body={"path": "work/nope.md"})
            self.assertEqual((status, payload["hits"]), (200, []))
        finally:
            stop(server, host)


class ToolAccess(unittest.TestCase):
    """Tools reach the index only through the service, with a read-only keyword fallback."""

    def setUp(self):
        access.use_engine(None)
        self.saved_port = config.INDEX_SERVICE_PORT

    def tearDown(self):
        config.INDEX_SERVICE_PORT = self.saved_port

    def test_tool_modules_never_load_the_engine(self):
        code = ("import sys; sys.path.insert(0, %r); import core.tools, core.insight.similar; "
                "print('core.index.engine' in sys.modules or 'fastembed' in sys.modules)" % str(bootstrap.APP))
        out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "False")

    def test_search_goes_through_the_service(self):
        server, host, thread = serve("access")
        try:
            thread.join(60)
            config.INDEX_SERVICE_PORT = server.port
            hits = access.search("search", top_k=3, recency_boost=False, one_per_doc=False)
            self.assertTrue(hits)
            self.assertIn("similarity", hits[0])
            status, body = raw(server, "POST", "/search", body={"query": "x", "recency_boost": "no"})
            self.assertEqual(status, 400)
        finally:
            stop(server, host)

    def test_unreachable_service_falls_back_to_read_only_keyword_search(self):
        seed = FakeRAG()
        seed.reindex_changed()
        seed.close()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            config.INDEX_SERVICE_PORT = probe.getsockname()[1]
        hits = access.search("search", top_k=3, recency_boost=False)
        self.assertTrue(hits)
        self.assertEqual(hits[0].get("similarity", 0.0) or 0.0, 0.0)


class Location(unittest.TestCase):
    def test_port_is_configured_and_distinct(self):
        self.assertNotIn(config.INDEX_SERVICE_PORT, (8321, 8420))
        self.assertEqual(config.INDEX_SERVICE_HOST, "127.0.0.1")
        self.assertTrue(os.environ["NEUEVISOR_DATA_DIR"])


if __name__ == "__main__":
    unittest.main()

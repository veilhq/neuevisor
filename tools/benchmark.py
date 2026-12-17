"""Latency of one semantic search in-process versus over the localhost index service.

Reads the configured workspace; writes only the per-user index and a JSON result in the state folder.
"""
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.dont_write_bytecode = True

import config  # noqa: E402
from core.index.corpus import collect_rag_files  # noqa: E402
from core.index.engine import HyperspaceRAG  # noqa: E402
from core.service import client  # noqa: E402

QUERIES = [
    "how are work items validated", "index service port and origin check", "status transitions for stories",
    "tag registry and project list", "embedding model and reranking", "sprint planning and horizons",
    "range virtual machine images", "terraform pipeline for the portal api",
]
ROUNDS = 5


def stats(values):
    ordered = sorted(values)
    return {"n": len(ordered), "median_ms": round(statistics.median(ordered), 2),
            "p95_ms": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 2),
            "min_ms": round(ordered[0], 2), "max_ms": round(ordered[-1], 2)}


def timed(fn):
    start = time.perf_counter()
    result = fn()
    return (time.perf_counter() - start) * 1000, result


def build(rag, max_docs: int) -> dict:
    """Full incremental sync, or only the first max_docs documents when sampling."""
    if not max_docs:
        return rag.reindex_changed()
    files = collect_rag_files()[:max_docs]
    return {"sampled_documents": len(files), "chunks_written": sum(rag.index_document(f) for f in files)}


def in_process(max_docs: int) -> dict:
    rag = HyperspaceRAG()
    out = {}
    out["open_ms"], _ = timed(lambda: rag.db)
    out["model_load_ms"], _ = timed(lambda: (rag.model, rag.reranker))
    out["reindex_ms"], report = timed(lambda: build(rag, max_docs))
    out["reindex"] = report
    out["chunks"] = rag.chunk_count()
    out["first_search_ms"], _ = timed(lambda: rag.search(QUERIES[0], top_k=5))
    times = [timed(lambda q=q: rag.search(q, top_k=5))[0] for _ in range(ROUNDS) for q in QUERIES]
    out["warm"] = stats(times)
    rag.close()
    return out


def over_service(max_docs: int) -> dict:
    port = config.INDEX_SERVICE_PORT
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    start = time.perf_counter()
    proc = subprocess.Popen([sys.executable, "-B", "-m", "core.service", *(["--no-sync"] if max_docs else [])], cwd=APP, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:
            try:
                info = client.health(port)
                if info["semantic"]:
                    break
            except OSError:
                pass
            if proc.poll() is not None:
                raise RuntimeError("service exited early")
            time.sleep(0.25)
        out = {"start_to_semantic_ms": round((time.perf_counter() - start) * 1000), "chunks": info["chunks"]}
        out["health"] = stats([timed(lambda: client.health(port))[0] for _ in range(50)])
        out["first_search_ms"], first = timed(lambda: client.search(QUERIES[0], 5, port))
        assert first["mode"] == "semantic"
        times = [timed(lambda q=q: client.search(q, 5, port))[0] for _ in range(ROUNDS) for q in QUERIES]
        out["warm"] = stats(times)
        out["server_side"] = stats([client.search(q, 5, port)["elapsed_ms"] for q in QUERIES for _ in range(2)])
        out["keyword"] = stats([timed(lambda q=q: client.keyword(q, 5, port))[0] for _ in range(ROUNDS) for q in QUERIES])
        return out
    finally:
        proc.terminate()
        proc.wait(30)


def main() -> int:
    max_docs = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    result = {"corpus_documents": len(collect_rag_files()), "max_docs": max_docs,
              "in_process": in_process(max_docs)}
    result["service"] = over_service(max_docs)
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    (config.STATE_DIR / "benchmark.json").write_text(json.dumps(result, indent=2), encoding="ascii")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The visor MCP server: every hyperspace tool, served by the index service at /mcp."""

from functools import partial

import anyio
from mcp.server.fastmcp import FastMCP

import config
from core.service.host import IndexHost, RequestError
from core.service.visor_docs import DOCS as READ_DOCS
from core.service.visor_docs_write import DOCS as WRITE_DOCS
from core.service.visor_tools import WRAPPERS

INSTRUCTIONS = (
    "Hyperspace convention-as-code server. Provides tools for creating, "
    "searching, validating, and managing hyperspace documents with guaranteed "
    "structural correctness. All document operations enforce tag validation, "
    "project validation, status transitions, and template compliance."
)
DOCS = {**READ_DOCS, **WRITE_DOCS}


def _semantic_search_tool(host: IndexHost):
    async def semantic_search(query: str, top_k: int = 5, tags: list[str] | None = None,
                              doc_type: str | None = None, project: str | None = None,
                              source_type: str | None = None) -> list[dict] | dict:
        filters = {k: v for k, v in (("tags", tags), ("doc_type", doc_type), ("project", project),
                                     ("source_type", source_type)) if v is not None}
        try:
            result = await anyio.to_thread.run_sync(partial(host.search, query, top_k, "auto", None, **filters))
        except RequestError as exc:
            return {"error": str(exc)}
        return result["hits"]

    return semantic_search


def build_visor(host: IndexHost) -> FastMCP:
    """A FastMCP server named visor whose semantic search runs on this process's index host."""
    server = FastMCP("visor", instructions=INSTRUCTIONS, host=config.INDEX_SERVICE_HOST,
                     port=config.INDEX_SERVICE_PORT, log_level="WARNING")
    for fn in [*WRAPPERS, _semantic_search_tool(host)]:
        server.tool(name=fn.__name__, description=DOCS[fn.__name__])(fn)
    return server

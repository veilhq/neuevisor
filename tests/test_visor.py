"""The visor MCP endpoint on the index service: tool list, tool calls and the Host/Origin guard."""
import json
import threading
import unittest

from tests.support import bootstrap
from tests.support.fakes import FakeRAG

import anyio
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from core import tools
from core.docs import catalog
from core.service.app import IndexServer
from core.service.host import IndexHost
from tests.test_service import raw

WI = "WI" + "-"


class Visor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog.rebuild_index()
        cls.host = IndexHost(FakeRAG(db_path=bootstrap.TMP / "svc" / "visor.db"))
        cls.server = IndexServer(cls.host, port=0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.host.start().join(120)
        cls.url = f"http://127.0.0.1:{cls.server.port}/mcp"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.host.close()

    def session(self, work):
        async def run():
            async with streamable_http_client(self.url) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    return await work(session)
        return anyio.run(run)

    def call(self, name, **args):
        async def work(session):
            result = await session.call_tool(name, args)
            self.assertFalse(result.isError, result.content)
            data = result.structuredContent
            if data is None:
                return json.loads(result.content[0].text)
            return data["result"] if set(data) == {"result"} else data
        return self.session(work)

    def test_server_is_named_visor(self):
        async def run():
            async with streamable_http_client(self.url) as (read, write, _):
                async with ClientSession(read, write) as session:
                    return (await session.initialize()).serverInfo.name
        self.assertEqual(anyio.run(run), "visor")

    def test_every_core_tool_is_served(self):
        async def work(session):
            return (await session.list_tools()).tools
        served = self.session(work)
        self.assertEqual(sorted(t.name for t in served), sorted(tools.TOOLS))
        self.assertTrue(all(t.description for t in served))

    def test_tool_calls_return_core_results(self):
        self.assertEqual(self.call("get_tags")["total_documents"], tools.TOOLS["get_tags"]()["total_documents"])
        self.assertTrue(self.call("search_hyperspace", query="search", limit=3))

    def test_semantic_search_runs_on_the_host(self):
        hits = self.call("semantic_search", query="search", top_k=3)
        self.assertTrue(hits)
        self.assertLessEqual(len(hits), 3)
        self.assertEqual(self.call("semantic_search", query="")["error"][:5], "query")

    def test_mcp_endpoint_is_guarded(self):
        status, body = raw(self.server, "POST", "/mcp", {"Host": "evil.example"}, {})
        self.assertEqual((status, body["error"]), (403, "host not allowed"))
        status, body = raw(self.server, "POST", "/mcp", {"Origin": "http://evil.example"}, {})
        self.assertEqual((status, body["error"]), (403, "origin not allowed"))

    def test_json_routes_still_served(self):
        self.assertEqual(raw(self.server)[0], 200)
        status, body = raw(self.server, "POST", "/keyword", body={"query": WI + "1", "top_k": 3})
        self.assertEqual(status, 200)
        self.assertEqual(body["hits"][0]["matched_by"], "id")


if __name__ == "__main__":
    unittest.main()

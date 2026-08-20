"""MCP server exposing second brain tools to Cursor/Claude Code."""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from second_brain.config import Config
from second_brain.graph import KnowledgeGraph
from second_brain.ingest import VaultIngester
from second_brain.query import QueryEngine
from second_brain.trace import TraceManager
from second_brain.vector_store import VectorStore

logger = logging.getLogger(__name__)
app = Server("second-brain")

_config: Config | None = None
_query: QueryEngine | None = None
_trace: TraceManager | None = None
_session_id: str | None = None


def _init() -> None:
    global _config, _query, _trace, _session_id
    if _config is not None:
        return
    _config = Config.from_env()
    _config.ensure_dirs()
    graph = KnowledgeGraph(_config.graph_db_path)
    vectors = VectorStore(_config.chroma_path, _config.embedding_model)
    _query = QueryEngine(graph, vectors, _config.vault_path)
    _trace = TraceManager(graph)
    session = _trace.start_session()
    _session_id = session.session_id


def _json_result(data: Any) -> list[TextContent]:
    return [TextContent(type="text", text=json.dumps(data, indent=2, ensure_ascii=False))]


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="index_vault",
            description="Parse and ingest the Markdown vault into the knowledge graph and vector store. Use clean=true to wipe existing data first.",
            inputSchema={
                "type": "object",
                "properties": {
                    "clean": {"type": "boolean", "default": False},
                },
            },
        ),
        Tool(
            name="update_vault",
            description="Incrementally update the vault in the knowledge graph without wiping existing data.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="query_knowledge_graph",
            description="Query the knowledge graph using natural language. Examples: 'What notes link to PKM?', 'Notes tagged productivity', 'backlinks for Graph RAG', 'orphan notes', 'neighborhood of Second Brain'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "Natural language graph query"},
                },
                "required": ["question"],
            },
        ),
        Tool(
            name="semantic_search",
            description="Search notes by intent/meaning rather than exact titles. Use when you don't know the exact note name.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "default": 10},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="get_note",
            description="Retrieve a note's full content, metadata, tags, outgoing links and backlinks by id or title.",
            inputSchema={
                "type": "object",
                "properties": {
                    "note_id": {"type": "string", "description": "Note id (path slug) or title"},
                },
                "required": ["note_id"],
            },
        ),
        Tool(
            name="get_neighborhood",
            description="Get N-hop neighborhood around a note (blast radius). Use before changing a concept to see impacted notes.",
            inputSchema={
                "type": "object",
                "properties": {
                    "note_id": {"type": "string"},
                    "hops": {"type": "integer", "default": 1},
                },
                "required": ["note_id"],
            },
        ),
        Tool(
            name="find_orphans",
            description="Find notes with no incoming or outgoing LINKS_TO edges (isolated notes).",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="suggest_links",
            description="Suggest notes semantically similar but not explicitly linked — candidates only, not ground truth.",
            inputSchema={
                "type": "object",
                "properties": {
                    "note_id": {"type": "string"},
                    "limit": {"type": "integer", "default": 5},
                },
                "required": ["note_id"],
            },
        ),
        Tool(
            name="record_access",
            description="Record that a note was accessed in the current session (runtime trace layer).",
            inputSchema={
                "type": "object",
                "properties": {
                    "note_id": {"type": "string"},
                    "access_type": {"type": "string", "default": "read"},
                },
                "required": ["note_id"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    _init()
    assert _query is not None and _trace is not None and _config is not None

    if name == "index_vault":
        ingester = VaultIngester(_config)
        result = ingester.index_vault(clean=arguments.get("clean", False))
        return _json_result(result)

    if name == "update_vault":
        ingester = VaultIngester(_config)
        result = ingester.update_vault()
        return _json_result(result)

    if name == "query_knowledge_graph":
        result = _query.query_knowledge_graph(arguments["question"])
        return _json_result(result)

    if name == "semantic_search":
        result = _query.semantic_search(
            arguments["query"], limit=arguments.get("limit", 10)
        )
        return _json_result({"results": result, "count": len(result)})

    if name == "get_note":
        note_id = arguments["note_id"]
        result = _query.get_note_detail(note_id)
        if result and _session_id:
            _trace.record_access(_session_id, result["id"])
        return _json_result(result or {"error": f"Note not found: {note_id}"})

    if name == "get_neighborhood":
        base = _query.get_neighborhood(
            arguments["note_id"], hops=arguments.get("hops", 1)
        )
        if "error" not in base:
            note = _query.graph.get_note(arguments["note_id"])
            if note:
                base = _trace.enrich_neighborhood_with_trace(note["id"], base)
        return _json_result(base)

    if name == "find_orphans":
        result = _query.find_orphans()
        return _json_result({"results": result, "count": len(result)})

    if name == "suggest_links":
        result = _query.suggest_links(
            arguments["note_id"], limit=arguments.get("limit", 5)
        )
        return _json_result({"suggestions": result, "count": len(result)})

    if name == "record_access":
        if _session_id:
            _trace.record_access(
                _session_id, arguments["note_id"], arguments.get("access_type", "read")
            )
        return _json_result({"recorded": True, "note_id": arguments["note_id"]})

    return _json_result({"error": f"Unknown tool: {name}"})


async def run_server() -> None:
    logging.basicConfig(level=logging.INFO)
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main() -> None:
    import asyncio

    asyncio.run(run_server())


if __name__ == "__main__":
    main()

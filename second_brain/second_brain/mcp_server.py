"""MCP server exposing second brain tools to Cursor/Claude Code."""

from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from pydantic import Field

from second_brain.config import Config
from second_brain.graph import KnowledgeGraph
from second_brain.ingest import VaultIngester
from second_brain.query import QueryEngine, format_hits_xml
from second_brain.trace import TraceManager
from second_brain.vector_store import VectorStore

logger = logging.getLogger(__name__)
app = MCPServer("second-brain")

_config: Config | None = None
_query: QueryEngine | None = None
_trace: TraceManager | None = None
_session_id: str | None = None

AccessType = Literal["read", "edit", "search", "suggest"]


def _bind_query(graph: KnowledgeGraph, vectors: VectorStore) -> None:
    """Point the live QueryEngine at current graph/vector handles (after index/wipe)."""
    global _query, _trace
    assert _config is not None
    _query = QueryEngine(graph, vectors, _config.vault_path)
    if _trace is None:
        _trace = TraceManager(graph)
    else:
        _trace.graph = graph


def _init() -> None:
    global _config, _session_id
    if _config is not None:
        return
    _config = Config.from_env()
    _config.ensure_dirs()
    graph = KnowledgeGraph(_config.graph_db_path)
    vectors = VectorStore(_config.chroma_path, _config.embedding_model)
    _bind_query(graph, vectors)
    assert _trace is not None
    session = _trace.start_session()
    _session_id = session.session_id


def _ingester() -> VaultIngester:
    assert _config is not None and _query is not None
    return VaultIngester(_config, graph=_query.graph, vectors=_query.vectors)


@app.tool(
    description=(
        "Full parse + ingest of the Markdown vault into the SQLite graph and Chroma vectors. "
        "Use when the index is missing, corrupt, or you need a from-scratch rebuild. "
        "Set clean=true to wipe graph+vectors first. "
        "For day-to-day sync after editing notes, prefer update_vault."
    )
)
def index_vault(
    clean: Annotated[
        bool,
        Field(
            description=(
                "If true, delete all graph rows and the Chroma collection before ingest. "
                "Use after schema changes or if retrieval looks stale/wrong."
            )
        ),
    ] = False,
) -> dict[str, Any]:
    _init()
    ingester = _ingester()
    result = ingester.index_vault(clean=clean)
    _bind_query(ingester.graph, ingester.vectors)
    return result


@app.tool(
    description=(
        "Incremental vault sync: skip notes whose content_hash is unchanged, "
        "re-embed changed/new notes, and delete notes that no longer exist on disk. "
        "Call this after creating, editing, or deleting Markdown files. "
        "Do not use for a full rebuild — use index_vault with clean=true instead."
    )
)
def update_vault() -> dict[str, Any]:
    _init()
    ingester = _ingester()
    result = ingester.update_vault()
    _bind_query(ingester.graph, ingester.vectors)
    return result


@app.tool(
    description=(
        "Relational query over the knowledge graph (links, tags, backlinks, orphans, neighborhood). "
        "Use when the user asks who/what links to a note, which notes have a tag, "
        "incoming links, isolated notes, or blast-radius around a concept. "
        "Accepts English or Portuguese. "
        "Do NOT use for vague topical questions ('how does X work?') — use semantic_search. "
        "Do NOT use to read a note's full text — use get_note."
    )
)
def query_knowledge_graph(
    question: Annotated[
        str,
        Field(
            description=(
                "Natural-language graph query. Examples: "
                "'What notes link to Second Brain?', "
                "'Quais notas linkam para Graph RAG?', "
                "'Notes tagged rag', "
                "'backlinks for Knowledge Graph', "
                "'orphan notes', "
                "'neighborhood of Second Brain'."
            )
        ),
    ],
) -> dict[str, Any]:
    _init()
    assert _query is not None
    return _query.query_knowledge_graph(question)


@app.tool(
    description=(
        "Dense retrieval over note embeddings (meaning/intent, not exact titles). "
        "Use when you do not know the note id/title, or the question is topical. "
        "Returns snippets plus context_xml to place before your answer. "
        "Do NOT use for exact link/tag/backlink questions — use query_knowledge_graph. "
        "Treat hits as candidates; call get_note before quoting."
    )
)
def semantic_search(
    query: Annotated[
        str,
        Field(description="Intent or topic to search for, in the user's language."),
    ],
    limit: Annotated[
        int,
        Field(
            ge=1,
            le=25,
            description="Max hits. Prefer 5–8 for synthesis; raise only if recall is poor.",
        ),
    ] = 10,
) -> dict[str, Any]:
    _init()
    assert _query is not None
    result = _query.semantic_search(query, limit=limit)
    return {
        "results": result,
        "count": len(result),
        "context_xml": format_hits_xml(result),
    }


@app.tool(
    description=(
        "Load one note's full Markdown, metadata, tags, outgoing links, backlinks, "
        "and an xml field (<note id=...>). "
        "Accepts a path slug (concepts/graph-rag) or a title (Graph RAG). "
        "Always call this before quoting or editing a note. Never invent note text. "
        "If the note is missing, say so — do not guess contents."
    )
)
def get_note(
    note_id: Annotated[
        str,
        Field(description="Note id (path slug) or exact/alias title."),
    ],
) -> dict[str, Any]:
    _init()
    assert _query is not None and _trace is not None
    result = _query.get_note_detail(note_id)
    if result and _session_id:
        _trace.record_access(_session_id, result["id"])
    return result or {"error": f"Note not found: {note_id}"}


@app.tool(
    description=(
        "N-hop blast radius around a note (LINKS_TO and other edges). "
        "Use before changing a concept, merging notes, or answering 'what breaks if I change X?'. "
        "Do not use as a substitute for get_note (no full text) or semantic_search (not ranked by meaning)."
    )
)
def get_neighborhood(
    note_id: Annotated[
        str,
        Field(description="Center note id or title."),
    ],
    hops: Annotated[
        int,
        Field(
            ge=1,
            le=5,
            description="Graph distance. Start with 1; use 2 only if 1-hop is too narrow.",
        ),
    ] = 1,
) -> dict[str, Any]:
    _init()
    assert _query is not None and _trace is not None
    base = _query.get_neighborhood(note_id, hops=hops)
    if "error" not in base:
        note = _query.graph.get_note(note_id)
        if note:
            base = _trace.enrich_neighborhood_with_trace(note["id"], base)
    return base


@app.tool(
    description=(
        "List notes with no incoming or outgoing LINKS_TO edges. "
        "Use to find isolated notes that may need links. "
        "Results are candidates, not a requirement to link."
    )
)
def find_orphans() -> dict[str, Any]:
    _init()
    assert _query is not None
    result = _query.find_orphans()
    return {"results": result, "count": len(result)}


@app.tool(
    description=(
        "Semantic near-neighbors of a note that are not already linked via LINKS_TO. "
        "Use to propose wikilinks; never write a link solely from this list. "
        "Accepts id or title (resolved to the canonical note id). "
        "Candidates only — not ground truth."
    )
)
def suggest_links(
    note_id: Annotated[
        str,
        Field(description="Seed note id or title."),
    ],
    limit: Annotated[
        int,
        Field(ge=1, le=15, description="Max candidates to return."),
    ] = 5,
) -> dict[str, Any]:
    _init()
    assert _query is not None
    result = _query.suggest_links(note_id, limit=limit)
    return {"suggestions": result, "count": len(result)}


@app.tool(
    description=(
        "Record that a note was opened in this session (trace / co-access layer). "
        "Call after get_note when you actually used the note, so future neighborhood "
        "queries can surface notes frequently read together. Skip if the note was not found."
    )
)
def record_access(
    note_id: Annotated[
        str,
        Field(description="Canonical note id when known; title is accepted but id is preferred."),
    ],
    access_type: Annotated[
        AccessType,
        Field(description="Why the note was touched in this session."),
    ] = "read",
) -> dict[str, Any]:
    _init()
    assert _query is not None and _trace is not None
    note = _query.graph.get_note(note_id)
    resolved = note["id"] if note else note_id
    if _session_id:
        _trace.record_access(_session_id, resolved, access_type)
    return {"recorded": True, "note_id": resolved}


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    app.run(transport="stdio")


if __name__ == "__main__":
    main()

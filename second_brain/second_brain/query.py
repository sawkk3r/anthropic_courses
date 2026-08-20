"""Query layer for knowledge graph — template queries + optional NL translation."""

from __future__ import annotations

import re
from typing import Any
from xml.sax.saxutils import escape

from second_brain.graph import KnowledgeGraph
from second_brain.schema import EdgeType
from second_brain.vector_store import VectorStore


def format_note_xml(note_id: str, title: str, body: str) -> str:
    """Wrap a note as XML so agents can treat retrieved docs as first-class context."""
    safe_id = escape(note_id, {'"': "&quot;"})
    safe_title = escape(title, {'"': "&quot;"})
    cdata = (body or "").replace("]]>", "]]]]><![CDATA[>")
    return f'<note id="{safe_id}" title="{safe_title}">\n<![CDATA[{cdata}]]>\n</note>'


def format_hits_xml(hits: list[dict[str, Any]]) -> str:
    parts = [
        format_note_xml(
            str(h.get("id", "")),
            str(h.get("title", h.get("id", ""))),
            str(h.get("snippet") or h.get("content") or ""),
        )
        for h in hits
    ]
    return "\n\n".join(parts)


class QueryEngine:
    TEMPLATES = {
        "linking_to": r"(?:quem|quais|which|what).*(?:link|referenc|cit|apont).*(?:to|para|em)\s+['\"]?([^'\"?\n]+)['\"]?",
        "tagged": r"(?:notas?|notes?).*(?:tag(?:ged|s)?|etiqueta)\s+['\"]?([^'\"?\n]+)['\"]?",
        "backlinks": r"(?:backlinks?|entrantes|incoming).*(?:for|de|para)\s+['\"]?([^'\"?\n]+)['\"]?",
        "orphans": r"(?:orphan|órfã|orfã|sem link)",
        "neighborhood": r"(?:vizinh|neighborhood|blast|impacto|raio).*(?:of|de|para)\s+['\"]?([^'\"?\n]+)['\"]?",
    }

    def __init__(self, graph: KnowledgeGraph, vectors: VectorStore, vault_path):
        self.graph = graph
        self.vectors = vectors
        self.vault_path = vault_path

    def query_knowledge_graph(self, question: str) -> dict[str, Any]:
        q = question.lower().strip()

        if re.search(self.TEMPLATES["orphans"], q):
            orphans = self.graph.find_orphans()
            return {
                "query_type": "orphans",
                "question": question,
                "results": orphans,
                "count": len(orphans),
            }

        match = re.search(self.TEMPLATES["linking_to"], q, re.I)
        if match:
            target = match.group(1).strip()
            note = self.graph.get_note(target)
            target_id = note["id"] if note else target
            results = self.graph.find_notes_linking_to(target_id)
            return {
                "query_type": "linking_to",
                "target": target,
                "results": results,
                "count": len(results),
            }

        match = re.search(self.TEMPLATES["tagged"], q, re.I)
        if match:
            tag = match.group(1).strip()
            results = self.graph.find_notes_with_tag(tag)
            return {
                "query_type": "tagged",
                "tag": tag,
                "results": results,
                "count": len(results),
            }

        match = re.search(self.TEMPLATES["backlinks"], q, re.I)
        if match:
            target = match.group(1).strip()
            note = self.graph.get_note(target)
            if not note:
                return {"query_type": "backlinks", "error": f"Note not found: {target}"}
            incoming = self.graph.get_incoming(note["id"], EdgeType.LINKS_TO)
            sources = [self.graph.get_note(e["from_id"]) for e in incoming]
            sources = [s for s in sources if s]
            return {
                "query_type": "backlinks",
                "target": target,
                "results": sources,
                "count": len(sources),
            }

        match = re.search(self.TEMPLATES["neighborhood"], q, re.I)
        if match:
            target = match.group(1).strip()
            note = self.graph.get_note(target)
            if not note:
                return {"query_type": "neighborhood", "error": f"Note not found: {target}"}
            return {
                "query_type": "neighborhood",
                "target": target,
                **self.graph.get_neighborhood(note["id"], hops=2),
            }

        semantic = self.vectors.search(question, limit=5)
        return {
            "query_type": "semantic_fallback",
            "question": question,
            "results": semantic,
            "count": len(semantic),
            "hint": "Use semantic_search for intent-based queries or refine graph query.",
        }

    def get_note_detail(self, note_id: str) -> dict[str, Any] | None:
        note = self.graph.get_note(note_id)
        if not note:
            return None

        path = self.vault_path / note["path"]
        content = path.read_text(encoding="utf-8") if path.exists() else ""

        outgoing = self.graph.get_outgoing(note["id"], EdgeType.LINKS_TO)
        incoming = self.graph.get_incoming(note["id"], EdgeType.LINKS_TO)
        tags = [
            e["to_id"].removeprefix("tag:")
            for e in self.graph.get_outgoing(note["id"], EdgeType.TAGGED_WITH)
        ]

        return {
            **note,
            "content": content,
            "xml": format_note_xml(note["id"], note["title"], content),
            "outgoing_links": [e["to_id"] for e in outgoing],
            "backlinks": [e["from_id"] for e in incoming],
            "tags": tags,
        }

    def suggest_links(self, note_id: str, limit: int = 5) -> list[dict[str, Any]]:
        note = self.graph.get_note(note_id)
        if not note:
            return []

        resolved_id = note["id"]
        linked = {e["to_id"] for e in self.graph.get_outgoing(resolved_id, EdgeType.LINKS_TO)}
        linked.add(resolved_id)
        return self.vectors.find_unlinked_similar(resolved_id, linked, limit=limit)

    def semantic_search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        return self.vectors.search(query, limit=limit)

    def get_neighborhood(self, note_id: str, hops: int = 1) -> dict[str, Any]:
        note = self.graph.get_note(note_id)
        if not note:
            return {"error": f"Note not found: {note_id}"}
        return self.graph.get_neighborhood(note["id"], hops=hops)

    def find_orphans(self) -> list[dict[str, Any]]:
        return self.graph.find_orphans()

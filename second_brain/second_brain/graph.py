"""SQLite-backed knowledge graph storage."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from second_brain.schema import SCHEMA_DDL, EdgeType, NoteNode, ParsedNote


class KnowledgeGraph:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_DDL)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def wipe(self) -> None:
        with self._connect() as conn:
            for table in ("access_log", "edges", "notes", "tags", "concepts", "projects", "sources"):
                conn.execute(f"DELETE FROM {table}")

    def upsert_note(self, note: NoteNode) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notes (id, title, path, note_type, created, updated, aliases, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    path=excluded.path,
                    note_type=excluded.note_type,
                    created=excluded.created,
                    updated=excluded.updated,
                    aliases=excluded.aliases,
                    content_hash=excluded.content_hash
                """,
                (
                    note.id,
                    note.title,
                    note.path,
                    note.note_type,
                    note.created,
                    note.updated,
                    json.dumps(note.aliases),
                    note.content_hash,
                ),
            )

    def delete_note_edges(self, note_id: str) -> None:
        """Remove outgoing edges owned by this note (preserve incoming backlinks)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM edges WHERE from_id = ?", (note_id,))

    def delete_edges_of_type(self, from_id: str, edge_type: EdgeType | str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM edges WHERE from_id = ? AND edge_type = ?",
                (from_id, str(edge_type)),
            )

    def delete_note(self, note_id: str) -> None:
        """Remove a note, its incident edges, and access-log rows."""
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM edges WHERE from_id = ? OR to_id = ?",
                (note_id, note_id),
            )
            conn.execute("DELETE FROM access_log WHERE note_id = ?", (note_id,))
            conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    def add_edge(
        self,
        from_id: str,
        to_id: str,
        edge_type: EdgeType | str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO edges (from_id, to_id, edge_type, metadata)
                VALUES (?, ?, ?, ?)
                """,
                (from_id, to_id, str(edge_type), json.dumps(metadata or {})),
            )

    def upsert_tag(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))

    def upsert_concept(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO concepts (name) VALUES (?)", (name,))

    def upsert_project(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO projects (name) VALUES (?)", (name,))

    def upsert_source(self, source_id: str, name: str, url: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sources (id, name, url) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, url=excluded.url
                """,
                (source_id, name, url),
            )

    def ingest_parsed_note(self, parsed: ParsedNote) -> None:
        note = parsed.node
        self.upsert_note(note)
        self.delete_note_edges(note.id)

        for tag in parsed.tags:
            self.upsert_tag(tag)
            self.add_edge(note.id, f"tag:{tag}", EdgeType.TAGGED_WITH)

        for concept in parsed.concepts:
            self.upsert_concept(concept)
            self.add_edge(note.id, f"concept:{concept}", EdgeType.MENTIONS)

        if parsed.project:
            self.upsert_project(parsed.project)
            self.add_edge(note.id, f"project:{parsed.project}", EdgeType.PART_OF)

        if parsed.source:
            source_id = f"source:{parsed.source}"
            self.upsert_source(source_id, parsed.source, parsed.source_url)
            self.add_edge(note.id, source_id, EdgeType.DERIVED_FROM)

        for i, section in enumerate(parsed.sections):
            section_id = f"{note.id}#section:{i}"
            self.add_edge(note.id, section_id, EdgeType.HAS_SECTION, {"title": section})

    def add_link(self, from_id: str, to_id: str) -> None:
        self.add_edge(from_id, to_id, EdgeType.LINKS_TO)

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM notes WHERE id = ? OR title = ? COLLATE NOCASE",
                (note_id, note_id),
            ).fetchone()
            return dict(row) if row else None

    def get_note_by_path(self, path: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM notes WHERE path = ?", (path,)).fetchone()
            return dict(row) if row else None

    def list_notes(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM notes ORDER BY title").fetchall()
            return [dict(r) for r in rows]

    def get_outgoing(self, note_id: str, edge_type: EdgeType | str | None = None) -> list[dict]:
        with self._connect() as conn:
            if edge_type:
                rows = conn.execute(
                    "SELECT * FROM edges WHERE from_id = ? AND edge_type = ?",
                    (note_id, str(edge_type)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM edges WHERE from_id = ?", (note_id,)
                ).fetchall()
            return [dict(r) for r in rows]

    def get_incoming(self, note_id: str, edge_type: EdgeType | str | None = None) -> list[dict]:
        with self._connect() as conn:
            if edge_type:
                rows = conn.execute(
                    "SELECT * FROM edges WHERE to_id = ? AND edge_type = ?",
                    (note_id, str(edge_type)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM edges WHERE to_id = ?", (note_id,)
                ).fetchall()
            return [dict(r) for r in rows]

    def find_notes_linking_to(self, target_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT n.* FROM notes n
                JOIN edges e ON e.from_id = n.id
                WHERE e.to_id = ? AND e.edge_type = ?
                """,
                (target_id, EdgeType.LINKS_TO),
            ).fetchall()
            return [dict(r) for r in rows]

    def find_notes_with_tag(self, tag: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT n.* FROM notes n
                JOIN edges e ON e.from_id = n.id
                WHERE e.to_id = ? AND e.edge_type = ?
                """,
                (f"tag:{tag}", EdgeType.TAGGED_WITH),
            ).fetchall()
            return [dict(r) for r in rows]

    def find_orphans(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT n.* FROM notes n
                WHERE NOT EXISTS (
                    SELECT 1 FROM edges e
                    WHERE e.to_id = n.id AND e.edge_type = ?
                )
                AND NOT EXISTS (
                    SELECT 1 FROM edges e
                    WHERE e.from_id = n.id AND e.edge_type = ?
                )
                """,
                (EdgeType.LINKS_TO, EdgeType.LINKS_TO),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_neighborhood(
        self, note_id: str, hops: int = 1, edge_types: list[str] | None = None
    ) -> dict[str, Any]:
        visited: set[str] = set()
        edges_found: list[dict] = []
        notes_found: dict[str, dict] = {}

        note = self.get_note(note_id)
        if not note:
            return {"center": None, "notes": [], "edges": []}

        notes_found[note["id"]] = note
        frontier = {note["id"]}

        for _ in range(hops):
            next_frontier: set[str] = set()
            for nid in frontier:
                if nid in visited:
                    continue
                visited.add(nid)

                for direction, getter in (("out", self.get_outgoing), ("in", self.get_incoming)):
                    for edge in getter(nid):
                        if edge_types and edge["edge_type"] not in edge_types:
                            continue
                        edges_found.append(edge)
                        neighbor = edge["to_id"] if direction == "out" else edge["from_id"]
                        if not neighbor.startswith(("tag:", "concept:", "project:", "source:")):
                            n = self.get_note(neighbor)
                            if n:
                                notes_found[neighbor] = n
                                next_frontier.add(neighbor)
            frontier = next_frontier - visited

        return {
            "center": note,
            "notes": list(notes_found.values()),
            "edges": edges_found,
        }

    def log_access(self, note_id: str, session_id: str, access_type: str = "read") -> None:
        from datetime import datetime, timezone

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO access_log (note_id, session_id, accessed_at, access_type)
                VALUES (?, ?, ?, ?)
                """,
                (note_id, session_id, datetime.now(timezone.utc).isoformat(), access_type),
            )

    def get_co_accessed(self, note_id: str, limit: int = 10) -> list[str]:
        """Notes frequently accessed in same sessions (trace layer)."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT al2.note_id, COUNT(*) as cnt
                FROM access_log al1
                JOIN access_log al2 ON al1.session_id = al2.session_id
                WHERE al1.note_id = ? AND al2.note_id != ?
                GROUP BY al2.note_id
                ORDER BY cnt DESC
                LIMIT ?
                """,
                (note_id, note_id, limit),
            ).fetchall()
            return [r["note_id"] for r in rows]

    def add_access_edge(self, from_id: str, to_id: str, session_id: str) -> None:
        self.add_edge(from_id, to_id, EdgeType.ACCESSED_WITH, {"session_id": session_id})

    def execute_raw(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

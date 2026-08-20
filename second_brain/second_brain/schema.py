"""Graph schema definitions for the second brain knowledge graph."""

from dataclasses import dataclass, field
from enum import StrEnum


class NodeType(StrEnum):
    NOTE = "Note"
    TAG = "Tag"
    CONCEPT = "Concept"
    PROJECT = "Project"
    SOURCE = "Source"
    SECTION = "Section"


class EdgeType(StrEnum):
    LINKS_TO = "LINKS_TO"
    TAGGED_WITH = "TAGGED_WITH"
    MENTIONS = "MENTIONS"
    PART_OF = "PART_OF"
    DERIVED_FROM = "DERIVED_FROM"
    HAS_SECTION = "HAS_SECTION"
    ACCESSED_WITH = "ACCESSED_WITH"
    EVIDENCE_FOR = "EVIDENCE_FOR"


@dataclass
class NoteNode:
    id: str
    title: str
    path: str
    note_type: str = "note"
    created: str | None = None
    updated: str | None = None
    aliases: list[str] = field(default_factory=list)
    content_hash: str | None = None


@dataclass
class ParsedNote:
    node: NoteNode
    content: str
    wikilinks: list[str]
    markdown_links: list[str]
    tags: list[str]
    concepts: list[str]
    project: str | None
    source: str | None
    source_url: str | None
    sections: list[str]


SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE,
    note_type TEXT DEFAULT 'note',
    created TEXT,
    updated TEXT,
    aliases TEXT DEFAULT '[]',
    content_hash TEXT
);

CREATE TABLE IF NOT EXISTS tags (
    name TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS concepts (
    name TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS projects (
    name TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT
);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_id TEXT NOT NULL,
    to_id TEXT NOT NULL,
    edge_type TEXT NOT NULL,
    metadata TEXT DEFAULT '{}',
    UNIQUE(from_id, to_id, edge_type)
);

CREATE TABLE IF NOT EXISTS access_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    accessed_at TEXT NOT NULL,
    access_type TEXT DEFAULT 'read'
);

CREATE INDEX IF NOT EXISTS idx_edges_from ON edges(from_id);
CREATE INDEX IF NOT EXISTS idx_edges_to ON edges(to_id);
CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(edge_type);
CREATE INDEX IF NOT EXISTS idx_access_note ON access_log(note_id);
"""

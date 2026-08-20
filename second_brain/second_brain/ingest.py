"""Vault ingestion pipeline."""

from __future__ import annotations

from second_brain.config import Config
from second_brain.graph import KnowledgeGraph
from second_brain.parser import discover_notes, parse_note_file, resolve_link_target
from second_brain.schema import EdgeType, ParsedNote
from second_brain.vector_store import VectorStore


class VaultIngester:
    def __init__(
        self,
        config: Config,
        graph: KnowledgeGraph | None = None,
        vectors: VectorStore | None = None,
    ):
        self.config = config
        config.ensure_dirs()
        self.graph = graph or KnowledgeGraph(config.graph_db_path)
        self.vectors = vectors or VectorStore(config.chroma_path, config.embedding_model)
        self.vault_root = config.vault_path

    def index_vault(self, clean: bool = False) -> dict:
        if clean:
            self.graph.wipe()
            self.vectors.wipe()
        return self._ingest(incremental=False)

    def update_vault(self) -> dict:
        """Reindex only changed notes (content_hash) and drop notes removed from disk."""
        return self._ingest(incremental=True)

    def _ingest(self, incremental: bool) -> dict:
        parsed_notes: list[ParsedNote] = []
        for path in discover_notes(self.vault_root):
            parsed = parse_note_file(path, self.vault_root)
            if parsed:
                parsed_notes.append(parsed)

        existing = {n["id"]: n for n in self.graph.list_notes()}
        seen_ids: set[str] = set()
        notes_indexed = 0
        notes_skipped = 0

        for parsed in parsed_notes:
            note_id = parsed.node.id
            seen_ids.add(note_id)
            old = existing.get(note_id)
            unchanged = (
                incremental
                and old
                and old.get("content_hash")
                and old["content_hash"] == parsed.node.content_hash
            )
            if unchanged:
                notes_skipped += 1
                continue
            self.graph.ingest_parsed_note(parsed)
            self.vectors.upsert_note(
                parsed.node.id,
                parsed.node.title,
                parsed.content,
                {"path": parsed.node.path, "type": parsed.node.note_type},
            )
            notes_indexed += 1

        notes_deleted = 0
        for note_id in existing.keys() - seen_ids:
            self.graph.delete_note(note_id)
            self.vectors.delete_note(note_id)
            notes_deleted += 1

        id_map = self._build_id_map(parsed_notes)
        links_created = self._rebuild_links(parsed_notes, id_map)

        return {
            "notes_indexed": notes_indexed,
            "notes_skipped": notes_skipped,
            "notes_deleted": notes_deleted,
            "links_created": links_created,
            "vault_path": str(self.vault_root),
            "incremental": incremental,
        }

    def _build_id_map(self, parsed_notes: list[ParsedNote]) -> dict[str, str]:
        id_map: dict[str, str] = {}
        for parsed in parsed_notes:
            note = parsed.node
            id_map[note.id.lower()] = note.id
            id_map[note.title.lower()] = note.id
            id_map[note.title.lower().replace(" ", "-")] = note.id
            id_map[note.path.lower().removesuffix(".md")] = note.id
            for alias in note.aliases:
                id_map[alias.lower()] = note.id
                id_map[alias.lower().replace(" ", "-")] = note.id
        return id_map

    def _resolve_target(self, raw: str, id_map: dict[str, str]) -> str | None:
        raw = raw.strip()
        target_id = id_map.get(raw.lower()) or id_map.get(raw.lower().replace(" ", "-"))
        if target_id:
            return target_id
        resolved = resolve_link_target(raw, self.vault_root)
        if resolved and resolved.lower() in id_map:
            return id_map[resolved.lower()]
        if resolved and self.graph.get_note(resolved):
            return resolved
        return None

    def _rebuild_links(self, parsed_notes: list[ParsedNote], id_map: dict[str, str]) -> int:
        links_created = 0
        for parsed in parsed_notes:
            self.graph.delete_edges_of_type(parsed.node.id, EdgeType.LINKS_TO)
            for link in parsed.wikilinks + parsed.markdown_links:
                target_id = self._resolve_target(link, id_map)
                if not target_id:
                    continue
                self.graph.add_link(parsed.node.id, target_id)
                links_created += 1
        return links_created

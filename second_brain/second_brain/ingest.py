"""Vault ingestion pipeline."""

from __future__ import annotations

from pathlib import Path

from second_brain.config import Config
from second_brain.graph import KnowledgeGraph
from second_brain.parser import discover_notes, parse_note_file, resolve_link_target
from second_brain.vector_store import VectorStore


class VaultIngester:
    def __init__(self, config: Config):
        self.config = config
        config.ensure_dirs()
        self.graph = KnowledgeGraph(config.graph_db_path)
        self.vectors = VectorStore(config.chroma_path, config.embedding_model)
        self.vault_root = config.vault_path

    def index_vault(self, clean: bool = False) -> dict:
        if clean:
            self.graph.wipe()
            self.vectors.wipe()

        notes_indexed = 0
        links_created = 0
        parsed_notes: list[tuple] = []

        for path in discover_notes(self.vault_root):
            parsed = parse_note_file(path, self.vault_root)
            if not parsed:
                continue
            self.graph.ingest_parsed_note(parsed)
            self.vectors.upsert_note(
                parsed.node.id,
                parsed.node.title,
                parsed.content,
                {"path": parsed.node.path, "type": parsed.node.note_type},
            )
            parsed_notes.append((parsed, path))
            notes_indexed += 1

        id_map: dict[str, str] = {}
        for parsed, _ in parsed_notes:
            note = parsed.node
            id_map[note.id.lower()] = note.id
            id_map[note.title.lower()] = note.id
            id_map[note.title.lower().replace(" ", "-")] = note.id
            id_map[note.path.lower().removesuffix(".md")] = note.id
            for alias in note.aliases:
                id_map[alias.lower()] = note.id
                id_map[alias.lower().replace(" ", "-")] = note.id

        for parsed, _ in parsed_notes:
            all_links = parsed.wikilinks + parsed.markdown_links
            for link in all_links:
                raw = link.strip()
                target_id = id_map.get(raw.lower()) or id_map.get(
                    raw.lower().replace(" ", "-")
                )
                if not target_id:
                    resolved = resolve_link_target(raw, self.vault_root)
                    if resolved and resolved.lower() in id_map:
                        target_id = id_map[resolved.lower()]
                    elif resolved and self.graph.get_note(resolved):
                        target_id = resolved
                if not target_id:
                    continue
                self.graph.add_link(parsed.node.id, target_id)
                links_created += 1

        return {
            "notes_indexed": notes_indexed,
            "links_created": links_created,
            "vault_path": str(self.vault_root),
        }

    def update_vault(self) -> dict:
        return self.index_vault(clean=False)

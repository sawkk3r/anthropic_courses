"""Regression tests for ingest incremental, suggest_links id resolution, and vector wipe."""

from __future__ import annotations

import shutil
from pathlib import Path

import second_brain.mcp_server as mcp
from second_brain.config import Config
from second_brain.graph import KnowledgeGraph
from second_brain.ingest import VaultIngester
from second_brain.query import QueryEngine, format_note_xml
from second_brain.vector_store import VectorStore

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_VAULT = ROOT / "vault"


def _config_for(tmp_path: Path, vault: Path) -> Config:
    data = tmp_path / "data"
    data.mkdir()
    return Config(
        vault_path=vault,
        data_dir=data,
        graph_db_path=data / "graph.db",
        chroma_path=data / "chroma",
    )


def _copy_sample_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    shutil.copytree(SAMPLE_VAULT, vault)
    return vault


def test_update_vault_skips_unchanged_and_deletes_removed(tmp_path: Path) -> None:
    vault = _copy_sample_vault(tmp_path)
    config = _config_for(tmp_path, vault)
    ingester = VaultIngester(config)

    first = ingester.index_vault(clean=True)
    assert first["notes_indexed"] == 7
    assert first["notes_skipped"] == 0
    assert first["incremental"] is False

    noop = ingester.update_vault()
    assert noop["incremental"] is True
    assert noop["notes_skipped"] == 7
    assert noop["notes_indexed"] == 0
    assert noop["notes_deleted"] == 0
    assert noop["links_created"] >= 1

    (vault / "concepts" / "semantic-search.md").write_text(
        (vault / "concepts" / "semantic-search.md").read_text(encoding="utf-8")
        + "\n\nEdited locally.\n",
        encoding="utf-8",
    )
    (vault / "daily" / "orphan-note.md").unlink()
    (vault / "inbox").mkdir(exist_ok=True)
    (vault / "inbox" / "new-note.md").write_text(
        "---\ntitle: New Note\n---\n\n# New Note\n\nFresh file.\n",
        encoding="utf-8",
    )

    delta = ingester.update_vault()
    assert delta["notes_indexed"] == 2
    assert delta["notes_deleted"] == 1
    assert delta["notes_skipped"] == 5

    graph = KnowledgeGraph(config.graph_db_path)
    assert graph.get_note("daily/orphan-note") is None
    assert graph.get_note("inbox/new-note") is not None
    assert graph.get_note("concepts/semantic-search") is not None


def test_suggest_links_resolves_title_to_id(tmp_path: Path) -> None:
    vault = _copy_sample_vault(tmp_path)
    config = _config_for(tmp_path, vault)
    ingester = VaultIngester(config)
    ingester.index_vault(clean=True)

    engine = QueryEngine(ingester.graph, ingester.vectors, vault)
    by_id = engine.suggest_links("concepts/second-brain", limit=5)
    by_title = engine.suggest_links("Second Brain", limit=5)

    assert by_id, "expected semantic neighbors for the seed note"
    assert {h["id"] for h in by_id} == {h["id"] for h in by_title}
    assert "concepts/second-brain" not in {h["id"] for h in by_title}


def test_vector_store_usable_after_wipe_on_same_instance(tmp_path: Path) -> None:
    vs = VectorStore(tmp_path / "chroma")
    vs.upsert_note("a", "Alpha", "cats and dogs in a garden")
    vs.wipe()
    vs.upsert_note("b", "Beta", "knowledge graphs for personal notes")
    hits = vs.search("knowledge graphs")
    assert hits
    assert hits[0]["id"] == "b"


def test_mcp_rebind_after_clean_index(tmp_path: Path, monkeypatch) -> None:
    vault = _copy_sample_vault(tmp_path)
    config = _config_for(tmp_path, vault)
    monkeypatch.setattr(mcp, "_config", config)
    monkeypatch.setattr(mcp, "_query", None)
    monkeypatch.setattr(mcp, "_trace", None)
    monkeypatch.setattr(mcp, "_session_id", None)

    graph = KnowledgeGraph(config.graph_db_path)
    vectors = VectorStore(config.chroma_path)
    mcp._bind_query(graph, vectors)
    ingester = VaultIngester(config, graph=mcp._query.graph, vectors=mcp._query.vectors)
    ingester.index_vault(clean=True)
    mcp._bind_query(ingester.graph, ingester.vectors)

    assert mcp._query is not None
    hits = mcp._query.semantic_search("personal knowledge", limit=3)
    assert hits
    assert any("second-brain" in h["id"] for h in hits)


def test_format_note_xml_wraps_id_and_body() -> None:
    xml = format_note_xml("concepts/graph-rag", 'Graph "RAG"', "hello ]]>")
    assert '<note id="concepts/graph-rag"' in xml
    assert "Graph &quot;RAG&quot;" in xml
    assert "CDATA" in xml


def test_full_index_without_clean_deletes_missing_files(tmp_path: Path) -> None:
    vault = _copy_sample_vault(tmp_path)
    config = _config_for(tmp_path, vault)
    ingester = VaultIngester(config)
    ingester.index_vault(clean=True)
    (vault / "daily" / "orphan-note.md").unlink()
    result = ingester.index_vault(clean=False)
    assert result["notes_deleted"] == 1
    assert ingester.graph.get_note("daily/orphan-note") is None

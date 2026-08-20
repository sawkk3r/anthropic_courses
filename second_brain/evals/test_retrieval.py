"""Retrieval quality evals for second brain."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from second_brain.config import Config
from second_brain.graph import KnowledgeGraph
from second_brain.ingest import VaultIngester
from second_brain.query import QueryEngine
from second_brain.vector_store import VectorStore


def load_cases() -> list[dict]:
    cases_path = Path(__file__).parent / "eval_cases.yaml"
    with cases_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data["cases"]


def run_evals() -> dict:
    config = Config.from_env()
    config.vault_path = ROOT / "vault"
    config.data_dir = ROOT / ".second_brain_data_test"
    config.graph_db_path = config.data_dir / "graph.db"
    config.chroma_path = config.data_dir / "chroma"
    config.ensure_dirs()

    ingester = VaultIngester(config)
    ingester.index_vault(clean=True)

    graph = KnowledgeGraph(config.graph_db_path)
    vectors = VectorStore(config.chroma_path, config.embedding_model)
    engine = QueryEngine(graph, vectors, config.vault_path)

    cases = load_cases()
    results = []
    passed = 0

    for case in cases:
        case_id = case["id"]
        case_type = case["type"]
        ok = False
        detail = {}

        if case_type == "graph_query":
            result = engine.query_knowledge_graph(case["question"])
            found_ids = {r.get("id", r.get("title", "")).lower() for r in result.get("results", [])}
            expected = {e.lower() for e in case["expected_notes"]}
            ok = bool(expected & found_ids) or (
                case.get("min_count") is not None
                and result.get("count", 0) >= case["min_count"]
            )
            detail = {"found": list(found_ids), "expected": list(expected), "query_type": result.get("query_type")}

        elif case_type == "semantic_search":
            hits = engine.semantic_search(case["query"], limit=case.get("limit", 5))
            found_ids = {r["id"].lower() for r in hits}
            expected = {e.lower() for e in case["expected_notes"]}
            ok = bool(expected & found_ids)
            if ok and case.get("max_rank"):
                ranks = [
                    i for i, r in enumerate(hits, 1) if r["id"].lower() in expected
                ]
                ok = bool(ranks) and min(ranks) <= case["max_rank"]
            detail = {
                "found": list(found_ids),
                "expected": list(expected),
                "top": hits[:3],
                "recall_at_k": ok,
            }

        elif case_type == "orphans":
            orphans = engine.find_orphans()
            orphan_ids = {o["id"].lower() for o in orphans}
            expected = {e.lower() for e in case["expected_notes"]}
            ok = expected <= orphan_ids
            detail = {"orphans": list(orphan_ids)}

        elif case_type == "neighborhood":
            hood = engine.get_neighborhood(case["note_id"], hops=case.get("hops", 1))
            note_ids = {n["id"].lower() for n in hood.get("notes", [])}
            expected = {e.lower() for e in case["expected_notes"]}
            ok = expected <= note_ids
            detail = {"neighborhood": list(note_ids)}

        elif case_type == "get_note":
            note = engine.get_note_detail(case["note_id"])
            ok = note is not None and case.get("contains", "") in (note.get("content") or "")
            if ok and note is not None:
                ok = f'<note id="{note["id"]}"' in (note.get("xml") or "")
            detail = {"found": note is not None}

        elif case_type == "suggest_links":
            hits = engine.suggest_links(case["note_id"], limit=case.get("limit", 5))
            found_ids = {r["id"].lower() for r in hits}
            ok = len(hits) >= case.get("min_count", 1)
            unexpected = {e.lower() for e in case.get("unexpected_notes", [])}
            if unexpected:
                ok = ok and not (unexpected & found_ids)
            detail = {"suggestions": list(found_ids)}

        if ok:
            passed += 1
        results.append({"id": case_id, "passed": ok, "detail": detail})

    return {
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "results": results,
    }


if __name__ == "__main__":
    import json

    summary = run_evals()
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    sys.exit(0 if summary["failed"] == 0 else 1)

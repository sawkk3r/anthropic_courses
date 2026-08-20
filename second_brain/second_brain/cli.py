"""CLI for second brain."""

from __future__ import annotations

import argparse
import json

from second_brain.config import Config
from second_brain.ingest import VaultIngester
from second_brain.graph import KnowledgeGraph
from second_brain.query import QueryEngine
from second_brain.vector_store import VectorStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Second Brain — local knowledge graph")
    sub = parser.add_subparsers(dest="command")

    idx = sub.add_parser("index", help="Index vault into graph + vectors")
    idx.add_argument("--clean", action="store_true", help="Wipe existing data first")
    idx.add_argument("--vault", type=str, help="Vault path override")

    sub.add_parser("update", help="Incremental vault update")

    q = sub.add_parser("query", help="Query knowledge graph")
    q.add_argument("question", type=str)

    s = sub.add_parser("search", help="Semantic search")
    s.add_argument("query", type=str)
    s.add_argument("--limit", type=int, default=5)

    g = sub.add_parser("get", help="Get note by id/title")
    g.add_argument("note_id", type=str)

    sub.add_parser("orphans", help="List orphan notes")

    args = parser.parse_args()
    config = Config.from_env()
    if hasattr(args, "vault") and args.vault:
        config.vault_path = __import__("pathlib").Path(args.vault).resolve()

    config.ensure_dirs()
    graph = KnowledgeGraph(config.graph_db_path)
    vectors = VectorStore(config.chroma_path, config.embedding_model)
    engine = QueryEngine(graph, vectors, config.vault_path)

    if args.command == "index":
        result = VaultIngester(config).index_vault(clean=args.clean)
        print(json.dumps(result, indent=2))
    elif args.command == "update":
        result = VaultIngester(config).update_vault()
        print(json.dumps(result, indent=2))
    elif args.command == "query":
        print(json.dumps(engine.query_knowledge_graph(args.question), indent=2, ensure_ascii=False))
    elif args.command == "search":
        print(json.dumps(engine.semantic_search(args.query, args.limit), indent=2, ensure_ascii=False))
    elif args.command == "get":
        print(json.dumps(engine.get_note_detail(args.note_id), indent=2, ensure_ascii=False))
    elif args.command == "orphans":
        print(json.dumps(engine.find_orphans(), indent=2, ensure_ascii=False))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

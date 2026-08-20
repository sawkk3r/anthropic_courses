"""Configuration for second brain."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    vault_path: Path
    data_dir: Path
    graph_db_path: Path
    chroma_path: Path
    embedding_model: str = "all-MiniLM-L6-v2"
    cypher_provider: str | None = None
    cypher_model: str | None = None
    cypher_api_key: str | None = None

    @classmethod
    def from_env(cls) -> "Config":
        vault = Path(os.environ.get("VAULT_PATH", "./vault")).resolve()
        data = Path(os.environ.get("DATA_DIR", "./.second_brain_data")).resolve()
        return cls(
            vault_path=vault,
            data_dir=data,
            graph_db_path=Path(
                os.environ.get("GRAPH_PATH", str(data / "graph.db"))
            ).resolve(),
            chroma_path=Path(
                os.environ.get("CHROMA_PATH", str(data / "chroma"))
            ).resolve(),
            embedding_model=os.environ.get(
                "EMBEDDING_MODEL", "all-MiniLM-L6-v2"
            ),
            cypher_provider=os.environ.get("CYPHER_PROVIDER"),
            cypher_model=os.environ.get("CYPHER_MODEL"),
            cypher_api_key=os.environ.get("CYPHER_API_KEY"),
        )

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_path.mkdir(parents=True, exist_ok=True)

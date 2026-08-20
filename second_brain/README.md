# Second Brain — Local Knowledge Graph

Second brain local inspirado em [code-graph-rag](https://github.com/vitali87/code-graph-rag): grafo relacional + busca semântica + MCP para agentes.

## Arquitetura

```
Markdown vault → Parser → SQLite graph + ChromaDB vectors
                              ↑
                    MCP server (Cursor / Claude Code)
```

## Instalação

```bash
cd second_brain
pip install -e ".[dev]"
```

## Uso via CLI

```bash
export VAULT_PATH="$(pwd)/vault"
export DATA_DIR="$(pwd)/.second_brain_data"

# Indexar vault
second-brain index --clean

# Consultar grafo
second-brain query "What notes link to Second Brain?"

# Busca semântica
second-brain search "knowledge graph retrieval"

# Incremental vault update
second-brain update

# Notas órfãs
second-brain orphans
```

## MCP no Cursor

Adicione ao `.cursor/mcp.json` (paths absolutos):

```json
{
  "mcpServers": {
    "second-brain": {
      "command": "python",
      "args": ["-m", "second_brain.mcp_server"],
      "env": {
        "VAULT_PATH": "/caminho/absoluto/second_brain/vault",
        "DATA_DIR": "/caminho/absoluto/second_brain/.second_brain_data"
      }
    }
  }
}
```

Depois de configurar, indexe o vault:

```
> Use index_vault with clean=true
```

## Ferramentas MCP

| Tool | Descrição |
|------|-----------|
| `index_vault` | Indexação completa (opção `clean` para wipe) |
| `update_vault` | Sync incremental: skip por `content_hash`, apaga notas removidas do disco |
| `query_knowledge_graph` | Consulta relacional em EN/PT |
| `semantic_search` | Busca por intenção + `context_xml` |
| `get_note` | Conteúdo + backlinks + tags + campo `xml` |
| `get_neighborhood` | Blast radius N-hop |
| `find_orphans` | Notas isoladas (candidatos) |
| `suggest_links` | Candidatos semânticos; aceita id ou título |
| `record_access` | Trace de sessão (`read` / `edit` / `search` / `suggest`) |

## Evals

```bash
cd second_brain
python3 evals/test_retrieval.py
pytest tests/test_quick_wins.py
```

## Regras para agentes

Ver [`.cursor/rules/second-brain.mdc`](../.cursor/rules/second-brain.mdc) — o agente deve consultar o grafo antes de sintetizar ou editar notas.

## Schema

Documentação completa em [`docs/schema.md`](docs/schema.md).

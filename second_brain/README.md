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
| `index_vault` | Indexa vault no grafo + vetores |
| `update_vault` | Atualização incremental |
| `query_knowledge_graph` | Consulta relacional em NL |
| `semantic_search` | Busca por intenção |
| `get_note` | Conteúdo + backlinks + tags |
| `get_neighborhood` | Blast radius N-hop |
| `find_orphans` | Notas isoladas |
| `suggest_links` | Candidatos sem link explícito |
| `record_access` | Trace de sessão |

## Evals

```bash
cd second_brain
python3 evals/test_retrieval.py
```

## Regras para agentes

Ver [`.cursor/rules/second-brain.mdc`](../.cursor/rules/second-brain.mdc) — o agente deve consultar o grafo antes de sintetizar ou editar notas.

## Schema

Documentação completa em [`docs/schema.md`](docs/schema.md).

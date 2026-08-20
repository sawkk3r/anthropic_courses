# Handoff — Second Brain Graph RAG + Anthropic Courses

Documento para continuar o trabalho num **agente local** (Cursor Desktop com a pasta aberta).  
Gerado pelo Cloud Agent: https://cursor.com/agents/bc-01a01e8a-e7ab-7b76-b8b8-985e374d31d5  
Data de referência: 2026-08-20.

---

## 1. Repositórios e links

| O quê | URL |
|-------|-----|
| **Repo de trabalho (fork/cursos + second_brain)** | https://github.com/sawkk3r/anthropic_courses |
| **Branch atual** | `cursor/second-brain-graph-rag-31d5` |
| **Base** | `master` |
| **PR aberta (draft)** | https://github.com/sawkk3r/anthropic_courses/pull/1 |
| **Inspiração (referência externa, NÃO é nosso código)** | https://github.com/vitali87/code-graph-rag |
| **Docs code-graph-rag MCP** | https://docs.code-graph-rag.com/guide/mcp-server/ |
| **Agente cloud anterior (análise)** | https://cursor.com/agents/bc-01a01d00-5a15-7ed7-b99d-8117c91285b1 |
| **Este agente cloud (implementação)** | https://cursor.com/agents/bc-01a01e8a-e7ab-7b76-b8b8-985e374d31d5 |

### Como abrir no Desktop

```bash
git clone https://github.com/sawkk3r/anthropic_courses.git
cd anthropic_courses
git fetch origin
git checkout cursor/second-brain-graph-rag-31d5
```

No Cursor: **File → Open Folder** → pasta `anthropic_courses` (ou só `second_brain` se preferires workspace mínimo).

O segundo brain **não é um repo separado**: vive em `second_brain/` dentro de `anthropic_courses` nesta branch.

---

## 2. Contexto da conversa (o que pedimos / o que aconteceu)

1. Utilizador pediu análise de **code-graph-rag** para um projeto local de **second brain** (PKM).
2. Primeira tentativa cloud montou o código mas **não commitou** — o trabalho perdeu-se.
3. “Tente novamente” → este agente restaurou o código a partir do transcript, commitou, abriu PR, instalou deps e passou evals **7/7**.
4. Depois: “verifique o second brain e como aprimorar com os conhecimentos deste repositório (cursos Anthropic)”.
5. Também: como anexar pasta no Cloud Agent (só ficheiros) → handoff para agente **local** com a pasta aberta.

Objetivo do produto: vault Markdown/Obsidian → grafo + busca semântica → MCP para Cursor/Claude, inspirado nos **padrões** do code-graph-rag (não usar `cgr` em cima de notas).

---

## 3. Arquitetura atual (`second_brain/`)

```
Markdown/Obsidian vault
  → parser (wikilinks, frontmatter)
  → SQLite knowledge graph
  → ChromaDB + sentence-transformers (all-MiniLM-L6-v2)
  → CLI (`second-brain`) + MCP (`second-brain-mcp`)
  → regras Cursor (consultar grafo antes de sintetizar)
```

### Mapeamento code-graph-rag → second brain

| code-graph-rag | Second brain |
|----------------|--------------|
| Function / Class / Module | Note / Concept / Tag / Project |
| CALLS / INHERITS | LINKS_TO / MENTIONS / TAGGED_WITH |
| Memgraph + Qdrant | SQLite + Chroma (local, sem Docker) |
| `cgr trace` | access log / co-acesso (`trace.py`) |
| MCP `query_code_graph` | MCP `query_knowledge_graph` + `get_neighborhood` |

### Ficheiros-chave

```
second_brain/
  README.md
  pyproject.toml
  docs/schema.md
  evals/{eval_cases.yaml,test_retrieval.py}
  vault/                          # vault de exemplo
  second_brain/
    parser.py, graph.py, vector_store.py, ingest.py
    query.py, mcp_server.py, cli.py, trace.py, config.py, schema.py

.cursor/mcp.json
.cursor/rules/second-brain.mdc
```

### Tools MCP (9)

`index_vault`, `update_vault`, `query_knowledge_graph`, `semantic_search`, `get_note`, `get_neighborhood`, `find_orphans`, `suggest_links`, `record_access`

### Validação já feita neste ambiente

```bash
cd second_brain
pip install -e ".[dev]"
export VAULT_PATH="$(pwd)/vault" DATA_DIR="$(pwd)/.second_brain_data"
second-brain index --clean    # 7 notas, 13 links
python3 evals/test_retrieval.py   # 7/7 passed
```

Commits na branch:

- `e699785` — Add local second brain with knowledge graph and MCP  
- `9848184` — Fix wikilink title resolution and tagged query matching  

---

## 4. Cursos Anthropic neste repo (fonte de aprimoramento)

Ordem sugerida pelo README raiz:

1. `anthropic_api_fundamentals/`
2. `prompt_engineering_interactive_tutorial/`
3. `real_world_prompting/`
4. `prompt_evaluations/`
5. `tool_use/`

### O que aplicar ao second brain (prioridade)

| Prioridade | Do curso | Ação no second brain |
|------------|----------|----------------------|
| Alta | tool_use — schemas ricos, when-to-use | Melhorar descriptions/`enum`s em `mcp_server.py` |
| Alta | prompt eng. — anti-alucinação, quotes, “não sei” | Expandir `.cursor/rules/second-brain.mdc` |
| Alta | prompt_evaluations — code grading + ciclo eval | Expandir `evals/` (recall@k, casos PT) |
| Alta | real_world_prompting — XML + docs-first | Formatar contexto `<note id="…">` antes da pergunta |
| Média | tool_use — structured output | Extração de tags/links no ingest |
| Baixa | streaming, vision, promptfoo multi-model | Evitar por agora |

**Não copiar:** chatbots de suporte/SMS, KB inteira no system prompt, juízes LLM caros em CI.

---

## 5. Gaps conhecidos (próximo trabalho)

Ordenados por impacto:

1. **Stale VectorStore no MCP** após `index_vault(clean=true)` — reinit `_query` / vectors em `mcp_server.py`
2. **`suggest_links`** deve usar `note["id"]` resolvido, não o argumento cru (`query.py`)
3. **Ingest incremental real** — usar `content_hash`, skip inalteradas, apagar notas removidas do disco; hoje `update_vault` = reindex full sem wipe
4. **Rules + tool descriptions** estilo cursos Anthropic
5. **Evals mais fortes** (pytest, recall@k, casos PT, regressão de wipe/incremental)
6. **Watch mode** — `watchdog` está em deps mas não usado
7. **NL→query** — só regex em `QueryEngine.TEMPLATES`; `CYPHER_*` em config não usado
8. Chunking por secção + retrieval híbrido (FTS + vector) — fase 2

Quick wins sugeridos primeiro: (1), (2), (4), e um `update_vault` mínimo com hash.

---

## 6. Prompt sugerido para o novo agente local

Copia/cola no Agent local após abrir a pasta:

```
Lê HANDOFF.md na raiz do repo e second_brain/README.md.

Contexto: estamos a construir um second brain local (grafo SQLite + Chroma + MCP)
inspirado em code-graph-rag, dentro deste repo anthropic_courses na branch
cursor/second-brain-graph-rag-31d5 (PR #1).

Próxima tarefa: implementar os quick wins do HANDOFF §5:
1) reinit do VectorStore/QueryEngine no MCP após index/wipe
2) fix suggest_links com note["id"]
3) ingest incremental mínimo com content_hash + delete de notas removidas
4) melhorar .cursor/rules/second-brain.mdc e descriptions MCP com padrões dos cursos
   tool_use / prompt_engineering / real_world_prompting / prompt_evaluations

Valida com:
  cd second_brain && pip install -e ".[dev]"
  export VAULT_PATH="$(pwd)/vault" DATA_DIR="$(pwd)/.second_brain_data"
  second-brain index --clean
  python3 evals/test_retrieval.py

Não substituas o stack por Memgraph/Docker. Mantém SQLite+Chroma local.
```

---

## 7. Notas para o utilizador (Vitor)

- No telemóvel/Cloud Agent **não dá para anexar pasta inteira** — só ficheiros/zip; por isso o handoff para Desktop.
- Se o vault “de verdade” (Obsidian) estiver noutra pasta do PC: abre essa pasta no Desktop **ou** aponta `VAULT_PATH` / `.cursor/mcp.json` para o path absoluto do vault.
- O fork `sawkk3r/anthropic_courses` contém os cursos + o pacote `second_brain/`; o upstream original dos cursos é Anthropic (`anthropics/courses`), mas o trabalho nosso está neste fork/branch.

---

## 8. Checklist rápido do agente local

- [ ] Checkout `cursor/second-brain-graph-rag-31d5`
- [ ] Ler este `HANDOFF.md` + `second_brain/docs/schema.md`
- [ ] Correr evals 7/7 como baseline
- [ ] Implementar quick wins §5
- [ ] Commit/push na mesma branch (ou nova `cursor/...` se preferires)
- [ ] Atualizar PR #1

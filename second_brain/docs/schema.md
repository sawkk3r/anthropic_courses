# Second Brain — Schema de Auditoria

## Fontes suportadas

| Fonte | Formato | Status |
|-------|---------|--------|
| Notas Markdown | `.md`, `.markdown` | Suportado |
| Frontmatter YAML | tags, aliases, type, project, source | Suportado |
| Wiki-links Obsidian | `[[nota]]`, `[[nota\|alias]]` | Suportado |
| Links Markdown | `[texto](arquivo.md)` | Suportado |
| PDFs | — | Não suportado (fase futura) |
| Código-fonte | — | Usar code-graph-rag em paralelo |

## Vault de exemplo

Localização: [`vault/`](vault/)

- 5 notas de conceito interligadas
- 1 nota órfã (`daily/orphan-note.md`)
- 1 nota de projeto

## Schema de nós

```
Note     {id, title, path, note_type, created, updated, aliases, content_hash}
Tag      {name}
Concept  {name}
Project  {name}
Source   {id, name, url}
Section  {id via edge metadata}
```

## Schema de arestas

```
(:Note)-[:LINKS_TO]->(:Note)
(:Note)-[:TAGGED_WITH]->(:Tag)
(:Note)-[:MENTIONS]->(:Concept)
(:Note)-[:PART_OF]->(:Project)
(:Note)-[:DERIVED_FROM]->(:Source)
(:Note)-[:HAS_SECTION]->(:Section)
(:Note)-[:ACCESSED_WITH]->(:Note)    # trace layer
(:Note)-[:EVIDENCE_FOR]->(:Note)      # reservado para highlights
```

## Armazenamento

- **Grafo:** SQLite em `.second_brain_data/graph.db`
- **Vetores:** ChromaDB em `.second_brain_data/chroma`
- **Embeddings:** `all-MiniLM-L6-v2` (local via sentence-transformers)
- **Incremental:** `content_hash` é SHA-256 (16 hex) do ficheiro completo, incluindo frontmatter. `update_vault` salta hashes iguais e apaga notas que já não existem no disco.

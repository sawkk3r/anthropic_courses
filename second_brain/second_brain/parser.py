"""Markdown/Obsidian note parser."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import frontmatter

from second_brain.schema import NoteNode, ParsedNote

WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")
MARKDOWN_LINK_RE = re.compile(r"(?<!\!)\[([^\]]*)\]\(([^)]+)\)")
HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)


def _slug_from_path(path: Path, vault_root: Path) -> str:
    rel = path.relative_to(vault_root)
    return str(rel.with_suffix("")).replace("\\", "/")


def _title_from_content(content: str, fallback: str) -> str:
    match = HEADING_RE.search(content)
    if match:
        return match.group(1).strip()
    return fallback


def _content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def parse_note_file(path: Path, vault_root: Path) -> ParsedNote | None:
    if path.suffix.lower() not in {".md", ".markdown"}:
        return None

    raw = path.read_text(encoding="utf-8")
    post = frontmatter.loads(raw)
    meta = post.metadata or {}
    content = post.content or ""

    slug = _slug_from_path(path, vault_root)
    stem_title = path.stem.replace("-", " ").replace("_", " ").title()
    title = meta.get("title") or _title_from_content(content, stem_title)

    aliases = meta.get("aliases", [])
    if isinstance(aliases, str):
        aliases = [aliases]

    tags = meta.get("tags", [])
    if isinstance(tags, str):
        tags = [tags]

    concepts = meta.get("concepts", [])
    if isinstance(concepts, str):
        concepts = [concepts]

    note_type = meta.get("type", "note")
    project = meta.get("project")
    source = meta.get("source")
    source_url = meta.get("source_url") or meta.get("url")

    wikilinks = [m.group(1).strip() for m in WIKILINK_RE.finditer(content)]
    md_links: list[str] = []
    for match in MARKDOWN_LINK_RE.finditer(content):
        target = match.group(2).strip()
        if not target.startswith(("http://", "https://", "#")):
            md_links.append(target.removesuffix(".md"))

    sections = [m.group(1).strip() for m in HEADING_RE.finditer(content)]

    node = NoteNode(
        id=slug,
        title=title,
        path=str(path.relative_to(vault_root)),
        note_type=note_type,
        created=str(meta.get("created", "")) or None,
        updated=str(meta.get("updated", "")) or None,
        aliases=list(aliases),
        # Hash the full file so frontmatter-only edits also trigger reindex.
        content_hash=_content_hash(raw),
    )

    return ParsedNote(
        node=node,
        content=content,
        wikilinks=wikilinks,
        markdown_links=md_links,
        tags=list(tags),
        concepts=list(concepts),
        project=project,
        source=source,
        source_url=source_url,
        sections=sections,
    )


def discover_notes(vault_root: Path) -> list[Path]:
    return sorted(
        p
        for p in vault_root.rglob("*")
        if p.is_file() and p.suffix.lower() in {".md", ".markdown"}
    )


def resolve_link_target(target: str, vault_root: Path) -> str | None:
    """Resolve wikilink target to note id (slug)."""
    target = target.strip()
    if not target:
        return None

    candidates = [
        vault_root / f"{target}.md",
        vault_root / target / "index.md",
        vault_root / f"{target}.markdown",
    ]
    for candidate in candidates:
        if candidate.exists():
            return _slug_from_path(candidate, vault_root)

    target_lower = target.lower()
    for path in discover_notes(vault_root):
        slug = _slug_from_path(path, vault_root)
        if (
            slug.lower() == target_lower
            or path.stem.lower() == target_lower.replace(" ", "-")
            or path.stem.lower() == target_lower.replace(" ", "_")
        ):
            return slug
    return target.replace(" ", "-").lower()

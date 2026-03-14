"""
BrainDock research import helper.

Normalizes an externally-sourced markdown file for import into the vault:
  - Extracts or generates frontmatter
  - Assigns a new brain_id (or preserves an existing one)
  - Sets type=research, source=external
  - Detects a title from frontmatter or the first # heading
  - Suggests a path under Brain/Research/
  - Detects obvious wikilinks to existing notes based on title mention and keyword overlap
  - Inserts a ## Summary placeholder if not present

No I/O is performed — the Obsidian plugin writes the result to the vault.
Designed to work with Perplexity markdown exports and similar tools.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel

from .id_gen import new_brain_id
from .models import NoteSnapshot
from .note_writer import sanitize_title

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_H1_RE          = re.compile(r"^#\s+(.+)$", re.MULTILINE)


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class SuggestedLink(BaseModel):
    note_path: str
    title: str
    reason: str


class ImportResult(BaseModel):
    brain_id: str
    title: str
    note_path: str              # suggested vault-relative path
    normalized_content: str     # full note content ready to write to the vault
    suggested_links: List[SuggestedLink] = []
    source_url: Optional[str] = None
    warnings: List[str] = []
    linked_note_paths: List[str] = []


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def import_research_markdown(
    raw_content: str,
    existing_notes: List[NoteSnapshot],
    brain_root: str = "Brain",
    source_url: Optional[str] = None,
    source_label: Optional[str] = None,
) -> ImportResult:
    """
    Normalize *raw_content* for import as a research note.

    Args:
        raw_content:    Raw markdown (with or without YAML frontmatter).
        existing_notes: Current vault snapshots — used for link suggestions.
        brain_root:     Vault sub-folder managed by BrainDock.
        source_url:     Optional URL of the original source.
        source_label:   Optional human label (e.g. "Perplexity export").

    Returns:
        ImportResult with normalized content and suggested links.
    """
    warnings: List[str] = []
    existing_fm = _parse_frontmatter(raw_content)
    body        = _extract_body(raw_content)

    # Detect title: frontmatter → first # heading → fallback
    title = (
        existing_fm.get("title", "").strip()
        or _detect_h1(body)
        or "Imported Research"
    )

    # Brain ID: keep existing if valid, otherwise generate
    brain_id = existing_fm.get("brain_id") or new_brain_id()

    source_field = source_label or existing_fm.get("source") or "external"
    detected_source_url = source_url or existing_fm.get("source_url")
    now_iso      = _now_iso()

    # Build normalised frontmatter
    fm_lines = [
        "---",
        f"brain_id: {brain_id}",
        "type: research",
        f'title: "{title}"',
        "status: active",
        f"source: {source_field}",
        f"created_at: {now_iso}",
        f"updated_at: {now_iso}",
        f"imported_at: {now_iso}",
        "tags: []",
        "sync_state: unsynced",
        "summary: one-paragraph synthesis",
    ]
    if detected_source_url:
        fm_lines.append(f"source_url: {detected_source_url}")
    fm_lines.append("---")

    # Ensure a ## Summary section exists
    body_stripped = body.strip()
    if "## Summary" not in body_stripped and "## summary" not in body_stripped.lower():
        body_stripped = "## Summary\n\n_Add a one-paragraph synthesis here._\n\n" + body_stripped

    normalized_content = "\n".join(fm_lines) + "\n\n" + body_stripped + "\n"

    # Suggested vault path
    safe_title = sanitize_title(title)
    note_path  = f"{brain_root}/Research/{safe_title}.md"

    # Suggest links to existing notes whose titles appear in the import text
    suggested_links = _suggest_links(title + " " + body, existing_notes)
    if suggested_links:
        linked_block = "\n".join(
            ["" , "## Related BrainDock Notes", ""]
            + [
                f"- [[{link.note_path.replace('.md', '')}|{link.title}]]"
                for link in suggested_links
            ]
        )
        if "## Related BrainDock Notes" not in normalized_content:
            normalized_content = normalized_content.rstrip() + "\n" + linked_block + "\n"

    return ImportResult(
        brain_id=brain_id,
        title=title,
        note_path=note_path,
        normalized_content=normalized_content,
        suggested_links=suggested_links,
        source_url=detected_source_url,
        warnings=warnings,
        linked_note_paths=[link.note_path for link in suggested_links],
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_frontmatter(text: str) -> dict:
    """Extract YAML frontmatter as a raw string-value dict."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}
    fm: dict = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            fm[key.strip()] = value.strip().strip('"')
    return fm


def _extract_body(text: str) -> str:
    """Return the content after the frontmatter block, or the whole text."""
    match = _FRONTMATTER_RE.match(text)
    return text[match.end():] if match else text


def _detect_h1(body: str) -> Optional[str]:
    m = _H1_RE.search(body)
    return m.group(1).strip() if m else None


def _suggest_links(text: str, notes: List[NoteSnapshot]) -> List[SuggestedLink]:
    """Return existing notes whose titles appear verbatim or overlap strongly."""
    text_lower = text.lower()
    suggestions: List[SuggestedLink] = []
    query_tokens = _tokens(text)
    for note in notes:
        title = note.frontmatter.get("title", "").strip()
        if not title or len(title) < 4:
            continue
        title_lower = title.lower()
        title_tokens = _tokens(title)
        overlap = len(query_tokens & title_tokens)
        if title_lower in text_lower or overlap >= max(2, len(title_tokens) // 2):
            reason = (
                f"Import text mentions '{title}'"
                if title_lower in text_lower
                else f"Keyword overlap with '{title}'"
            )
            suggestions.append(
                SuggestedLink(
                    note_path=note.note_path,
                    title=title,
                    reason=reason,
                )
            )
    return suggestions[:5]  # cap at 5


def _tokens(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-z0-9]+", text.lower()) if len(tok) >= 4}


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

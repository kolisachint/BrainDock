"""
Vault indexer – reads Obsidian Markdown files and builds NoteSnapshot objects.

Current implementation: basic frontmatter parsing via plain text.
TODO (Milestone 3): replace with a MetadataCache-aware snapshot builder that
     pulls rich link data from the plugin's /v1/sync/plan payload instead of
     reading the vault directly.
TODO (Milestone 3+): push snapshots into ChromaDB for semantic retrieval.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List

from .models import NoteSnapshot


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)")


def _parse_frontmatter(text: str) -> dict:
    """Extract YAML frontmatter as a raw dict (values remain as strings)."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}
    fm: dict = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            fm[key.strip()] = value.strip()
    return fm


def _extract_links(text: str) -> List[str]:
    """Return all [[wikilink]] targets found in the note body."""
    return _WIKILINK_RE.findall(text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def snapshot_vault(vault_root: Path, brain_root: str = "Brain") -> List[NoteSnapshot]:
    """
    Walk all Markdown files under *vault_root/brain_root* and return a list
    of NoteSnapshot objects.

    Args:
        vault_root: Absolute path to the Obsidian vault.
        brain_root: Sub-folder inside the vault managed by BrainDock.

    Returns:
        List of NoteSnapshot, one per .md file found.
    """
    brain_path = vault_root / brain_root
    if not brain_path.exists():
        return []

    snapshots: List[NoteSnapshot] = []
    for md_file in sorted(brain_path.rglob("*.md")):
        try:
            text = md_file.read_text(encoding="utf-8")
        except OSError:
            continue

        fm = _parse_frontmatter(text)
        links = _extract_links(text)
        rel_path = str(md_file.relative_to(vault_root))

        snapshots.append(
            NoteSnapshot(
                brain_id=fm.get("brain_id"),
                note_path=rel_path,
                frontmatter=fm,
                content=text,
                links=links,
            )
        )

    return snapshots

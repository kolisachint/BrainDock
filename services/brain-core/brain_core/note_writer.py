"""
BrainDock note writer.

Handles:
- Resolving the correct vault path for a BrainItem
- Building YAML frontmatter
- Rendering a section-based note body from a type template
- Building the full note content (frontmatter + body)
- Generating append-log entries for existing notes

This module contains pure functions and no I/O — it operates on strings only.
Actual vault writes happen in the Obsidian plugin (TypeScript).  The Python
service uses these helpers for review and next-engine note generation.

The same path-resolution and frontmatter logic is mirrored in:
  apps/obsidian-plugin/src/utils/noteWriter.ts
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from .models import BrainItem, ItemType


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

_FOLDER_MAP: dict[ItemType, str] = {
    ItemType.idea:      "Ideas",
    ItemType.research:  "Research",
    ItemType.project:   "Projects",
    ItemType.task:      "Tasks",
    ItemType.review:    "Reviews",
    ItemType.dashboard: "Dashboards",
}


def sanitize_title(title: str) -> str:
    """
    Return a safe filename stem from *title*.

    - Strips characters illegal on macOS / Windows / Linux filesystems
    - Collapses consecutive whitespace to single space
    - Trims to 80 characters
    """
    safe = re.sub(r'[\\/*?:"<>|#\[\]]', "", title)
    safe = re.sub(r"\s+", " ", safe).strip()
    return safe[:80]


def resolve_note_path(brain_root: str, item_type: ItemType, title: str) -> str:
    """
    Build the vault-relative note path for a BrainItem.

    Example:
        resolve_note_path("Brain", ItemType.idea, "Build AI workflow")
        → "Brain/Ideas/Build AI workflow.md"
    """
    folder = _FOLDER_MAP[item_type]
    filename = sanitize_title(title)
    return f"{brain_root}/{folder}/{filename}.md"


# ---------------------------------------------------------------------------
# Frontmatter
# ---------------------------------------------------------------------------


def build_frontmatter(item: BrainItem) -> str:
    """
    Render YAML frontmatter for *item*.

    Returns the full block including opening and closing `---` delimiters.
    """
    now_iso = _now_iso()
    lines = [
        "---",
        f"brain_id: {item.brain_id}",
        f"type: {item.type.value}",
        f'title: "{_escape_yaml(item.title)}"',
        f"status: {item.status.value}",
        f"source: {item.source.value}",
        f"created_at: {now_iso}",
        f"updated_at: {now_iso}",
    ]

    if item.list_name:
        lines.append(f"list_name: {item.list_name}")
    if item.reminder_id:
        lines.append(f"reminder_id: {item.reminder_id}")
    if item.due_at:
        lines.append(f"due_at: {item.due_at}")
    if item.note_path:
        lines.append(f"note_path: {item.note_path}")

    tag_list = "[" + ", ".join(item.tags) + "]" if item.tags else "[]"
    lines.append(f"tags: {tag_list}")

    link_list = "[" + ", ".join(f'"{l}"' for l in item.links) + "]" if item.links else "[]"
    lines.append(f"links: {link_list}")

    lines.append(f"sync_state: {item.sync_state.value}")
    lines.append("---")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Body templates
# ---------------------------------------------------------------------------

def build_note_body(item_type: ItemType, title: str) -> str:
    """Return a section-based markdown body for the given *item_type*."""
    if item_type == ItemType.idea:
        return _idea_body(title)
    if item_type == ItemType.research:
        return _research_body(title)
    if item_type == ItemType.project:
        return _project_body(title)
    if item_type == ItemType.task:
        return _task_body(title)
    if item_type == ItemType.review:
        return _review_body(title)
    return f"# {title}\n"


def _idea_body(title: str) -> str:
    return "\n".join([
        f"# {title}",
        "",
        "## The idea",
        "",
        "_What is this about?_",
        "",
        "## Why it matters",
        "",
        "_What problem does this solve or opportunity does it create?_",
        "",
        "## Open questions",
        "",
        "- [ ]",
        "",
        "## Next steps",
        "",
        "- [ ]",
        "",
        "## Links",
        "",
        "-",
    ])


def _research_body(title: str) -> str:
    return "\n".join([
        f"# {title}",
        "",
        "## Summary",
        "",
        "_One-paragraph synthesis of this research topic._",
        "",
        "## Findings",
        "",
        "-",
        "",
        "## Open questions",
        "",
        "- [ ]",
        "",
        "## Sources",
        "",
        "-",
        "",
        "## Decisions made",
        "",
        "-",
    ])


def _project_body(title: str) -> str:
    return "\n".join([
        f"# {title}",
        "",
        "## Goal",
        "",
        "_What does success look like?_",
        "",
        "## Context",
        "",
        "_Why does this matter now?_",
        "",
        "## Tasks",
        "",
        "- [ ]",
        "",
        "## Open questions",
        "",
        "- [ ]",
        "",
        "## Research & references",
        "",
        "-",
        "",
        "## Notes & decisions",
        "",
        "-",
    ])


def _task_body(title: str) -> str:
    return "\n".join([
        f"# {title}",
        "",
        "## Context",
        "",
        "_Why does this task exist?_",
        "",
        "## Acceptance criteria",
        "",
        "- [ ]",
        "",
        "## Notes",
        "",
        "-",
    ])


def _review_body(title: str) -> str:
    return "\n".join([
        f"# {title}",
        "",
        "## Open loops",
        "",
        "- [ ]",
        "",
        "## Suggestions",
        "",
        "_No suggestions yet._",
        "",
        "## Notes",
        "",
        "-",
    ])


# ---------------------------------------------------------------------------
# Full note assembly
# ---------------------------------------------------------------------------


def build_note_content(item: BrainItem) -> str:
    """Return the complete note string: frontmatter + blank line + body."""
    fm = build_frontmatter(item)
    body = build_note_body(item.type, item.title)
    return fm + "\n\n" + body + "\n"


def build_append_entry(text: str) -> str:
    """
    Build a timestamped log entry to append to an existing note.

    Used when Quick Capture targets a note that already exists.
    """
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"\n\n---\n*Captured {ts}*\n\n{text}\n"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _escape_yaml(s: str) -> str:
    return s.replace('"', '\\"')

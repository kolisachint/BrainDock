"""
BrainDock idea promoter.

Validates that a note qualifies for promotion from Idea → Project and returns
the updated frontmatter dict.  No I/O is performed — the Obsidian plugin is
responsible for writing the changes back to the vault.

Promotion rules:
  - type must be "idea"
  - brain_id must be present
  - status must be "active" or "pending"
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel

from .models import NoteSnapshot


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class PromoteResult(BaseModel):
    """Result of an idea-to-project promotion attempt."""

    success: bool
    note_path: str
    brain_id: Optional[str] = None
    updated_frontmatter: dict = {}   # set only when success=True
    error: Optional[str] = None      # set only when success=False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def promote_idea_to_project(note: NoteSnapshot) -> PromoteResult:
    """
    Validate and compute the promotion of *note* from Idea to Project.

    Returns a PromoteResult.  When success=True, updated_frontmatter contains
    the full frontmatter dict with type="project", status="active", and
    updated_at set to now (UTC ISO).

    Args:
        note: The NoteSnapshot of the idea to promote.
    """
    fm = note.frontmatter
    path = note.note_path
    brain_id = fm.get("brain_id") or note.brain_id

    if fm.get("type") != "idea":
        return PromoteResult(
            success=False,
            note_path=path,
            error=(
                f"Expected type='idea', got type='{fm.get('type')}'. "
                "Only Idea notes can be promoted to Projects."
            ),
        )

    if not brain_id:
        return PromoteResult(
            success=False,
            note_path=path,
            error=(
                "Note has no brain_id. "
                "Run Quick Capture to assign a brain_id before promoting."
            ),
        )

    if fm.get("status") not in ("active", "pending"):
        return PromoteResult(
            success=False,
            note_path=path,
            error=(
                f"Only active or pending ideas can be promoted. "
                f"Current status: '{fm.get('status')}'."
            ),
        )

    now_iso = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    updated = {**fm, "type": "project", "status": "active", "updated_at": now_iso}

    return PromoteResult(
        success=True,
        note_path=path,
        brain_id=brain_id,
        updated_frontmatter=updated,
    )

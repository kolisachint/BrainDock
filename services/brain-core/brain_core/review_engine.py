"""
BrainDock review engine — full heuristic suite.

Inspects NoteSnapshot[] and ReminderSnapshot[] and produces a ReviewNote with
structured, actionable suggestions grouped into four sections:

  1. Missing metadata       — notes with incomplete frontmatter
  2. Open loops             — tasks missing due dates, reminders without notes
  3. Restructure candidates — ideas ready to promote, research needing synthesis
  4. Suggested next actions — concrete, prioritised things to do right now

All checks are deterministic.  No AI or vector search is used here.
TODO (Milestone 5): optionally enrich with semantic similarity for duplicate detection.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from .models import NoteSnapshot, ReminderSnapshot, ReviewNote, ReviewSuggestion

# How old a note's updated_at must be (days) to flag as stale.
STALE_DAYS = 14
# How many Inbox items trigger an overflow warning.
INBOX_OVERFLOW_THRESHOLD = 3
# How many links an idea needs to be flagged as a project candidate.
IDEA_PROMOTION_LINK_THRESHOLD = 2
# Placeholder text that indicates a research summary has not been filled in.
_SUMMARY_PLACEHOLDERS = {
    "one-paragraph synthesis",
    "_one-paragraph",
    "synthesis of this research",
}

_REQUIRED_FIELDS = {"brain_id", "type", "title", "status", "source", "sync_state"}
_VALID_TYPES = {"idea", "research", "project", "task", "review", "dashboard"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run_review(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
) -> ReviewNote:
    """
    Analyse vault + reminders and return a structured ReviewNote.

    Args:
        notes:     NoteSnapshot list from the vault.
        reminders: ReminderSnapshot list (may be mock/empty).

    Returns:
        ReviewNote with markdown body and structured suggestion list.
    """
    missing_meta = _check_missing_metadata(notes)
    open_loops   = (
        _check_tasks_no_due_date(notes)
        + _check_reminders_no_note(reminders)
        + _check_inbox_overflow(notes)
    )
    restructure  = (
        _check_idea_promotion_candidates(notes)
        + _check_research_missing_summary(notes)
    )
    stale        = _check_stale_notes(notes)

    all_suggestions = missing_meta + open_loops + restructure + stale
    today = date.today().isoformat()
    content = _render(today, notes, reminders, missing_meta, open_loops, restructure, stale)

    return ReviewNote(
        title=f"{today} Brain Review",
        content=content,
        suggestions=all_suggestions,
    )


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------


def _check_missing_metadata(notes: List[NoteSnapshot]) -> List[ReviewSuggestion]:
    """Flag notes that are missing one or more required frontmatter fields."""
    results = []
    for note in notes:
        fm = note.frontmatter
        missing = _REQUIRED_FIELDS - set(fm.keys())
        note_type = fm.get("type", "?")
        if note_type not in _VALID_TYPES:
            missing.add("valid type")
        if not missing:
            continue
        if missing:
            results.append(ReviewSuggestion(
                suggestion_type="clarify",
                title=f"Incomplete metadata: {_basename(note.note_path)}",
                rationale=(
                    f"Missing fields: {', '.join(sorted(missing))}. "
                    "Complete the frontmatter so BrainDock can track and sync this note."
                ),
                affected_paths=[note.note_path],
            ))
    return results


def _check_tasks_no_due_date(notes: List[NoteSnapshot]) -> List[ReviewSuggestion]:
    """Flag task notes that have no due_at set."""
    results = []
    for note in notes:
        fm = note.frontmatter
        if fm.get("type") != "task":
            continue
        if not fm.get("due_at"):
            results.append(ReviewSuggestion(
                suggestion_type="clarify",
                title=f"Task has no due date: {_basename(note.note_path)}",
                rationale=(
                    "Tasks without due dates tend to be forgotten. "
                    "Add a due_at date or create a reminder."
                ),
                affected_paths=[note.note_path],
            ))
    return results


def _check_reminders_no_note(reminders: List[ReminderSnapshot]) -> List[ReviewSuggestion]:
    """Flag reminders that have no linked Obsidian note."""
    results = []
    for r in reminders:
        if not r.note_path and not r.brain_id:
            results.append(ReviewSuggestion(
                suggestion_type="create",
                title=f"Reminder has no linked note: '{r.title}'",
                rationale=(
                    f"The reminder '{r.title}' in '{r.list_name}' has no corresponding "
                    "Obsidian note. Run Sync Reminders to create one, or link it manually."
                ),
                affected_paths=[],
            ))
    return results


def _check_inbox_overflow(notes: List[NoteSnapshot]) -> List[ReviewSuggestion]:
    """Flag when the Inbox has too many unprocessed items."""
    inbox = [n for n in notes if "/Inbox/" in n.note_path]
    if len(inbox) <= INBOX_OVERFLOW_THRESHOLD:
        return []
    return [ReviewSuggestion(
        suggestion_type="move",
        title=f"Inbox overflow: {len(inbox)} unprocessed items",
        rationale=(
            f"{len(inbox)} notes are sitting in Brain/Inbox. "
            "Triage them: Quick Capture re-classification sends each to the right folder."
        ),
        affected_paths=[n.note_path for n in inbox],
    )]


def _check_idea_promotion_candidates(notes: List[NoteSnapshot]) -> List[ReviewSuggestion]:
    """Flag active ideas that have grown enough links to deserve project status."""
    results = []
    for note in notes:
        fm = note.frontmatter
        if fm.get("type") != "idea" or fm.get("status") not in ("active", "pending"):
            continue
        if len(note.links) >= IDEA_PROMOTION_LINK_THRESHOLD:
            results.append(ReviewSuggestion(
                suggestion_type="promote",
                title=f"Idea ready to promote: {_basename(note.note_path)}",
                rationale=(
                    f"This idea has {len(note.links)} linked notes, suggesting it has "
                    "grown beyond a simple idea. Consider promoting it to a Project."
                ),
                affected_paths=[note.note_path],
            ))
    return results


def _check_research_missing_summary(notes: List[NoteSnapshot]) -> List[ReviewSuggestion]:
    """Flag research notes that haven't had a summary written yet."""
    results = []
    for note in notes:
        fm = note.frontmatter
        if fm.get("type") != "research":
            continue
        summary = str(fm.get("summary", "")).strip().lower()
        is_empty = not summary
        is_placeholder = any(p in summary for p in _SUMMARY_PLACEHOLDERS)
        if is_empty or is_placeholder:
            results.append(ReviewSuggestion(
                suggestion_type="clarify",
                title=f"Research note missing summary: {_basename(note.note_path)}",
                rationale=(
                    "Research notes without a summary are hard to discover and connect. "
                    "Add a one-paragraph synthesis to the summary frontmatter field."
                ),
                affected_paths=[note.note_path],
            ))
    return results


def _check_stale_notes(notes: List[NoteSnapshot]) -> List[ReviewSuggestion]:
    """Flag notes that haven't been updated in STALE_DAYS days."""
    results = []
    now = datetime.now(tz=timezone.utc)
    for note in notes:
        fm = note.frontmatter
        if fm.get("type") in ("review", "dashboard"):
            continue  # Reviews and dashboards are generated, not stale
        updated_raw: Optional[str] = fm.get("updated_at") or fm.get("last_touched")
        if not updated_raw:
            continue  # Missing date is caught by _check_missing_metadata
        updated = _parse_iso(updated_raw)
        if updated is None:
            continue
        age_days = (now - updated).days
        if age_days >= STALE_DAYS:
            results.append(ReviewSuggestion(
                suggestion_type="clarify",
                title=f"Stale note ({age_days}d): {_basename(note.note_path)}",
                rationale=(
                    f"This note has not been updated in {age_days} days. "
                    "Review it: complete it, archive it, or add new context."
                ),
                affected_paths=[note.note_path],
            ))
    return results


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------


def _render(
    today: str,
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    missing_meta: List[ReviewSuggestion],
    open_loops: List[ReviewSuggestion],
    restructure: List[ReviewSuggestion],
    stale: List[ReviewSuggestion],
) -> str:
    lines = [
        f"# Brain Review – {today}",
        "",
        f"> **Notes scanned:** {len(notes)}  "
        f"|  **Reminders scanned:** {len(reminders)}  "
        f"|  **Issues found:** {len(missing_meta) + len(open_loops) + len(restructure) + len(stale)}",
        "",
    ]

    def _section(heading: str, items: List[ReviewSuggestion]) -> None:
        lines.append(f"## {heading}")
        lines.append("")
        if not items:
            lines.append("_None detected._")
        else:
            for s in items:
                lines.append(f"### {s.title}")
                lines.append(f"> **{s.suggestion_type.upper()}** — {s.rationale}")
                if s.affected_paths:
                    for p in s.affected_paths:
                        lines.append(f"- `{p}`")
        lines.append("")

    _section("Missing metadata", missing_meta)
    _section("Open loops", open_loops)
    _section("Restructure candidates", restructure)
    _section("Stale notes", stale)

    # Suggested next actions (top 3 across all sections)
    all_issues = missing_meta + open_loops + restructure + stale
    lines.append("## Suggested next actions")
    lines.append("")
    if not all_issues:
        lines.append("_Brain looks healthy! No actions needed._")
    else:
        for s in all_issues[:3]:
            lines.append(f"- [ ] {s.title}")
    lines.append("")
    lines += [
        "---",
        "_Generated by BrainDock. Review each suggestion manually before acting._",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _basename(path: str) -> str:
    return path.split("/")[-1].replace(".md", "")


def _parse_iso(value: str) -> Optional[datetime]:
    """Parse an ISO date or datetime string, returning None on failure."""
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None

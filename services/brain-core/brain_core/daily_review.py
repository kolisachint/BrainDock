"""
BrainDock daily review generator.

Generates a structured daily review note covering:
  1. Notes created today
  2. Tasks added / completed today
  3. Stale notes
  4. Unresolved wikilinks + restructure suggestions
  5. Sync issues (tasks missing reminder_id)
  6. Suggested next focus

Generation is idempotent via the same HTML comment markers used in dashboards.
The note header above the markers is written once and never overwritten.

Output path: Brain/Reviews/YYYY/YYYY-MM-DD Daily Review.md
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from pydantic import BaseModel

from .dashboard_generator import GENERATED_END, GENERATED_START, inject_generated_section
from .link_analyzer import analyze_missing_links
from .models import NoteSnapshot, ReminderSnapshot
from .next_engine import suggest_next
from .reminders.adapter import PROTECTED_LISTS
from .review_engine import STALE_DAYS, _check_stale_notes


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class DailyReviewOutput(BaseModel):
    review_date: str        # YYYY-MM-DD
    note_path: str          # vault-relative path
    content: str            # full markdown content (with frontmatter header)
    frontmatter_fields: dict  # fields the plugin should write to frontmatter


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_daily_review(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    brain_root: str = "Brain",
    review_date: Optional[date] = None,
) -> DailyReviewOutput:
    """
    Generate a daily review note for *review_date* (default: today UTC).

    Args:
        notes:       Vault NoteSnapshot list.
        reminders:   ReminderSnapshot list (may be empty).
        brain_root:  Vault sub-folder managed by BrainDock.
        review_date: Date for this review (default: today).
    """
    today     = review_date or date.today()
    today_str = today.isoformat()
    now_label = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    year      = today.strftime("%Y")

    note_path = f"{brain_root}/Reviews/{year}/{today_str} Daily Review.md"

    # Collect data
    today_notes   = _notes_created_today(notes, today)
    added_tasks   = _tasks_added_today(notes, today)
    completed     = _tasks_completed_today(notes, today)
    stale         = _check_stale_notes(notes)
    sync_issues   = _sync_issues(notes)
    link_analysis = analyze_missing_links(notes)
    suggestion    = suggest_next(notes, reminders)

    # Build generated body
    lines: List[str] = [f"_Updated: {now_label}_", ""]
    lines += [
        f"> **Notes scanned:** {len(notes)}  "
        f"|  **Reminders:** {len(reminders)}  "
        f"|  **Stale:** {len(stale)}  "
        f"|  **Unresolved links:** {link_analysis.unresolved_count}",
        "",
    ]

    def _sec(heading: str, items: List[str]) -> None:
        lines.append(f"### {heading}")
        lines.append("")
        lines.extend(items if items else ["_None._"])
        lines.append("")

    _sec(
        "Notes created today",
        [f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]]" for n in today_notes],
    )
    _sec(
        "Tasks added today",
        [f"- [ ] {_title(n)}  `{n.frontmatter.get('status', '?')}`" for n in added_tasks],
    )
    _sec(
        "Tasks completed today",
        [f"- [x] {_title(n)}" for n in completed],
    )
    _sec(
        f"Stale notes (>{STALE_DAYS}d)",
        [f"- `{s.affected_paths[0]}`" for s in stale[:5]],
    )
    _sec(
        "Unresolved wikilinks",
        [
            f"- `[[{_display_link_title(m.title)}]]` — {m.reference_count} reference(s)"
            for m in link_analysis.missing_notes[:5]
        ],
    )
    _sec(
        "Sync issues",
        [f"- {issue}" for issue in sync_issues[:5]],
    )
    _sec(
        "Suggested restructures",
        [f"- {item}" for item in link_analysis.restructure_suggestions],
    )

    lines.append("### Suggested next focus")
    lines.append("")
    lines.append(f"**{suggestion.primary}**")
    lines.append(f"> {suggestion.explanation}")
    if suggestion.alternates:
        lines.append("")
        lines.append("_Alternates:_")
        for alt in suggestion.alternates:
            lines.append(f"- {alt}")
    lines.append("")

    body      = "\n".join(lines)
    generated = inject_generated_section("", body)

    header = "\n".join([
        f"# Daily Review — {today_str}",
        "",
        "_Edit this header freely — BrainDock only updates the generated section below._",
        "",
    ])
    content = header + generated

    return DailyReviewOutput(
        review_date=today_str,
        note_path=note_path,
        content=content,
        frontmatter_fields={
            "type":        "review",
            "title":       f"{today_str} Daily Review",
            "review_date": today_str,
        },
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _notes_created_today(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    today_str = today.isoformat()
    return [n for n in notes if n.frontmatter.get("created_at", "").startswith(today_str)]


def _tasks_touched_today(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    today_str = today.isoformat()
    result = []
    for n in notes:
        if n.frontmatter.get("type") != "task":
            continue
        updated = n.frontmatter.get("updated_at", "") or n.frontmatter.get("last_touched", "")
        if updated.startswith(today_str) or n.frontmatter.get("created_at", "").startswith(today_str):
            result.append(n)
    return result


def _tasks_added_today(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    today_str = today.isoformat()
    return [
        n for n in notes
        if n.frontmatter.get("type") == "task"
        and n.frontmatter.get("created_at", "").startswith(today_str)
    ]


def _tasks_completed_today(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    today_str = today.isoformat()
    return [
        n for n in notes
        if n.frontmatter.get("type") == "task"
        and n.frontmatter.get("status") == "done"
        and (
            str(n.frontmatter.get("completed_at", "")).startswith(today_str)
            or str(n.frontmatter.get("updated_at", "")).startswith(today_str)
        )
    ]


def _sync_issues(notes: List[NoteSnapshot]) -> List[str]:
    issues = []
    for n in notes:
        fm = n.frontmatter
        if (
            fm.get("type") == "task"
            and fm.get("list_name") in PROTECTED_LISTS
            and not fm.get("reminder_id")
        ):
            issues.append(
                f"Task `{_title(n)}` is in {fm['list_name']} but has no reminder_id"
            )
    return issues


def _title(note: NoteSnapshot) -> str:
    return note.frontmatter.get("title") or note.note_path.split("/")[-1].replace(".md", "")


def _display_link_title(title: str) -> str:
    return " ".join(part.capitalize() for part in title.split())

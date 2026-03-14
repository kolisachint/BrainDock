"""
BrainDock weekly review + synthesis generator.

Produces two files per ISO week:
  Brain/Reviews/YYYY/YYYY-WWW Weekly Review.md   — structured checklist
  Brain/Reviews/YYYY/YYYY-WWW Synthesis.md        — narrative synthesis

Both files use idempotent HTML comment markers (same pattern as dashboards).

The weekly review includes:
  - Notes created this week, active projects/research
  - Stale notes, missing links
  - One main focus recommendation + two supporting moves + one cleanup suggestion

The synthesis includes:
  - Weekly highlights, ideas gaining momentum, research worth synthesising
  - Project momentum, focus recommendation for next week
  - Optional semantic enrichment if a vector store is provided
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, List, Optional

from pydantic import BaseModel

from .dashboard_generator import inject_generated_section
from .link_analyzer import analyze_missing_links
from .models import NoteSnapshot, ReminderSnapshot
from .next_engine import suggest_next
from .review_engine import _check_stale_notes


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class WeeklyReviewOutput(BaseModel):
    week_label: str         # e.g. "2026-W11"
    review_path: str
    synthesis_path: str
    review_content: str
    synthesis_content: str
    review_frontmatter_fields: dict
    synthesis_frontmatter_fields: dict


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_weekly_review(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    brain_root: str = "Brain",
    review_date: Optional[date] = None,
    vector_store: Any = None,
) -> WeeklyReviewOutput:
    """
    Generate a weekly review note and synthesis for the ISO week containing *review_date*.

    Args:
        notes:        Vault NoteSnapshot list.
        reminders:    ReminderSnapshot list (may be empty).
        brain_root:   Vault sub-folder managed by BrainDock.
        review_date:  Any date in the target week (default: today).
        vector_store: Optional VectorStore for semantic enrichment in synthesis.
    """
    today      = review_date or date.today()
    iso        = today.isocalendar()
    week_label = f"{iso.year}-W{iso.week:02d}"
    year_str   = str(iso.year)
    now_label  = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    review_path    = f"{brain_root}/Reviews/{year_str}/{week_label} Weekly Review.md"
    synthesis_path = f"{brain_root}/Reviews/{year_str}/{week_label} Synthesis.md"

    review_content    = _build_weekly_review(notes, reminders, week_label, today, now_label)
    synthesis_content = _build_synthesis(
        notes, reminders, week_label, today, now_label, vector_store
    )

    return WeeklyReviewOutput(
        week_label=week_label,
        review_path=review_path,
        synthesis_path=synthesis_path,
        review_content=review_content,
        synthesis_content=synthesis_content,
        review_frontmatter_fields={
            "type": "review",
            "title": f"{week_label} Weekly Review",
            "review_week": week_label,
        },
        synthesis_frontmatter_fields={
            "type": "review",
            "title": f"{week_label} Synthesis",
            "review_week": week_label,
        },
    )


# ---------------------------------------------------------------------------
# Review builder
# ---------------------------------------------------------------------------


def _build_weekly_review(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    week_label: str,
    today: date,
    now_label: str,
) -> str:
    week_notes   = _notes_this_week(notes, today)
    tasks_added  = _tasks_added_this_week(notes, today)
    tasks_done   = _tasks_completed_this_week(notes, today)
    active_proj  = _active_type(notes, "project")
    active_res   = _active_type(notes, "research")
    stale        = _check_stale_notes(notes)
    link_anal    = analyze_missing_links(notes)
    suggestion   = suggest_next(notes, reminders)
    sync_issues  = _sync_issues(notes)

    lines: List[str] = [f"_Updated: {now_label}_", ""]
    lines += [
        f"> **Notes this week:** {len(week_notes)}  "
        f"|  **Tasks completed:** {len(tasks_done)}  "
        f"|  **Active projects:** {len(active_proj)}  "
        f"|  **Stale:** {len(stale)}  "
        f"|  **Missing links:** {link_anal.unresolved_count}",
        "",
    ]

    def _sec(title: str, items: List[str]) -> None:
        lines.append(f"### {title}")
        lines.append("")
        lines.extend(items if items else ["_None._"])
        lines.append("")

    _sec(
        "Notes created this week",
        [f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]]" for n in week_notes[:10]],
    )
    _sec(
        "Tasks added this week",
        [f"- [ ] {_title(n)}" for n in tasks_added[:10]],
    )
    _sec(
        "Tasks completed this week",
        [f"- [x] {_title(n)}" for n in tasks_done[:10]],
    )
    _sec(
        "Active projects",
        [f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]]" for n in active_proj[:5]],
    )
    _sec(
        "Active research",
        [f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]]" for n in active_res[:5]],
    )
    _sec(
        "Stale notes to review",
        [f"- `{s.affected_paths[0]}`" for s in stale[:5]],
    )
    _sec(
        "Sync issues",
        [f"- {issue}" for issue in sync_issues[:5]],
    )
    _sec(
        "Suggested restructures",
        [f"- {item}" for item in link_anal.restructure_suggestions],
    )

    # Focus recommendation (one main + two supporting)
    lines += [
        "### Focus recommendation",
        "",
        f"**{suggestion.primary}**",
        f"> {suggestion.explanation}",
        "",
    ]
    lines.append("_Supporting moves:_")
    for alt in suggestion.alternates[:2]:
        lines.append(f"- {alt}")
    if not suggestion.alternates:
        lines.append("- Keep your capture inbox empty so the main focus stays clear.")
        lines.append("- Review one related note and add at least one supporting link.")
    lines.append("")

    # Cleanup suggestion
    lines.append("### Cleanup suggestion")
    lines.append("")
    if link_anal.restructure_suggestions:
        lines.append(f"- {link_anal.restructure_suggestions[0]}")
    elif link_anal.missing_notes:
        top = link_anal.missing_notes[0]
        lines.append(
            f"- Create note for `[[{top.title}]]` — referenced "
            f"{top.reference_count}× across the vault."
        )
    elif stale:
        lines.append(f"- Address stale note: `{stale[0].affected_paths[0]}`")
    else:
        lines.append("_No cleanup needed — vault looks healthy!_")
    lines.append("")

    body      = "\n".join(lines)
    generated = inject_generated_section("", body)
    header    = f"# Weekly Review — {week_label}\n\n_Edit this header freely._\n\n"
    return header + generated


# ---------------------------------------------------------------------------
# Synthesis builder
# ---------------------------------------------------------------------------


def _build_synthesis(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    week_label: str,
    today: date,
    now_label: str,
    vector_store: Any,
) -> str:
    week_notes   = _notes_this_week(notes, today)
    active_ideas = _active_type(notes, "idea")
    active_proj  = _active_type(notes, "project")
    active_res   = _active_type(notes, "research")
    suggestion   = suggest_next(notes, reminders)
    link_anal    = analyze_missing_links(notes)
    tasks_done   = _tasks_completed_this_week(notes, today)
    reminder_loops = [r for r in reminders if not r.completed_at]

    lines: List[str] = [f"_Updated: {now_label}_", ""]

    def _sec(title: str, items: List[str]) -> None:
        lines.append(f"## {title}")
        lines.append("")
        lines.extend(items if items else ["_Nothing notable this week._"])
        lines.append("")

    _sec(
        "This week's highlights",
        [
            f"- {len(week_notes)} new note(s) added.",
            f"- {len(tasks_done)} task(s) completed.",
            f"- {len(active_proj)} project(s) active.",
            f"- {len(active_res)} research thread(s) in progress.",
            f"- {len(active_ideas)} idea(s) being developed.",
        ],
    )

    _sec(
        "Ideas gaining momentum",
        [
            f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]] — {len(n.links)} link(s)"
            for n in sorted(active_ideas, key=lambda x: len(x.links), reverse=True)[:5]
        ],
    )

    # Research worth synthesising (those without a real summary)
    needs_synthesis = [n for n in active_res if not _has_real_summary(n)]
    _sec(
        "Research worth synthesising",
        [
            f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]]"
            for n in needs_synthesis[:5]
        ],
    )

    _sec(
        "Project momentum",
        [
            f"- [[{n.note_path.replace('.md', '')}|{_title(n)}]] — "
            f"{_project_momentum_label(n, today)}"
            for n in active_proj[:5]
        ],
    )

    _sec(
        "Open loops from reminders",
        [
            f"- {r.title} _(in {r.list_name})_"
            for r in reminder_loops[:5]
        ],
    )

    _sec(
        "What changed this week",
        [
            f"- {_title(n)} updated this week."
            for n in _updated_this_week(notes, today)[:6]
        ],
    )

    if link_anal.restructure_suggestions:
        _sec(
            "Structural pressure worth addressing",
            [f"- {item}" for item in link_anal.restructure_suggestions],
        )

    # Optional semantic enrichment
    if vector_store is not None:
        try:
            from .vector.indexer import query_notes
            sem_results = query_notes(vector_store, "weekly focus goals momentum", n_results=3)
            if sem_results:
                lines.append("## Semantically related notes")
                lines.append("")
                for r in sem_results:
                    lines.append(
                        f"- [[{r.note_path.replace('.md', '')}|{r.title}]] "
                        f"(score {r.score:.2f})"
                    )
                lines.append("")
        except Exception:
            pass  # vector store errors should never block synthesis

    lines += [
        "## Focus recommendation for next week",
        "",
        f"**{suggestion.primary}**",
        "",
        f"> {suggestion.explanation}",
        "",
    ]

    body      = "\n".join(lines)
    generated = inject_generated_section("", body)
    iso       = today.isocalendar()
    header    = f"# Synthesis — Week {iso.week}, {iso.year}\n\n_Generated by BrainDock. Edit freely._\n\n"
    return header + generated


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _notes_this_week(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    """Notes created during the same ISO week as *today*."""
    iso_week = today.isocalendar().week
    iso_year = today.isocalendar().year
    result = []
    for n in notes:
        raw = n.frontmatter.get("created_at", "")
        if not raw:
            continue
        try:
            d   = date.fromisoformat(raw[:10])
            cal = d.isocalendar()
            if cal.week == iso_week and cal.year == iso_year:
                result.append(n)
        except ValueError:
            continue
    return result


def _active_type(notes: List[NoteSnapshot], note_type: str) -> List[NoteSnapshot]:
    return [
        n for n in notes
        if n.frontmatter.get("type") == note_type
        and n.frontmatter.get("status") in ("active", "pending")
    ]


def _has_real_summary(note: NoteSnapshot) -> bool:
    summary = str(note.frontmatter.get("summary", "")).strip().lower()
    placeholders = {"one-paragraph synthesis", "_one-paragraph", "synthesis of this research"}
    return bool(summary) and not any(p in summary for p in placeholders)


def _title(note: NoteSnapshot) -> str:
    return note.frontmatter.get("title") or note.note_path.split("/")[-1].replace(".md", "")


def _tasks_added_this_week(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    return [
        n for n in notes
        if n.frontmatter.get("type") == "task"
        and _is_same_week(str(n.frontmatter.get("created_at", "")), today)
    ]


def _tasks_completed_this_week(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    return [
        n for n in notes
        if n.frontmatter.get("type") == "task"
        and n.frontmatter.get("status") == "done"
        and (
            _is_same_week(str(n.frontmatter.get("completed_at", "")), today)
            or _is_same_week(str(n.frontmatter.get("updated_at", "")), today)
        )
    ]


def _updated_this_week(notes: List[NoteSnapshot], today: date) -> List[NoteSnapshot]:
    return [
        n for n in notes
        if _is_same_week(
            str(n.frontmatter.get("updated_at") or n.frontmatter.get("created_at", "")),
            today,
        )
    ]


def _is_same_week(raw: str, today: date) -> bool:
    if not raw:
        return False
    try:
        parsed = date.fromisoformat(raw[:10])
    except ValueError:
        return False
    return parsed.isocalendar()[:2] == today.isocalendar()[:2]


def _project_momentum_label(note: NoteSnapshot, today: date) -> str:
    if _is_same_week(str(note.frontmatter.get("updated_at", "")), today):
        return "touched this week"
    return "needs renewed momentum"


def _sync_issues(notes: List[NoteSnapshot]) -> List[str]:
    from .daily_review import _sync_issues as _daily_sync_issues

    return _daily_sync_issues(notes)

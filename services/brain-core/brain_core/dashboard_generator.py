"""
BrainDock dashboard generator.

Generates markdown content for each managed dashboard.  All output is pure
markdown — no Vault I/O happens here.  The Obsidian plugin writes the files.

Idempotency: generated sections are wrapped in HTML comment markers so the
plugin can replace them without touching manually-written content above the
marker.

Dashboards generated:
  - Goals.md
  - Bucket List.md
  - Everyday.md
  - Open Loops.md
  - Weekly Focus.md

"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from .link_analyzer import analyze_missing_links
from .models import NoteSnapshot, ReminderSnapshot
from .next_engine import suggest_next
from .reminders.adapter import PROTECTED_LISTS

# Sentinel markers used to delimit the generated section inside a dashboard.
GENERATED_START = "<!-- braindock:generated:start -->"
GENERATED_END   = "<!-- braindock:generated:end -->"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_all_dashboards(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
) -> Dict[str, str]:
    """
    Generate (or regenerate) all managed dashboards.

    Args:
        notes:     NoteSnapshot list from the vault.
        reminders: ReminderSnapshot list from Apple Reminders (may be empty).

    Returns:
        Dict mapping dashboard filename (e.g. "Goals.md") to full markdown content.
    """
    now_label = _now_label()
    return {
        "Goals.md":        _goals_dashboard(notes, reminders, now_label),
        "Bucket List.md":  _bucket_list_dashboard(notes, reminders, now_label),
        "Everyday.md":     _everyday_dashboard(notes, reminders, now_label),
        "Open Loops.md":   _open_loops_dashboard(notes, reminders, now_label),
        "Weekly Focus.md": _weekly_focus_dashboard(notes, reminders, now_label),
    }


def inject_generated_section(existing: str, new_generated: str) -> str:
    """
    Replace the generated section inside *existing* with *new_generated*.

    If no markers are found, appends the generated section to the end.
    Preserves any content written before the start marker.

    Args:
        existing:      Current file content (may be empty or have old generated section).
        new_generated: New generated markdown block (WITHOUT the sentinel markers).

    Returns:
        Updated full file content.
    """
    start_idx = existing.find(GENERATED_START)
    end_idx   = existing.find(GENERATED_END)

    generated_block = f"{GENERATED_START}\n{new_generated}\n{GENERATED_END}\n"

    if start_idx != -1 and end_idx != -1:
        # Replace the existing generated section (preserve everything before start)
        before = existing[:start_idx]
        # Skip past the old end marker
        after_end = existing[end_idx + len(GENERATED_END):]
        # Only keep content after end marker if it is non-whitespace (user additions)
        tail = after_end.lstrip("\n") if after_end.strip() else ""
        return before + generated_block + tail
    else:
        # No markers yet — append
        separator = "\n\n" if existing.strip() else ""
        return existing.strip() + separator + generated_block


# ---------------------------------------------------------------------------
# Per-dashboard generators
# ---------------------------------------------------------------------------


def _goals_dashboard(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    now_label: str,
) -> str:
    header = "\n".join([
        "# Goals Dashboard",
        "",
        "_Your strategic goals and active projects. "
        "Edit this header freely — BrainDock only updates the generated section below._",
        "",
    ])
    goal_notes = _notes_for_list(notes, "Goals")
    goal_reminders = _reminders_for_list(reminders, "Goals")
    body = _list_section("Goals", "goals", goal_notes, goal_reminders, now_label)
    neglected = _neglected_goal_notes(goal_notes)
    if neglected:
        body += "\n### Goals with no recent movement\n\n"
        for note in neglected[:5]:
            body += f"- [[{note.note_path.replace('.md', '')}|{_note_title(note)}]]\n"
        body += "\n"
    return header + inject_generated_section("", body)


def _bucket_list_dashboard(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    now_label: str,
) -> str:
    header = "\n".join([
        "# Bucket List Dashboard",
        "",
        "_Things you want to do, experience, or achieve someday. "
        "Edit this header freely._",
        "",
    ])
    bl_notes = _notes_for_list(notes, "Bucket List")
    bl_reminders = _reminders_for_list(reminders, "Bucket List")
    body = _list_section("Bucket List", "bucket-list", bl_notes, bl_reminders, now_label)
    ready = [
        n for n in bl_notes
        if n.frontmatter.get("status") in ("active", "pending") and len(n.links) >= 1
    ]
    body += "### Ready for activation or deferral\n\n"
    if ready:
        for note in ready[:5]:
            body += f"- [[{note.note_path.replace('.md', '')}|{_note_title(note)}]]\n"
    else:
        body += "_No bucket-list items look ready right now._\n"
    body += "\n"
    return header + inject_generated_section("", body)


def _everyday_dashboard(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    now_label: str,
) -> str:
    header = "\n".join([
        "# Everyday Dashboard",
        "",
        "_Recurring tasks and daily habits. Edit this header freely._",
        "",
    ])
    ed_notes = _notes_for_list(notes, "Everyday")
    ed_reminders = _reminders_for_list(reminders, "Everyday")
    # Sort by due date for Everyday
    ed_reminders_sorted = sorted(
        ed_reminders, key=lambda r: r.due_at or "9999"
    )
    body = _list_section("Everyday", "everyday", ed_notes, ed_reminders_sorted, now_label)
    no_context = [n for n in ed_notes if n.frontmatter.get("type") == "task" and not n.links]
    body += "### Everyday tasks lacking context notes\n\n"
    if no_context:
        for note in no_context[:5]:
            body += f"- [[{note.note_path.replace('.md', '')}|{_note_title(note)}]]\n"
    else:
        body += "_All Everyday tasks have context links._\n"
    body += "\n"
    return header + inject_generated_section("", body)


def _open_loops_dashboard(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    now_label: str,
) -> str:
    header = "\n".join([
        "# Open Loops Dashboard",
        "",
        "_Things that need attention, clarification, or a decision. "
        "Edit this header freely._",
        "",
    ])

    # Collect open loops across categories
    tasks_no_due = [
        n for n in notes
        if n.frontmatter.get("type") == "task" and not n.frontmatter.get("due_at")
    ]
    research_no_summary = [
        n for n in notes
        if n.frontmatter.get("type") == "research"
        and not _has_summary(n)
    ]
    reminders_no_note = [r for r in reminders if not r.note_path and not r.brain_id]
    inbox_items = [n for n in notes if "/Inbox/" in n.note_path]
    missing_links = analyze_missing_links(notes)

    lines: List[str] = [f"_Updated: {now_label}_", ""]

    def _subsection(title: str, items: List, fmt) -> None:
        lines.append(f"### {title}")
        lines.append("")
        if not items:
            lines.append("_None — all clear!_")
        else:
            for item in items:
                lines.append(fmt(item))
        lines.append("")

    _subsection(
        "Tasks with no due date",
        tasks_no_due,
        lambda n: f"- [ ] {_note_title(n)} — `{n.note_path}`",
    )
    _subsection(
        "Research missing a summary",
        research_no_summary,
        lambda n: f"- [ ] {_note_title(n)} — `{n.note_path}`",
    )
    _subsection(
        "Reminders with no linked note",
        reminders_no_note,
        lambda r: f"- [ ] {r.title} _(in {r.list_name})_",
    )
    _subsection(
        "Inbox items to process",
        inbox_items,
        lambda n: f"- [ ] {_note_title(n)} — `{n.note_path}`",
    )
    _subsection(
        "Unresolved links needing creation",
        missing_links.missing_notes[:5],
        lambda item: f"- [ ] [[{item.title}]] — referenced by {item.reference_count} notes",
    )
    _subsection(
        "Stale research needing synthesis",
        [
            n for n in notes
            if n.frontmatter.get("type") == "research"
            and not _has_summary(n)
            and _updated_days_ago(n) >= 7
        ],
        lambda n: f"- [ ] {_note_title(n)} — `{n.note_path}`",
    )

    body = "\n".join(lines)
    return header + inject_generated_section("", body)


def _weekly_focus_dashboard(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    now_label: str,
) -> str:
    header = "\n".join([
        "# Weekly Focus Dashboard",
        "",
        "_Your focus this week. Edit this header freely._",
        "",
    ])

    # Top urgent items: tasks with due_at, sorted earliest first
    tasks_with_due = sorted(
        [n for n in notes if n.frontmatter.get("type") == "task" and n.frontmatter.get("due_at")],
        key=lambda n: n.frontmatter.get("due_at", "9999"),
    )
    # Active projects
    active_projects = [
        n for n in notes
        if n.frontmatter.get("type") == "project"
        and n.frontmatter.get("status") in ("active", "pending")
    ]
    # Active research
    active_research = [
        n for n in notes
        if n.frontmatter.get("type") == "research"
        and n.frontmatter.get("status") in ("active", "pending")
    ]
    next_focus = suggest_next(notes, reminders)
    missing_links = analyze_missing_links(notes)

    lines: List[str] = [f"_Updated: {now_label}_", ""]

    lines.append("### Main focus recommendation")
    lines.append("")
    lines.append(f"- **{next_focus.primary}**")
    lines.append(f"  {next_focus.explanation}")
    lines.append("")

    lines.append("### Urgent tasks")
    lines.append("")
    if not tasks_with_due:
        lines.append("_No tasks with due dates._")
    else:
        for n in tasks_with_due[:5]:
            due = n.frontmatter.get("due_at", "?")
            lines.append(f"- [ ] **{_note_title(n)}** — due {due}")
    lines.append("")

    lines.append("### Active projects")
    lines.append("")
    if not active_projects:
        lines.append("_No active projects._")
    else:
        for n in active_projects[:5]:
            lines.append(f"- [[{n.note_path.replace('.md', '')}|{_note_title(n)}]]")
    lines.append("")

    lines.append("### Active research")
    lines.append("")
    if not active_research:
        lines.append("_No active research._")
    else:
        for n in active_research[:5]:
            lines.append(f"- [[{n.note_path.replace('.md', '')}|{_note_title(n)}]]")
    lines.append("")

    lines.append("### Structural pressure")
    lines.append("")
    if not missing_links.restructure_suggestions:
        lines.append("_No pressing restructure suggestions._")
    else:
        for item in missing_links.restructure_suggestions:
            lines.append(f"- {item}")
    lines.append("")

    body = "\n".join(lines)
    return header + inject_generated_section("", body)


# ---------------------------------------------------------------------------
# Shared section renderer
# ---------------------------------------------------------------------------


def _list_section(
    list_name: str,
    _id: str,
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    now_label: str,
) -> str:
    active   = [n for n in notes if n.frontmatter.get("status") in ("active", "pending")]
    done     = [n for n in notes if n.frontmatter.get("status") == "done"]
    stale    = [n for n in notes if n.frontmatter.get("status") == "stale"]

    lines: List[str] = [
        f"_Updated: {now_label}_",
        "",
        "### Active items",
        "",
    ]

    if not active and not reminders:
        lines.append("_No active items._")
    else:
        for n in active:
            title  = _note_title(n)
            status = n.frontmatter.get("status", "?")
            due    = n.frontmatter.get("due_at", "—")
            lines.append(f"| {title} | {status} | {due} | [[{n.note_path.replace('.md','')}]] |")
        for r in reminders:
            due = r.due_at or "—"
            lines.append(f"| {r.title} | reminder | {due} | _(no note)_ |")

    lines += [
        "",
        "### Completed",
        "",
    ]
    if not done:
        lines.append("_None yet._")
    else:
        for n in done:
            lines.append(f"- ~~{_note_title(n)}~~")

    lines += [
        "",
        "### Stats",
        "",
        f"- Active: {len(active) + len(reminders)}  |  "
        f"Done: {len(done)}  |  "
        f"Stale: {len(stale)}",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _notes_for_list(notes: List[NoteSnapshot], list_name: str) -> List[NoteSnapshot]:
    return [n for n in notes if n.frontmatter.get("list_name") == list_name]


def _reminders_for_list(
    reminders: List[ReminderSnapshot], list_name: str
) -> List[ReminderSnapshot]:
    return [r for r in reminders if r.list_name == list_name]


def _note_title(note: NoteSnapshot) -> str:
    return note.frontmatter.get("title") or note.note_path.split("/")[-1].replace(".md", "")


def _has_summary(note: NoteSnapshot) -> bool:
    summary = str(note.frontmatter.get("summary", "")).strip().lower()
    placeholders = {"one-paragraph synthesis", "_one-paragraph", "synthesis of this research"}
    return bool(summary) and not any(p in summary for p in placeholders)


def _now_label() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _updated_days_ago(note: NoteSnapshot) -> int:
    raw = str(note.frontmatter.get("updated_at") or note.frontmatter.get("created_at", ""))
    if len(raw) < 10:
        return 0
    try:
        updated = datetime.fromisoformat(raw[:10])
    except ValueError:
        return 0
    return max((datetime.now() - updated).days, 0)


def _neglected_goal_notes(notes: List[NoteSnapshot]) -> List[NoteSnapshot]:
    return [
        note for note in notes
        if _updated_days_ago(note) >= 21 and note.frontmatter.get("status") in ("active", "pending")
    ]

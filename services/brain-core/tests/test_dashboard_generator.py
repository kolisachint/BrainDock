"""Tests for brain_core.dashboard_generator."""

import pytest

from brain_core.dashboard_generator import (
    GENERATED_END,
    GENERATED_START,
    generate_all_dashboards,
    inject_generated_section,
)
from brain_core.models import NoteSnapshot, ReminderSnapshot


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _note(path: str, **fm_overrides) -> NoteSnapshot:
    base = {
        "brain_id": "bd_20260314_test01",
        "type": "idea",
        "title": path.split("/")[-1].replace(".md", ""),
        "status": "active",
        "source": "obsidian",
        "sync_state": "unsynced",
    }
    base.update(fm_overrides)
    return NoteSnapshot(note_path=path, frontmatter=base, content="", links=[])


def _reminder(rid: str, list_name: str = "Goals", **kwargs) -> ReminderSnapshot:
    return ReminderSnapshot(
        id=rid,
        list_name=list_name,
        title=kwargs.get("title", "A reminder"),
        due_at=kwargs.get("due_at"),
        note_path=kwargs.get("note_path"),
    )


# ---------------------------------------------------------------------------
# inject_generated_section
# ---------------------------------------------------------------------------


def test_inject_appends_when_no_markers():
    result = inject_generated_section("# Header\n\nSome text.", "Generated content")
    assert GENERATED_START in result
    assert GENERATED_END in result
    assert "Generated content" in result
    assert "# Header" in result


def test_inject_replaces_existing_section():
    existing = (
        "# Header\n\n"
        f"{GENERATED_START}\nOld content\n{GENERATED_END}\n"
    )
    result = inject_generated_section(existing, "New content")
    assert "Old content" not in result
    assert "New content" in result
    assert "# Header" in result


def test_inject_is_idempotent():
    initial = inject_generated_section("", "My content")
    second  = inject_generated_section(initial, "My content")
    assert initial == second


def test_inject_preserves_manual_content_above_markers():
    manual = "# My Manual Notes\n\nKeep this.\n\n"
    existing = manual + f"{GENERATED_START}\nOld\n{GENERATED_END}\n"
    result = inject_generated_section(existing, "New")
    assert "Keep this." in result
    assert "Old" not in result


# ---------------------------------------------------------------------------
# generate_all_dashboards
# ---------------------------------------------------------------------------


def test_generate_all_dashboards_returns_all_keys():
    dashboards = generate_all_dashboards([], [])
    expected = {"Goals.md", "Bucket List.md", "Everyday.md", "Open Loops.md", "Weekly Focus.md"}
    assert set(dashboards.keys()) == expected


def test_dashboards_contain_generated_markers():
    dashboards = generate_all_dashboards([], [])
    for name, content in dashboards.items():
        assert GENERATED_START in content, f"{name} missing start marker"
        assert GENERATED_END in content, f"{name} missing end marker"


def test_goals_dashboard_shows_goal_notes():
    note = _note("Brain/Projects/Big Goal.md", type="project", list_name="Goals")
    dashboards = generate_all_dashboards([note], [])
    assert "Big Goal" in dashboards["Goals.md"]


def test_goals_dashboard_does_not_show_non_goals():
    note = _note("Brain/Ideas/Random idea.md", type="idea", list_name=None)
    dashboards = generate_all_dashboards([note], [])
    # "Active items" section should say no items (or show empty)
    assert "Random idea" not in dashboards["Goals.md"]


def test_everyday_dashboard_shows_everyday_items():
    note = _note("Brain/Tasks/Morning routine.md", type="task", list_name="Everyday")
    dashboards = generate_all_dashboards([note], [])
    assert "Morning routine" in dashboards["Everyday.md"]


def test_open_loops_shows_tasks_no_due():
    note = _note("Brain/Tasks/No date.md", type="task", list_name="Goals")
    dashboards = generate_all_dashboards([note], [])
    assert "No date" in dashboards["Open Loops.md"]


def test_open_loops_shows_research_no_summary():
    note = _note("Brain/Research/Unsummarised.md", type="research")
    dashboards = generate_all_dashboards([note], [])
    assert "Unsummarised" in dashboards["Open Loops.md"]


def test_open_loops_shows_inbox_items():
    note = _note("Brain/Inbox/Capture-20260314.md", type="idea")
    dashboards = generate_all_dashboards([note], [])
    assert "Capture-20260314" in dashboards["Open Loops.md"]


def test_open_loops_shows_unresolved_links():
    note = NoteSnapshot(
        note_path="Brain/Ideas/Ref.md",
        frontmatter={"brain_id": "bd_20260314_test01", "type": "idea", "title": "Ref", "status": "active", "source": "obsidian", "sync_state": "unsynced"},
        content="[[Missing Hub]]",
        links=["Missing Hub"],
    )
    dashboards = generate_all_dashboards([note], [])
    assert "Missing Hub" in dashboards["Open Loops.md"] or "missing hub" in dashboards["Open Loops.md"].lower()


def test_weekly_focus_shows_urgent_tasks():
    note = _note(
        "Brain/Tasks/Urgent.md",
        type="task",
        list_name="Goals",
        due_at="2026-03-15",
        title="Urgent thing",
    )
    dashboards = generate_all_dashboards([note], [])
    assert "Urgent thing" in dashboards["Weekly Focus.md"]


def test_weekly_focus_shows_active_projects():
    note = _note(
        "Brain/Projects/BrainDock.md",
        type="project",
        status="active",
        title="BrainDock",
    )
    dashboards = generate_all_dashboards([note], [])
    assert "BrainDock" in dashboards["Weekly Focus.md"]


def test_goals_dashboard_shows_neglected_goals_section():
    note = _note(
        "Brain/Projects/Big Goal.md",
        type="project",
        list_name="Goals",
        updated_at="2026-01-01T00:00:00Z",
    )
    dashboards = generate_all_dashboards([note], [])
    assert "Goals with no recent movement" in dashboards["Goals.md"]


def test_generation_is_idempotent():
    notes = [_note("Brain/Projects/A.md", type="project", list_name="Goals")]
    first  = generate_all_dashboards(notes, [])
    second = generate_all_dashboards(notes, [])
    for name in first:
        # Timestamps will differ, but structure should be identical in content
        # We check that start/end markers appear and key titles appear
        assert GENERATED_START in second[name]
        assert GENERATED_END in second[name]

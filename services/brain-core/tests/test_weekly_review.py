"""Tests for brain_core.weekly_review."""

from datetime import date

from brain_core.models import NoteSnapshot, ReminderSnapshot
from brain_core.weekly_review import generate_weekly_review


def _note(path: str, content: str = "", links=None, **fm_overrides) -> NoteSnapshot:
    base = {
        "brain_id": "bd_20260314_test01",
        "type": "idea",
        "title": path.split("/")[-1].replace(".md", ""),
        "status": "active",
        "source": "obsidian",
        "sync_state": "unsynced",
        "created_at": "2026-03-11T10:00:00Z",
        "updated_at": "2026-03-13T10:00:00Z",
    }
    base.update(fm_overrides)
    return NoteSnapshot(note_path=path, frontmatter=base, content=content, links=links or [])


def test_weekly_review_and_synthesis_include_core_sections():
    notes = [
        _note("Brain/Projects/BrainDock.md", type="project"),
        _note("Brain/Research/Obsidian.md", type="research", summary="one-paragraph synthesis"),
        _note("Brain/Tasks/Ship.md", type="task", status="done", completed_at="2026-03-13T12:00:00Z"),
        _note("Brain/Ideas/Ref.md", content="Need [[Topic Hub]].", links=["Topic Hub"]),
    ]
    reminders = [ReminderSnapshot(id="r1", list_name="Goals", title="Follow up")]
    result = generate_weekly_review(notes, reminders, review_date=date(2026, 3, 14))

    assert "Tasks added this week" in result.review_content
    assert "Tasks completed this week" in result.review_content
    assert "Suggested restructures" in result.review_content
    assert "Open loops from reminders" in result.synthesis_content
    assert "What changed this week" in result.synthesis_content
    assert result.review_path.endswith("2026-W11 Weekly Review.md")
    assert result.synthesis_path.endswith("2026-W11 Synthesis.md")


def test_weekly_review_contains_focus_and_cleanup_recommendations():
    note = _note("Brain/Tasks/Critical.md", type="task", list_name="Goals", due_at="2026-03-14T09:00:00Z")
    result = generate_weekly_review([note], [], review_date=date(2026, 3, 14))
    assert "Focus recommendation" in result.review_content
    assert "Cleanup suggestion" in result.review_content

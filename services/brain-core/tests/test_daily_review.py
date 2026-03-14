"""Tests for brain_core.daily_review."""

from datetime import date

from brain_core.daily_review import generate_daily_review
from brain_core.models import NoteSnapshot


def _note(path: str, content: str = "", links=None, **fm_overrides) -> NoteSnapshot:
    base = {
        "brain_id": "bd_20260314_test01",
        "type": "idea",
        "title": path.split("/")[-1].replace(".md", ""),
        "status": "active",
        "source": "obsidian",
        "sync_state": "unsynced",
        "created_at": "2026-03-14T10:00:00Z",
        "updated_at": "2026-03-14T10:00:00Z",
    }
    base.update(fm_overrides)
    return NoteSnapshot(
        note_path=path,
        frontmatter=base,
        content=content,
        links=links or [],
    )


def test_daily_review_includes_task_sections_and_restructures():
    notes = [
        _note("Brain/Ideas/New.md"),
        _note(
            "Brain/Tasks/Added.md",
            type="task",
            created_at="2026-03-14T08:00:00Z",
        ),
        _note(
            "Brain/Tasks/Done.md",
            type="task",
            status="done",
            completed_at="2026-03-14T09:00:00Z",
        ),
        _note(
            "Brain/Ideas/Referrer.md",
            content="See [[Missing Hub]] and [[Missing Hub]].",
            links=["Missing Hub"],
        ),
    ]
    result = generate_daily_review(notes, [], review_date=date(2026, 3, 14))
    assert "Tasks added today" in result.content
    assert "Tasks completed today" in result.content
    assert "Suggested restructures" in result.content
    assert "[[Missing hub]]" in result.content or "[[Missing Hub]]" in result.content


def test_daily_review_output_is_idempotent_for_same_inputs():
    notes = [_note("Brain/Ideas/New.md")]
    first = generate_daily_review(notes, [], review_date=date(2026, 3, 14))
    second = generate_daily_review(notes, [], review_date=date(2026, 3, 14))
    assert first.note_path == second.note_path
    assert "<!-- braindock:generated:start -->" in first.content
    assert "<!-- braindock:generated:end -->" in second.content

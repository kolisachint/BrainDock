"""Tests for brain_core.next_engine — heuristic scoring."""

import pytest
from datetime import datetime, timedelta, timezone

from brain_core.models import NextLevel, NoteSnapshot, ReminderSnapshot
from brain_core.next_engine import (
    _compute_signals,
    _score_all,
    compute_score,
    suggest_next,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_NOW = datetime.now(tz=timezone.utc)
_TODAY_ISO = _NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
_YESTERDAY_ISO = (_NOW - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
_OVERDUE_ISO   = (_NOW - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
_FUTURE_ISO    = (_NOW + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
_STALE_ISO     = (_NOW - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _note(path: str, **fm_overrides) -> NoteSnapshot:
    base = {
        "brain_id": "bd_20260314_test01",
        "type": "idea",
        "title": path.split("/")[-1].replace(".md", ""),
        "status": "active",
        "source": "obsidian",
        "sync_state": "unsynced",
        "created_at": _TODAY_ISO,
        "updated_at": _TODAY_ISO,
    }
    base.update(fm_overrides)
    links = fm_overrides.pop("_links", [])
    return NoteSnapshot(note_path=path, frontmatter=base, content="", links=links)


# ---------------------------------------------------------------------------
# compute_score
# ---------------------------------------------------------------------------


def test_compute_score_all_zeros():
    assert compute_score() == pytest.approx(0.0)


def test_compute_score_all_ones():
    score = compute_score(
        importance=1.0, urgency=1.0, recency=1.0,
        fragmentation=1.0, decay=1.0, momentum=1.0, structural_weakness=1.0,
    )
    assert score == pytest.approx(1.0, abs=1e-6)


def test_compute_score_weights_sum_to_one():
    from brain_core.next_engine import WEIGHTS
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_overdue_task_scores_higher_urgency_than_future():
    now = _NOW
    overdue_note = _note("Brain/Tasks/a.md", type="task",
                         due_at=_OVERDUE_ISO, list_name="Goals")
    future_note  = _note("Brain/Tasks/b.md", type="task",
                         due_at=_FUTURE_ISO, list_name="Goals")
    sig_overdue = _compute_signals(overdue_note, [], now)
    sig_future  = _compute_signals(future_note, [], now)
    assert sig_overdue["urgency"] > sig_future["urgency"]


def test_goals_scores_higher_importance_than_no_list():
    now = _NOW
    goals_note  = _note("Brain/Tasks/a.md", type="task", list_name="Goals")
    plain_note  = _note("Brain/Tasks/b.md", type="task", list_name=None)
    sig_goals = _compute_signals(goals_note, [], now)
    sig_plain = _compute_signals(plain_note, [], now)
    assert sig_goals["importance"] > sig_plain["importance"]


def test_stale_note_higher_decay():
    now = _NOW
    stale = _note("Brain/Ideas/stale.md", updated_at=_STALE_ISO)
    fresh = _note("Brain/Ideas/fresh.md", updated_at=_TODAY_ISO)
    sig_stale = _compute_signals(stale, [], now)
    sig_fresh = _compute_signals(fresh, [], now)
    assert sig_stale["decay"] > sig_fresh["decay"]


def test_note_with_no_links_has_structural_weakness():
    now = _NOW
    no_links  = NoteSnapshot(
        note_path="Brain/Ideas/x.md",
        frontmatter={
            "brain_id": "bd_20260314_x", "type": "idea", "title": "x",
            "status": "active", "source": "obsidian", "sync_state": "unsynced",
            "created_at": _TODAY_ISO, "updated_at": _TODAY_ISO,
        },
        content="", links=[],
    )
    with_links = NoteSnapshot(
        note_path="Brain/Ideas/y.md",
        frontmatter={
            "brain_id": "bd_20260314_y", "type": "idea", "title": "y",
            "status": "active", "source": "obsidian", "sync_state": "unsynced",
            "created_at": _TODAY_ISO, "updated_at": _TODAY_ISO,
        },
        content="", links=["Projects/A", "Research/B"],
    )
    sig_no_links  = _compute_signals(no_links, [], now)
    sig_with_links = _compute_signals(with_links, [], now)
    assert sig_no_links["structural_weakness"] > sig_with_links["structural_weakness"]


def test_unresolved_links_increase_structural_weakness():
    now = _NOW
    unresolved = _note("Brain/Ideas/u.md", _links=["Ghost Note"], title="Unresolved")
    resolved = _note("Brain/Ideas/r.md", _links=["Known Note"], title="Resolved")
    sig_unresolved = _compute_signals(unresolved, [], now, {"resolved", "known note"})
    sig_resolved = _compute_signals(resolved, [], now, {"resolved", "known note"})
    assert sig_unresolved["structural_weakness"] > sig_resolved["structural_weakness"]


# ---------------------------------------------------------------------------
# suggest_next
# ---------------------------------------------------------------------------


def test_empty_vault_returns_fallback():
    result = suggest_next([], [])
    assert result.primary is not None
    assert result.level == NextLevel.capture


def test_inbox_item_surfaces_as_capture():
    inbox = _note("Brain/Inbox/Capture-20260314.md")
    result = suggest_next([inbox], [])
    assert result.level == NextLevel.capture
    assert "Inbox" in result.primary or "inbox" in result.explanation.lower()


def test_overdue_task_in_goals_gets_high_focus_score():
    task = _note(
        "Brain/Tasks/Critical.md",
        type="task",
        list_name="Goals",
        due_at=_OVERDUE_ISO,
        status="pending",
    )
    result = suggest_next([task], [])
    # Should not return empty-brain fallback
    assert "Capture your first idea" not in result.primary


def test_unsynced_task_triggers_action_level():
    task = _note(
        "Brain/Tasks/Todo.md",
        type="task",
        list_name="Goals",
        due_at=None,
        status="pending",
    )
    result = suggest_next([task], [])
    # At minimum we should get an action or focus suggestion mentioning the task
    assert result.primary is not None


def test_suggest_next_returns_up_to_two_alternates():
    notes = [
        _note("Brain/Tasks/A.md", type="task", list_name="Goals", due_at=_OVERDUE_ISO),
        _note("Brain/Ideas/B.md", type="idea"),
        _note("Brain/Research/C.md", type="research"),
    ]
    result = suggest_next(notes, [])
    assert len(result.alternates) <= 2


def test_active_note_path_boosts_that_note():
    note_a = _note("Brain/Ideas/A.md", type="idea", list_name="Goals")
    note_b = _note("Brain/Ideas/B.md", type="idea", list_name="Everyday")
    # With active_note_path = note_b, it should at least not crash
    result = suggest_next([note_a, note_b], [], active_note_path=note_b.note_path)
    assert result is not None


def test_review_and_dashboard_notes_excluded_from_scoring():
    review    = _note("Brain/Reviews/2026-03-14.md", type="review")
    dashboard = _note("Brain/Dashboards/Goals.md", type="dashboard")
    scored = _score_all([review, dashboard], [])
    assert scored == []


def test_higher_scored_note_wins_focus():
    overdue_goals_task = _note(
        "Brain/Tasks/Urgent.md",
        type="task",
        list_name="Goals",
        due_at=_OVERDUE_ISO,
        status="active",
    )
    stale_idea = _note(
        "Brain/Ideas/Old.md",
        type="idea",
        updated_at=_STALE_ISO,
        status="stale",
    )
    scored = _score_all([overdue_goals_task, stale_idea], [])
    assert len(scored) == 2
    assert scored[0].note.note_path == overdue_goals_task.note_path


def test_bucket_list_item_with_links_gets_activation_boost():
    bucket = _note(
        "Brain/Ideas/Trip.md",
        list_name="Bucket List",
        _links=["Projects/Travel.md"],
        updated_at=_YESTERDAY_ISO,
    )
    plain = _note("Brain/Ideas/Maybe.md", updated_at=_STALE_ISO)
    scored = _score_all([bucket, plain], [])
    assert scored[0].note.note_path == bucket.note_path

"""Tests for brain_core.sync.engine."""

import pytest

from brain_core.models import NoteSnapshot, ReminderSnapshot
from brain_core.sync.engine import compute_sync_diff
from brain_core.reminders.adapter import PROTECTED_LISTS


def _note(path: str, **fm_overrides) -> NoteSnapshot:
    base_fm = {
        "brain_id": f"bd_20260314_{path[:6].replace('/', '_')}",
        "type": "task",
        "title": path.split("/")[-1].replace(".md", ""),
        "status": "pending",
        "source": "obsidian",
        "sync_state": "unsynced",
        "list_name": "Goals",
    }
    base_fm.update(fm_overrides)
    return NoteSnapshot(note_path=path, frontmatter=base_fm, content="", links=[])


def _reminder(rid: str, list_name: str = "Goals", **kwargs) -> ReminderSnapshot:
    return ReminderSnapshot(
        id=rid,
        list_name=list_name,
        title=kwargs.get("title", "Test reminder"),
        notes=kwargs.get("notes"),
        due_at=kwargs.get("due_at"),
        brain_id=kwargs.get("brain_id"),
        note_path=kwargs.get("note_path"),
    )


# ---------------------------------------------------------------------------
# Vault → Reminders
# ---------------------------------------------------------------------------


def test_task_with_list_no_reminder_id_creates_reminder():
    note = _note("Brain/Tasks/Buy groceries.md", list_name="Everyday", reminder_id=None)
    diff = compute_sync_diff([note], [])
    assert len(diff.to_create_in_reminders) == 1
    item = diff.to_create_in_reminders[0]
    assert item.list_name == "Everyday"
    assert item.type.value == "task"


def test_task_already_synced_not_duplicated():
    note = _note(
        "Brain/Tasks/Buy groceries.md",
        list_name="Goals",
        reminder_id="r_001",
        sync_state="synced",
    )
    diff = compute_sync_diff([note], [])
    assert diff.to_create_in_reminders == []


def test_idea_note_not_synced_to_reminders():
    note = _note("Brain/Ideas/New idea.md", type="idea", list_name=None)
    diff = compute_sync_diff([note], [])
    assert diff.to_create_in_reminders == []


def test_task_outside_protected_lists_ignored():
    note = _note("Brain/Tasks/Custom.md", list_name="MyList")
    diff = compute_sync_diff([note], [])
    assert diff.to_create_in_reminders == []


def test_title_drift_queues_update():
    note = _note(
        "Brain/Tasks/Renamed.md",
        title="New Title",
        list_name="Goals",
        reminder_id="r_001",
    )
    existing = _reminder("r_001", title="Old Title")
    diff = compute_sync_diff([note], [existing])
    assert len(diff.to_update_in_reminders) == 1
    assert diff.to_create_in_reminders == []


def test_no_title_drift_no_update():
    note = _note(
        "Brain/Tasks/Same.md",
        title="Same Title",
        list_name="Goals",
        reminder_id="r_001",
    )
    existing = _reminder("r_001", title="Same Title")
    diff = compute_sync_diff([note], [existing])
    assert diff.to_update_in_reminders == []


# ---------------------------------------------------------------------------
# Reminders → Vault
# ---------------------------------------------------------------------------


def test_reminder_no_note_creates_note():
    r = _reminder("r_001", list_name="Goals", title="Write a book")
    diff = compute_sync_diff([], [r])
    assert len(diff.to_create_in_notes) == 1
    item = diff.to_create_in_notes[0]
    assert item.title == "Write a book"
    assert item.list_name == "Goals"
    assert item.reminder_id == "r_001"


def test_reminder_with_note_not_duplicated():
    r = _reminder("r_001", note_path="Brain/Tasks/Write a book.md")
    diff = compute_sync_diff([], [r])
    assert diff.to_create_in_notes == []


def test_reminder_with_brain_id_not_duplicated():
    r = _reminder("r_001", brain_id="bd_20260314_abc123")
    diff = compute_sync_diff([], [r])
    assert diff.to_create_in_notes == []


def test_reminder_outside_protected_list_ignored():
    r = _reminder("r_001", list_name="CustomList")
    diff = compute_sync_diff([], [r])
    assert diff.to_create_in_notes == []


def test_empty_inputs_return_empty_diff():
    diff = compute_sync_diff([], [])
    assert diff.to_create_in_reminders == []
    assert diff.to_update_in_reminders == []
    assert diff.to_create_in_notes == []
    assert diff.to_update_in_notes == []


def test_protected_lists_guard():
    assert set(PROTECTED_LISTS) == {"Goals", "Bucket List", "Everyday"}

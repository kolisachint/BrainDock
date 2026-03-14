"""Tests for brain_core.note_writer."""

import pytest

from brain_core.models import BrainItem, ItemSource, ItemStatus, ItemType, SyncState
from brain_core.note_writer import (
    build_append_entry,
    build_frontmatter,
    build_note_body,
    build_note_content,
    resolve_note_path,
    sanitize_title,
)


# ---------------------------------------------------------------------------
# sanitize_title
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("Build AI workflow",           "Build AI workflow"),
    ('Title with "quotes"',         "Title with quotes"),
    ("Title/with/slashes",          "Titlewithslashes"),
    ("Title: with colon",           "Title with colon"),
    ("  leading spaces  ",          "leading spaces"),
    ("a" * 100,                     "a" * 80),
    ("Title [with] brackets",       "Title with brackets"),
    ("Title #with hash",            "Title with hash"),
])
def test_sanitize_title(raw: str, expected: str):
    assert sanitize_title(raw) == expected


# ---------------------------------------------------------------------------
# resolve_note_path
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item_type,title,expected_suffix", [
    (ItemType.idea,     "Build AI workflow",   "Ideas/Build AI workflow.md"),
    (ItemType.research, "Research Obsidian",   "Research/Research Obsidian.md"),
    (ItemType.project,  "BrainDock",           "Projects/BrainDock.md"),
    (ItemType.task,     "Fix the bug",         "Tasks/Fix the bug.md"),
    (ItemType.review,   "Weekly review",       "Reviews/Weekly review.md"),
    (ItemType.dashboard,"Goals",               "Dashboards/Goals.md"),
])
def test_resolve_note_path(item_type: ItemType, title: str, expected_suffix: str):
    path = resolve_note_path("Brain", item_type, title)
    assert path == f"Brain/{expected_suffix}"


def test_resolve_note_path_sanitizes_title():
    path = resolve_note_path("Brain", ItemType.idea, "Title: with colon/slash")
    assert "/" not in path.split("/")[-1]  # filename part has no slashes


# ---------------------------------------------------------------------------
# build_frontmatter
# ---------------------------------------------------------------------------

def _make_item(**kwargs) -> BrainItem:
    defaults = dict(
        brain_id="bd_20260314_test01",
        type=ItemType.idea,
        title="Test Idea",
        status=ItemStatus.active,
        source=ItemSource.obsidian,
        sync_state=SyncState.unsynced,
    )
    defaults.update(kwargs)
    return BrainItem(**defaults)


def test_frontmatter_required_fields():
    item = _make_item()
    fm = build_frontmatter(item)
    assert "brain_id: bd_20260314_test01" in fm
    assert "type: idea" in fm
    assert 'title: "Test Idea"' in fm
    assert "status: active" in fm
    assert "source: obsidian" in fm
    assert "created_at:" in fm
    assert "updated_at:" in fm
    assert "sync_state: unsynced" in fm
    assert fm.startswith("---")
    assert fm.endswith("---")


def test_frontmatter_optional_fields_present_when_set():
    item = _make_item(
        list_name="Goals",
        reminder_id="mock_0001",
        due_at="2026-03-20T09:00:00Z",
    )
    fm = build_frontmatter(item)
    assert "list_name: Goals" in fm
    assert "reminder_id: mock_0001" in fm
    assert "due_at: 2026-03-20T09:00:00Z" in fm


def test_frontmatter_optional_fields_absent_when_none():
    item = _make_item()
    fm = build_frontmatter(item)
    assert "list_name" not in fm
    assert "reminder_id" not in fm
    assert "due_at" not in fm


def test_frontmatter_tags():
    item = _make_item(tags=["ai", "obsidian"])
    fm = build_frontmatter(item)
    assert "tags: [ai, obsidian]" in fm


def test_frontmatter_escapes_double_quotes_in_title():
    item = _make_item(title='Say "hello"')
    fm = build_frontmatter(item)
    assert 'title: "Say \\"hello\\""' in fm


# ---------------------------------------------------------------------------
# build_note_body
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item_type,expected_heading", [
    (ItemType.idea,     "## The idea"),
    (ItemType.research, "## Summary"),
    (ItemType.project,  "## Goal"),
    (ItemType.task,     "## Context"),
])
def test_build_note_body_has_expected_sections(item_type: ItemType, expected_heading: str):
    body = build_note_body(item_type, "My Title")
    assert "# My Title" in body
    assert expected_heading in body


# ---------------------------------------------------------------------------
# build_note_content
# ---------------------------------------------------------------------------

def test_build_note_content_structure():
    item = _make_item()
    content = build_note_content(item)
    assert content.startswith("---")
    assert "\n\n# Test Idea" in content


# ---------------------------------------------------------------------------
# build_append_entry
# ---------------------------------------------------------------------------

def test_build_append_entry_contains_text():
    entry = build_append_entry("Follow up on this idea")
    assert "Follow up on this idea" in entry
    assert "Captured" in entry
    assert "---" in entry


# ---------------------------------------------------------------------------
# Mock adapter
# ---------------------------------------------------------------------------

from brain_core.reminders.mock_adapter import MockRemindersAdapter
from brain_core.reminders.adapter import PROTECTED_LISTS


def test_mock_adapter_create_and_list():
    adapter = MockRemindersAdapter()
    r = adapter.create_reminder("Goals", "Test reminder", brain_id="bd_20260314_test01")
    assert r.id == "mock_0001"
    assert r.list_name == "Goals"
    listed = adapter.list_reminders(["Goals"])
    assert len(listed) == 1
    assert listed[0].title == "Test reminder"


def test_mock_adapter_rejects_unlisted_list():
    adapter = MockRemindersAdapter()
    with pytest.raises(ValueError, match="Allowed lists"):
        adapter.create_reminder("MyCustomList", "Test")


def test_mock_adapter_update():
    adapter = MockRemindersAdapter()
    r = adapter.create_reminder("Everyday", "Original title")
    updated = adapter.update_reminder(r.id, title="Updated title")
    assert updated.title == "Updated title"
    assert updated.list_name == "Everyday"


def test_mock_adapter_complete():
    adapter = MockRemindersAdapter()
    r = adapter.create_reminder("Goals", "Complete me")
    adapter.complete_reminder(r.id)
    # Completed reminders are excluded from list_reminders()
    assert adapter.list_reminders() == []
    # But visible in all_reminders()
    all_r = adapter.all_reminders()
    assert len(all_r) == 1
    assert all_r[0].completed_at is not None


def test_mock_adapter_update_missing_raises():
    adapter = MockRemindersAdapter()
    with pytest.raises(KeyError):
        adapter.update_reminder("nonexistent_id")


def test_mock_adapter_complete_missing_raises():
    adapter = MockRemindersAdapter()
    with pytest.raises(KeyError):
        adapter.complete_reminder("nonexistent_id")


def test_protected_lists_unchanged():
    assert set(PROTECTED_LISTS) == {"Goals", "Bucket List", "Everyday"}

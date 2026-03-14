"""
BrainDock sync engine — two-way diff computation.

Takes snapshots of the current vault state and reminder state, then returns
a SyncDiff describing what needs to be created or updated on each side.

Current implementation: mock-mode only.  All reminder mutations go through
MockRemindersAdapter (no real Apple Reminders calls yet).

TODO (Milestone 4): wire in real RemindersAdapter when mock=False.

Rules that are ALWAYS enforced:
  - Only reminders in Goals, Bucket List, or Everyday are managed.
  - We never rename, merge, or delete a protected list.
  - A note with sync_state="synced" and matching reminder is left untouched.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from ..id_gen import new_brain_id
from ..models import (
    BrainItem,
    ItemSource,
    ItemStatus,
    ItemType,
    NoteSnapshot,
    ReminderSnapshot,
    SyncDiff,
    SyncState,
)
from ..reminders.adapter import PROTECTED_LISTS

# Required frontmatter fields for a note to be considered "complete".
_REQUIRED_FM_FIELDS = {"brain_id", "type", "title", "status", "source", "sync_state"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compute_sync_diff(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
) -> SyncDiff:
    """
    Compute a SyncDiff between vault notes and Apple Reminders snapshots.

    Logic:
      Vault → Reminders:
        - Task notes with a protected list_name but no reminder_id
          → to_create_in_reminders
        - Task notes with reminder_id where the title has drifted
          → to_update_in_reminders

      Reminders → Vault:
        - Reminders with no note_path and no brain_id
          → to_create_in_notes (plugin will write the note)

    Args:
        notes:     NoteSnapshot list from the Obsidian vault.
        reminders: ReminderSnapshot list from Apple Reminders (may be empty for mock).

    Returns:
        SyncDiff with four lists of BrainItem operations.
    """
    diff = SyncDiff()

    # Index reminders for fast lookup
    reminder_by_id: Dict[str, ReminderSnapshot] = {r.id: r for r in reminders}
    reminder_by_brain_id: Dict[str, ReminderSnapshot] = {
        r.brain_id: r for r in reminders if r.brain_id
    }

    # --- Vault → Reminders ---------------------------------------------------
    for note in notes:
        fm = note.frontmatter
        item_type = fm.get("type")
        list_name = fm.get("list_name")
        brain_id = fm.get("brain_id")
        reminder_id = fm.get("reminder_id")
        sync_state = fm.get("sync_state", "unsynced")

        # Only process task notes that belong to a protected list
        if item_type != "task" or list_name not in PROTECTED_LISTS:
            continue

        if not reminder_id:
            # Task has no linked reminder → create one
            diff.to_create_in_reminders.append(
                _note_to_brain_item(note, brain_id or new_brain_id())
            )
        else:
            # Task already has a reminder — check if title drifted
            existing = reminder_by_id.get(reminder_id)
            if existing and existing.title != fm.get("title", ""):
                diff.to_update_in_reminders.append(
                    _note_to_brain_item(note, brain_id or new_brain_id())
                )

    # --- Reminders → Vault ---------------------------------------------------
    for reminder in reminders:
        if reminder.list_name not in PROTECTED_LISTS:
            continue  # Never touch reminders outside protected lists

        has_note = bool(reminder.note_path or reminder.brain_id)
        if not has_note:
            # Reminder with no vault note → create one
            diff.to_create_in_notes.append(
                _reminder_to_brain_item(reminder)
            )

    return diff


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _note_to_brain_item(note: NoteSnapshot, brain_id: str) -> BrainItem:
    fm = note.frontmatter
    try:
        status = ItemStatus(fm.get("status", "pending"))
    except ValueError:
        status = ItemStatus.pending
    return BrainItem(
        brain_id=brain_id,
        type=ItemType.task,
        title=fm.get("title", note.note_path.split("/")[-1].replace(".md", "")),
        status=status,
        source=ItemSource.obsidian,
        list_name=fm.get("list_name"),
        note_path=note.note_path,
        reminder_id=fm.get("reminder_id"),
        due_at=fm.get("due_at"),
        sync_state=SyncState.unsynced,
    )


def _reminder_to_brain_item(reminder: ReminderSnapshot) -> BrainItem:
    return BrainItem(
        brain_id=reminder.brain_id or new_brain_id(),
        type=ItemType.task,
        title=reminder.title,
        status=ItemStatus.pending,
        source=ItemSource.reminders,
        list_name=reminder.list_name,
        reminder_id=reminder.id,
        due_at=reminder.due_at,
        sync_state=SyncState.unsynced,
    )

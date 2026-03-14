"""
In-memory mock implementation of the RemindersAdapter.

Used in:
  - unit tests (no macOS dependency)
  - development mode (BRAINDOCK_REMINDERS_MOCK=true)
  - CI environments

The mock stores state in a plain list. It honours the PROTECTED_LISTS guard and
supports all four adapter operations identically to what the real adapter will do.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from ..models import ReminderSnapshot
from .adapter import PROTECTED_LISTS, RemindersAdapter


class MockRemindersAdapter(RemindersAdapter):
    """
    In-memory Apple Reminders stub.

    State is reset on each instantiation — use a single shared instance within
    a request or test scope to observe state changes.
    """

    def __init__(self) -> None:
        self._store: Dict[str, ReminderSnapshot] = {}  # id → snapshot
        self._counter: int = 0

    # ------------------------------------------------------------------
    # RemindersAdapter interface
    # ------------------------------------------------------------------

    def list_reminders(
        self,
        list_names: Optional[List[str]] = None,
    ) -> List[ReminderSnapshot]:
        """Return all stored reminders, optionally filtered by list name."""
        items = list(self._store.values())
        if list_names is not None:
            items = [r for r in items if r.list_name in list_names]
        # Return only non-completed items (mirrors Apple Reminders default view)
        return [r for r in items if r.completed_at is None]

    def create_reminder(
        self,
        list_name: str,
        title: str,
        notes: Optional[str] = None,
        due_at: Optional[str] = None,
        brain_id: Optional[str] = None,
    ) -> ReminderSnapshot:
        """Create a reminder and store it in memory."""
        if list_name not in PROTECTED_LISTS:
            raise ValueError(
                f"Cannot create reminder in '{list_name}'. "
                f"Allowed lists: {PROTECTED_LISTS}"
            )
        self._counter += 1
        reminder_id = f"mock_{self._counter:04d}"
        snapshot = ReminderSnapshot(
            id=reminder_id,
            list_name=list_name,
            title=title,
            notes=notes,
            due_at=due_at,
            brain_id=brain_id,
        )
        self._store[reminder_id] = snapshot
        return snapshot

    def update_reminder(
        self,
        reminder_id: str,
        title: Optional[str] = None,
        notes: Optional[str] = None,
        due_at: Optional[str] = None,
    ) -> ReminderSnapshot:
        """Update fields on an existing stored reminder."""
        if reminder_id not in self._store:
            raise KeyError(f"Reminder '{reminder_id}' not found in mock store.")
        existing = self._store[reminder_id]
        updates = {}
        if title is not None:
            updates["title"] = title
        if notes is not None:
            updates["notes"] = notes
        if due_at is not None:
            updates["due_at"] = due_at
        updated = existing.model_copy(update=updates)
        self._store[reminder_id] = updated
        return updated

    def complete_reminder(self, reminder_id: str) -> None:
        """Mark a reminder as completed by setting completed_at."""
        if reminder_id not in self._store:
            raise KeyError(f"Reminder '{reminder_id}' not found in mock store.")
        existing = self._store[reminder_id]
        completed = existing.model_copy(
            update={"completed_at": datetime.now(tz=timezone.utc).isoformat()}
        )
        self._store[reminder_id] = completed

    # ------------------------------------------------------------------
    # Test/debug helpers (not part of the base interface)
    # ------------------------------------------------------------------

    def all_reminders(self) -> List[ReminderSnapshot]:
        """Return all reminders including completed ones (for assertions)."""
        return list(self._store.values())

    def reset(self) -> None:
        """Clear all stored reminders. Useful between test cases."""
        self._store.clear()
        self._counter = 0

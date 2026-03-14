"""
Apple Reminders adapter — abstract base class.

Concrete implementations:
  - MockRemindersAdapter         (brain_core/reminders/mock_adapter.py)       ← default
  - AppleScriptRemindersAdapter  (brain_core/reminders/applescript_adapter.py) ← macOS real

IMPORTANT: The three protected lists below must NEVER be renamed, merged, or
deleted by any code path in this service.

Feature flag:
  BRAINDOCK_REMINDERS_MOCK=true  (default) → MockRemindersAdapter
  BRAINDOCK_REMINDERS_MOCK=false           → AppleScriptRemindersAdapter (macOS only)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from ..models import ReminderSnapshot

# Lists that must remain intact across all code paths.
PROTECTED_LISTS: tuple[str, ...] = ("Goals", "Bucket List", "Everyday")


class RemindersAdapter(ABC):
    """Abstract interface for Apple Reminders CRUD."""

    @abstractmethod
    def list_reminders(
        self,
        list_names: Optional[List[str]] = None,
    ) -> List[ReminderSnapshot]:
        """
        Return reminders from the specified lists (or all protected lists if None).

        Args:
            list_names: Filter to these list names. None → return all.

        Returns:
            List of ReminderSnapshot objects (non-completed only).
        """

    @abstractmethod
    def create_reminder(
        self,
        list_name: str,
        title: str,
        notes: Optional[str] = None,
        due_at: Optional[str] = None,
        brain_id: Optional[str] = None,
    ) -> ReminderSnapshot:
        """
        Create a new reminder in *list_name*.

        Args:
            list_name: Must be one of PROTECTED_LISTS.
            title:     Reminder title.
            notes:     Optional body / context.
            due_at:    Optional ISO datetime string.
            brain_id:  BrainDock correlation ID embedded in the notes field.

        Raises:
            ValueError: if list_name is not in PROTECTED_LISTS.
        """

    @abstractmethod
    def update_reminder(
        self,
        reminder_id: str,
        title: Optional[str] = None,
        notes: Optional[str] = None,
        due_at: Optional[str] = None,
    ) -> ReminderSnapshot:
        """
        Update fields on an existing reminder.

        Raises:
            KeyError: if reminder_id is not found.
        """

    @abstractmethod
    def complete_reminder(self, reminder_id: str) -> None:
        """
        Mark a reminder as completed.

        Raises:
            KeyError: if reminder_id is not found.
        """


def get_adapter(mock: bool = True) -> RemindersAdapter:
    """
    Factory that returns the appropriate adapter based on *mock* flag.

    Args:
        mock: If True (default), returns MockRemindersAdapter (safe for dev/CI).
              If False, returns AppleScriptRemindersAdapter (macOS only).
              Controlled via BRAINDOCK_REMINDERS_MOCK env var.
    """
    if mock:
        from .mock_adapter import MockRemindersAdapter
        return MockRemindersAdapter()

    from .applescript_adapter import AppleScriptRemindersAdapter
    return AppleScriptRemindersAdapter()

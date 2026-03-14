"""
AppleScript/JXA-based Apple Reminders adapter for macOS.

Uses osascript with JavaScript for Automation (JXA) to read and write Apple
Reminders.  JXA outputs JSON directly, which avoids locale-dependent date
parsing problems that arise with plain AppleScript.

Availability: macOS 10.10+ (Yosemite) — JXA introduced in OS X Yosemite.
Feature flag: BRAINDOCK_REMINDERS_MOCK=false enables this adapter.

brain_id and note_path are stored in the reminder's "notes" / body field
using a simple key: value format:
    brain_id: bd_20260314_k7mx2q
    note_path: Brain/Goals/My Goal.md
"""

from __future__ import annotations

import json
import subprocess
from typing import List, Optional

from .adapter import PROTECTED_LISTS, RemindersAdapter
from ..models import ReminderSnapshot


# ---------------------------------------------------------------------------
# JXA scripts (kept as module-level constants for readability)
# ---------------------------------------------------------------------------

_LIST_SCRIPT = """
(function() {
    var app = Application('Reminders');
    var listNames = {list_names_json};
    var result = [];
    for (var i = 0; i < listNames.length; i++) {
        var name = listNames[i];
        try {
            var lists = app.lists.whose({name: name})();
            if (lists.length === 0) continue;
            var theList = lists[0];
            var reminders = theList.reminders.whose({completed: false})();
            for (var j = 0; j < reminders.length; j++) {
                var r = reminders[j];
                var dueDate = null;
                try { dueDate = r.dueDate().toISOString(); } catch(e) {}
                result.push({
                    id: r.id(),
                    list_name: name,
                    title: r.name(),
                    notes: r.body() || '',
                    due_date: dueDate
                });
            }
        } catch(e) {}
    }
    return JSON.stringify(result);
})();
"""

_CREATE_SCRIPT = """
(function() {
    var app = Application('Reminders');
    var listName = {list_name_json};
    var title = {title_json};
    var notes = {notes_json};
    var dueDate = {due_date_json};

    var lists = app.lists.whose({name: listName})();
    if (lists.length === 0) return JSON.stringify({error: 'List not found: ' + listName});
    var theList = lists[0];

    var props = {name: title, body: notes};
    if (dueDate) props.dueDate = new Date(dueDate);

    var reminder = app.Reminder(props);
    theList.reminders.push(reminder);

    return JSON.stringify({id: reminder.id(), list_name: listName});
})();
"""

_UPDATE_SCRIPT = """
(function() {
    var app = Application('Reminders');
    var targetId = {reminder_id_json};
    var newTitle = {title_json};
    var newNotes = {notes_json};
    var newDueDate = {due_date_json};
    var listNames = {list_names_json};

    var found = null;
    for (var i = 0; i < listNames.length; i++) {
        try {
            var lists = app.lists.whose({name: listNames[i]})();
            if (lists.length === 0) continue;
            var reminders = lists[0].reminders();
            for (var j = 0; j < reminders.length; j++) {
                if (reminders[j].id() === targetId) {
                    found = reminders[j];
                    break;
                }
            }
            if (found) break;
        } catch(e) {}
    }

    if (!found) return JSON.stringify({error: 'Reminder not found: ' + targetId});
    if (newTitle !== null) found.name = newTitle;
    if (newNotes !== null) found.body = newNotes;
    if (newDueDate !== null) found.dueDate = new Date(newDueDate);

    return JSON.stringify({id: found.id()});
})();
"""

_COMPLETE_SCRIPT = """
(function() {
    var app = Application('Reminders');
    var targetId = {reminder_id_json};
    var listNames = {list_names_json};

    for (var i = 0; i < listNames.length; i++) {
        try {
            var lists = app.lists.whose({name: listNames[i]})();
            if (lists.length === 0) continue;
            var reminders = lists[0].reminders();
            for (var j = 0; j < reminders.length; j++) {
                if (reminders[j].id() === targetId) {
                    reminders[j].completed = true;
                    return JSON.stringify({ok: true});
                }
            }
        } catch(e) {}
    }
    return JSON.stringify({error: 'Reminder not found: ' + targetId});
})();
"""


# ---------------------------------------------------------------------------
# Adapter implementation
# ---------------------------------------------------------------------------


class AppleScriptRemindersAdapter(RemindersAdapter):
    """
    Real Apple Reminders adapter using JXA via osascript.

    Only works on macOS.  Reminder body (notes) field stores BrainDock metadata
    as key: value pairs so we can extract brain_id and note_path on read.
    """

    def list_reminders(
        self,
        list_names: Optional[List[str]] = None,
    ) -> List[ReminderSnapshot]:
        names = list(list_names or PROTECTED_LISTS)
        script = _LIST_SCRIPT.replace("{list_names_json}", json.dumps(names))
        raw = self._run(script)
        items: List[dict] = json.loads(raw)
        return [self._parse_reminder(item) for item in items]

    def create_reminder(
        self,
        list_name: str,
        title: str,
        notes: Optional[str] = None,
        due_at: Optional[str] = None,
        brain_id: Optional[str] = None,
    ) -> ReminderSnapshot:
        body = self._build_body(notes or "", brain_id=brain_id)
        script = (
            _CREATE_SCRIPT
            .replace("{list_name_json}", json.dumps(list_name))
            .replace("{title_json}", json.dumps(title))
            .replace("{notes_json}", json.dumps(body))
            .replace("{due_date_json}", json.dumps(due_at))
        )
        raw = self._run(script)
        result = json.loads(raw)
        if "error" in result:
            raise RuntimeError(f"AppleScript error: {result['error']}")
        return ReminderSnapshot(
            id=result["id"],
            list_name=list_name,
            title=title,
            notes=body,
            due_at=due_at,
            brain_id=brain_id,
        )

    def update_reminder(
        self,
        reminder_id: str,
        title: Optional[str] = None,
        notes: Optional[str] = None,
        due_at: Optional[str] = None,
    ) -> ReminderSnapshot:
        script = (
            _UPDATE_SCRIPT
            .replace("{reminder_id_json}", json.dumps(reminder_id))
            .replace("{title_json}", json.dumps(title))
            .replace("{notes_json}", json.dumps(notes))
            .replace("{due_date_json}", json.dumps(due_at))
            .replace("{list_names_json}", json.dumps(list(PROTECTED_LISTS)))
        )
        raw = self._run(script)
        result = json.loads(raw)
        if "error" in result:
            raise RuntimeError(f"AppleScript error: {result['error']}")
        return ReminderSnapshot(
            id=reminder_id,
            list_name="",   # caller knows the list
            title=title or "",
            notes=notes,
            due_at=due_at,
        )

    def complete_reminder(self, reminder_id: str) -> None:
        script = (
            _COMPLETE_SCRIPT
            .replace("{reminder_id_json}", json.dumps(reminder_id))
            .replace("{list_names_json}", json.dumps(list(PROTECTED_LISTS)))
        )
        raw = self._run(script)
        result = json.loads(raw)
        if "error" in result:
            raise RuntimeError(f"AppleScript error: {result['error']}")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _run(script: str) -> str:
        """Execute a JXA script via osascript and return stdout."""
        result = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e", script],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"osascript failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        return result.stdout.strip()

    @staticmethod
    def _parse_reminder(item: dict) -> ReminderSnapshot:
        """Convert a raw dict from JXA into a ReminderSnapshot."""
        notes_str: str = item.get("notes", "") or ""
        brain_id = _extract_meta(notes_str, "brain_id")
        note_path = _extract_meta(notes_str, "note_path")
        return ReminderSnapshot(
            id=item["id"],
            list_name=item["list_name"],
            title=item["title"],
            notes=notes_str,
            due_at=item.get("due_date"),
            brain_id=brain_id,
            note_path=note_path,
        )

    @staticmethod
    def _build_body(user_notes: str, brain_id: Optional[str]) -> str:
        """Append BrainDock metadata lines to the reminder body."""
        lines: List[str] = []
        if user_notes:
            lines.append(user_notes)
        if brain_id:
            lines.append(f"brain_id: {brain_id}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_meta(notes: str, key: str) -> Optional[str]:
    """Extract a 'key: value' pair from the reminder's notes/body field."""
    prefix = f"{key}: "
    for line in notes.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return None

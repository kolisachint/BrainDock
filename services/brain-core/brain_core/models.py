"""
Pydantic models for BrainDock canonical objects and API payloads.

These mirror the TypeScript interfaces in packages/shared-models/src/index.ts.
Keep both in sync when fields are added or removed.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ItemType(str, Enum):
    idea = "idea"
    research = "research"
    project = "project"
    task = "task"
    review = "review"
    dashboard = "dashboard"


class ItemStatus(str, Enum):
    pending = "pending"
    active = "active"
    done = "done"
    stale = "stale"


class ItemSource(str, Enum):
    reminders = "reminders"
    obsidian = "obsidian"
    ai_capture = "ai_capture"


class SyncState(str, Enum):
    unsynced = "unsynced"
    synced = "synced"
    conflict = "conflict"


# ---------------------------------------------------------------------------
# Core canonical object
# ---------------------------------------------------------------------------


class BrainItem(BaseModel):
    """Base model for every BrainDock canonical object."""

    brain_id: str
    type: ItemType
    title: str
    status: ItemStatus = ItemStatus.pending
    source: ItemSource = ItemSource.obsidian
    list_name: Optional[str] = None  # "Goals" | "Bucket List" | "Everyday"
    note_path: Optional[str] = None
    reminder_id: Optional[str] = None
    due_at: Optional[str] = None  # ISO datetime
    tags: List[str] = Field(default_factory=list)
    links: List[str] = Field(default_factory=list)
    last_touched: Optional[str] = None
    sync_state: SyncState = SyncState.unsynced


# ---------------------------------------------------------------------------
# Sync payloads
# ---------------------------------------------------------------------------


class ReminderSnapshot(BaseModel):
    """A point-in-time snapshot of a single Apple Reminder."""

    id: str
    list_name: str
    title: str
    notes: Optional[str] = None
    due_at: Optional[str] = None
    completed_at: Optional[str] = None
    brain_id: Optional[str] = None
    note_path: Optional[str] = None


class NoteSnapshot(BaseModel):
    """A point-in-time snapshot of a single Obsidian note."""

    brain_id: Optional[str] = None
    note_path: str
    frontmatter: dict = Field(default_factory=dict)
    content: str = ""
    links: List[str] = Field(default_factory=list)


class SyncDiff(BaseModel):
    """Changes to be applied across Reminders and Obsidian after a sync plan."""

    to_create_in_reminders: List[BrainItem] = Field(default_factory=list)
    to_update_in_reminders: List[BrainItem] = Field(default_factory=list)
    to_create_in_notes: List[BrainItem] = Field(default_factory=list)
    to_update_in_notes: List[BrainItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Review payloads
# ---------------------------------------------------------------------------


class ReviewSuggestion(BaseModel):
    """A single structured suggestion from the review engine."""

    suggestion_type: Literal["merge", "split", "rename", "move", "promote", "clarify", "create"]
    title: str
    rationale: str
    affected_paths: List[str] = Field(default_factory=list)


class ReviewNote(BaseModel):
    """Output of a review run."""

    title: str
    content: str  # Full markdown content of the review note
    suggestions: List[ReviewSuggestion] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Next-engine payloads
# ---------------------------------------------------------------------------


class NextLevel(int, Enum):
    capture = 1
    link = 2
    action = 3
    restructure = 4
    focus = 5


class NextSuggestion(BaseModel):
    """Output of a /v1/next/suggest call."""

    level: NextLevel
    primary: str
    explanation: str
    note_path: Optional[str] = None
    alternates: List[str] = Field(default_factory=list, max_length=2)


# ---------------------------------------------------------------------------
# API request / response wrappers
# ---------------------------------------------------------------------------


class SyncPlanRequest(BaseModel):
    reminders: List[ReminderSnapshot] = Field(default_factory=list)
    notes: List[NoteSnapshot] = Field(default_factory=list)


class ReviewRunRequest(BaseModel):
    reminders: List[ReminderSnapshot] = Field(default_factory=list)
    notes: List[NoteSnapshot] = Field(default_factory=list)


class NextSuggestRequest(BaseModel):
    reminders: List[ReminderSnapshot] = Field(default_factory=list)
    notes: List[NoteSnapshot] = Field(default_factory=list)
    active_note_path: Optional[str] = None

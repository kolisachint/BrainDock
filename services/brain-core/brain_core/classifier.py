"""
Deterministic note-type classifier.

Rules (checked in priority order):
  1. task      – input contains a time-cue word/phrase
  2. research  – input starts with a research-intent prefix
  3. project   – input starts with a project-intent prefix
  4. idea      – everything else

These rules are intentionally simple so they're easy to inspect, override, and test.
The same logic is mirrored in apps/obsidian-plugin/src/utils/classifier.ts.

TODO (Milestone 4): optionally run a semantic classifier on top for ambiguous inputs.
"""

from __future__ import annotations

import re

from .models import ItemType


# ---------------------------------------------------------------------------
# Rule sets
# ---------------------------------------------------------------------------

# Words/phrases that signal the item is a time-bound action (→ task).
_TIME_CUES: frozenset[str] = frozenset(
    [
        "tomorrow",
        "today",
        "tonight",
        "this morning",
        "this evening",
        "by eod",
        "by end of day",
        "by end of week",
        "next week",
        "this week",
        "asap",
        "deadline",
        "due",
        "schedule",
        "scheduled",
        "remind",
        "reminder",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]
)

# Prefixes that signal a research intent (→ research). Checked case-insensitively.
_RESEARCH_PREFIXES: tuple[str, ...] = (
    "research",
    "explore",
    "investigate",
    "look into",
    "study",
    "find out",
    "learn about",
    "learn how",
    "understand",
    "dig into",
    "read about",
    "review literature",
)

# Prefixes that signal a project/build intent (→ project). Checked case-insensitively.
_PROJECT_PREFIXES: tuple[str, ...] = (
    "build",
    "create",
    "refine",
    "ship",
    "launch",
    "design",
    "develop",
    "implement",
    "start",
    "make",
    "draft",
    "write",
    "prototype",
    "set up",
    "setup",
    "deploy",
    "publish",
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def classify(text: str) -> ItemType:
    """
    Classify free-text input into a BrainDock ItemType.

    Args:
        text: Raw user input, e.g. "Research Apple Reminders sync options".

    Returns:
        ItemType.task | .research | .project | .idea
    """
    lower = text.lower().strip()

    # Priority 1: task — any time cue present anywhere in the text
    if _has_time_cue(lower):
        return ItemType.task

    # Priority 2: research — text starts with a research prefix
    if _starts_with_any(lower, _RESEARCH_PREFIXES):
        return ItemType.research

    # Priority 3: project — text starts with a project/build prefix
    if _starts_with_any(lower, _PROJECT_PREFIXES):
        return ItemType.project

    # Default: idea
    return ItemType.idea


def classify_str(text: str) -> str:
    """Same as classify() but returns a plain string (for JSON serialisation)."""
    return classify(text).value


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _has_time_cue(lower: str) -> bool:
    """Return True if *lower* contains any time-cue word or phrase."""
    for cue in _TIME_CUES:
        # Use word-boundary matching for single-word cues to avoid false positives
        # (e.g. "study" inside "studies" should not match "study" cue).
        if " " in cue:
            if cue in lower:
                return True
        else:
            if re.search(rf"\b{re.escape(cue)}\b", lower):
                return True
    return False


def _starts_with_any(lower: str, prefixes: tuple[str, ...]) -> bool:
    """Return True if *lower* starts with any of *prefixes* (word-boundary aware)."""
    for prefix in prefixes:
        if lower.startswith(prefix):
            # Ensure the prefix is a full word, not a partial match
            rest = lower[len(prefix):]
            if not rest or not rest[0].isalpha():
                return True
    return False

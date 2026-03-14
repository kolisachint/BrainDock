"""Tests for brain_core.classifier."""

import pytest

from brain_core.classifier import classify
from brain_core.models import ItemType


@pytest.mark.parametrize("text,expected", [
    # ---------- project ----------
    ("Build AI research workflow for Obsidian",    ItemType.project),
    ("Create a new dashboard for BrainDock",        ItemType.project),
    ("Refine BrainDock PRD",                        ItemType.project),
    ("Ship BrainDock v1",                           ItemType.project),
    ("Launch the plugin to the community",          ItemType.project),
    ("Design the sync architecture",                ItemType.project),
    ("Develop the review engine",                   ItemType.project),
    ("Write the onboarding guide",                  ItemType.project),
    ("Prototype a quick capture flow",              ItemType.project),

    # ---------- research ----------
    ("Research Apple Reminders two-way sync",       ItemType.research),
    ("Explore vector databases for BrainDock",      ItemType.research),
    ("Investigate ChromaDB vs sqlite-vec",          ItemType.research),
    ("Look into Obsidian MetadataCache API",        ItemType.research),
    ("Study second-brain methodologies",            ItemType.research),
    ("Find out how apple-reminders-mcp works",      ItemType.research),
    ("Understand the Obsidian plugin lifecycle",    ItemType.research),
    ("Dig into Pydantic v2 migration guide",        ItemType.research),

    # ---------- task (time cue present) ----------
    ("Refine BrainDock PRD tomorrow",               ItemType.task),
    ("Review the code today",                       ItemType.task),
    ("Fix login bug by eod",                        ItemType.task),
    ("Schedule the demo for Friday",                ItemType.task),
    ("Due: submit the PR",                          ItemType.task),
    ("Remind me to check logs",                     ItemType.task),
    ("Build the dashboard by end of week",          ItemType.task),
    ("Research options asap",                       ItemType.task),
    ("Deploy to staging next week",                 ItemType.task),

    # ---------- idea (default) ----------
    ("An interesting thought about knowledge graphs", ItemType.idea),
    ("What if we used local LLMs for enrichment?",   ItemType.idea),
    ("Maybe add a mobile shortcut someday",           ItemType.idea),
    ("Second brain philosophy",                       ItemType.idea),
    ("BrainDock could support markdown exports",      ItemType.idea),
])
def test_classify(text: str, expected: ItemType):
    result = classify(text)
    assert result == expected, (
        f"classify({text!r}) → {result!r}, expected {expected!r}"
    )


def test_classify_is_case_insensitive():
    assert classify("RESEARCH vector search") == ItemType.research
    assert classify("BUILD a prototype") == ItemType.project
    assert classify("Call tomorrow") == ItemType.task


def test_classify_returns_idea_for_empty_ish_input():
    # Edge: very short or ambiguous text defaults to idea
    assert classify("x") == ItemType.idea
    assert classify("note") == ItemType.idea

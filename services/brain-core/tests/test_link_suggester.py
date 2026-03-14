"""Tests for the heuristic link suggester."""

import pytest

from brain_core.link_suggester import LinkSuggestion, _parse_tags, suggest_links
from brain_core.models import NoteSnapshot


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _note(
    path: str,
    title: str = "",
    tags=None,
    content: str = "",
    links=None,
) -> NoteSnapshot:
    fm: dict = {}
    if title:
        fm["title"] = title
    if tags is not None:
        fm["tags"] = tags
    return NoteSnapshot(
        note_path=path,
        frontmatter=fm,
        content=content,
        links=links or [],
    )


# ---------------------------------------------------------------------------
# _parse_tags helper
# ---------------------------------------------------------------------------


def test_parse_tags_list():
    assert _parse_tags(["Python", "AI"]) == {"python", "ai"}


def test_parse_tags_comma_string():
    assert _parse_tags("python, ai, ml") == {"python", "ai", "ml"}


def test_parse_tags_empty_string():
    assert _parse_tags("") == set()


def test_parse_tags_none():
    assert _parse_tags(None) == set()


# ---------------------------------------------------------------------------
# suggest_links — tag overlap signal
# ---------------------------------------------------------------------------


def test_tag_overlap_suggests_link():
    a = _note("Brain/Ideas/A.md", title="Note A", tags=["python", "ml"])
    b = _note("Brain/Research/B.md", title="Note B", tags=["python", "ai"])
    suggestions = suggest_links([a, b])
    paths = [(s.from_path, s.to_path) for s in suggestions]
    assert ("Brain/Ideas/A.md", "Brain/Research/B.md") in paths


def test_tag_overlap_confidence_capped_at_one():
    a = _note("Brain/Ideas/A.md", title="A", tags=["x", "y", "z"])
    b = _note("Brain/Ideas/B.md", title="B", tags=["x", "y", "z"])
    suggestions = suggest_links([a, b])
    for s in suggestions:
        assert s.confidence <= 1.0


def test_no_shared_tags_no_suggestion():
    a = _note("Brain/Ideas/A.md", title="A", tags=["python"])
    b = _note("Brain/Ideas/B.md", title="B", tags=["cooking"])
    suggestions = suggest_links([a, b])
    # No overlap AND no body mention → no suggestions
    assert all(
        not (s.from_path == "Brain/Ideas/A.md" and s.to_path == "Brain/Ideas/B.md")
        for s in suggestions
    )


# ---------------------------------------------------------------------------
# suggest_links — title mention signal
# ---------------------------------------------------------------------------


def test_title_mention_suggests_link():
    a = _note(
        "Brain/Ideas/A.md",
        title="Note A",
        content="---\ntitle: Note A\n---\nI was thinking about Note B and how it relates.",
    )
    b = _note("Brain/Research/B.md", title="Note B")
    suggestions = suggest_links([a, b])
    paths = [(s.from_path, s.to_path) for s in suggestions]
    assert ("Brain/Ideas/A.md", "Brain/Research/B.md") in paths


def test_title_mention_is_case_insensitive():
    a = _note(
        "Brain/Ideas/A.md",
        title="A",
        content="---\ntitle: A\n---\nrelated to note b in the corpus.",
    )
    b = _note("Brain/Research/B.md", title="Note B")
    suggestions = suggest_links([a, b])
    # "note b" in body, "Note B" is the title — should match
    assert any(s.from_path == "Brain/Ideas/A.md" for s in suggestions)


# ---------------------------------------------------------------------------
# suggest_links — existing links excluded
# ---------------------------------------------------------------------------


def test_existing_link_not_re_suggested():
    a = _note(
        "Brain/Ideas/A.md",
        title="A",
        tags=["python"],
        links=["Note B"],  # already linked
    )
    b = _note("Brain/Research/B.md", title="Note B", tags=["python"])
    suggestions = suggest_links([a, b])
    assert not any(
        s.from_path == "Brain/Ideas/A.md" and s.to_path == "Brain/Research/B.md"
        for s in suggestions
    )


# ---------------------------------------------------------------------------
# suggest_links — self not suggested
# ---------------------------------------------------------------------------


def test_note_not_linked_to_itself():
    a = _note("Brain/Ideas/A.md", title="A", tags=["python"])
    suggestions = suggest_links([a])
    assert all(s.from_path != s.to_path for s in suggestions)


# ---------------------------------------------------------------------------
# suggest_links — min_confidence filter
# ---------------------------------------------------------------------------


def test_min_confidence_filters_low_scores():
    a = _note("Brain/Ideas/A.md", title="A", tags=["python"])
    b = _note("Brain/Ideas/B.md", title="B", tags=["python"])
    high = suggest_links([a, b], min_confidence=0.9)
    low = suggest_links([a, b], min_confidence=0.0)
    # Lowering threshold should return at least as many suggestions
    assert len(low) >= len(high)


# ---------------------------------------------------------------------------
# suggest_links — sorted by confidence
# ---------------------------------------------------------------------------


def test_suggestions_sorted_by_confidence_descending():
    suggestions = suggest_links([
        _note("Brain/Ideas/A.md", title="A", tags=["python", "ml"],
              content="---\n---\nNote B is relevant."),
        _note("Brain/Ideas/B.md", title="Note B", tags=["python"]),
        _note("Brain/Ideas/C.md", title="C", tags=["cooking"]),
    ])
    scores = [s.confidence for s in suggestions]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------------
# suggest_links — combined signals
# ---------------------------------------------------------------------------


def test_combined_tag_and_mention_boosts_confidence():
    a = _note(
        "Brain/Ideas/A.md",
        title="A",
        tags=["ai"],
        content="---\n---\nNote B is very important.",
    )
    b = _note("Brain/Ideas/B.md", title="Note B", tags=["ai"])
    suggestions = suggest_links([a, b])
    ab = next(
        (s for s in suggestions
         if s.from_path == "Brain/Ideas/A.md" and s.to_path == "Brain/Ideas/B.md"),
        None,
    )
    assert ab is not None
    # Both signals fired → higher confidence than tag-only (0.6 max) + mention (0.5)
    assert ab.confidence > 0.6


# ---------------------------------------------------------------------------
# suggest_links — empty vault
# ---------------------------------------------------------------------------


def test_empty_vault_returns_no_suggestions():
    assert suggest_links([]) == []


def test_single_note_returns_no_suggestions():
    assert suggest_links([_note("Brain/Ideas/A.md", title="A")]) == []

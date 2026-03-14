"""
BrainDock link suggester.

Suggests wikilinks between notes based on two heuristic signals:

  1. Tag overlap   — notes sharing tags are likely related
                     confidence contribution: up to 0.6 (proportional to overlap ratio)
  2. Title mention — note A's body contains note B's title (case-insensitive)
                     confidence contribution: 0.5

Results are deduplicated, capped at 1.0, and sorted by confidence descending.
A note is never suggested as a link target for itself, and existing links are
excluded from suggestions.
"""

from __future__ import annotations

from typing import List

from pydantic import BaseModel

from .models import NoteSnapshot


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class LinkSuggestion(BaseModel):
    """A single link suggestion from the heuristic engine."""

    from_path: str      # note that should add the link
    to_path: str        # note that should be the link target
    to_title: str       # display title of the target note
    reason: str         # human-readable explanation of why this link was suggested
    confidence: float   # [0.0, 1.0]; higher = more confident


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def suggest_links(
    notes: List[NoteSnapshot],
    min_confidence: float = 0.2,
) -> List[LinkSuggestion]:
    """
    Return cross-note link suggestions sorted by confidence descending.

    Args:
        notes:          All NoteSnapshot objects from the vault.
        min_confidence: Minimum confidence threshold (default 0.2).

    Returns:
        List of LinkSuggestion sorted by confidence descending.
    """
    # Pre-compute per-note tag sets (avoid recomputing in inner loop)
    tag_map: dict[str, set[str]] = {
        note.note_path: _parse_tags(note.frontmatter.get("tags", ""))
        for note in notes
    }

    suggestions: List[LinkSuggestion] = []

    for note in notes:
        note_tags = tag_map[note.note_path]
        note_body_lower = note.content.lower()
        # Existing links (lowercase, strip .md) to avoid duplicate suggestions
        existing_links = {_normalise_link(lnk) for lnk in note.links}

        for candidate in notes:
            if candidate.note_path == note.note_path:
                continue

            cand_title = candidate.frontmatter.get("title", "").strip()

            # Skip if this link already exists
            if _normalise_link(cand_title) in existing_links:
                continue

            reasons: List[str] = []
            confidence = 0.0

            # Signal 1: tag overlap
            cand_tags = tag_map[candidate.note_path]
            if note_tags and cand_tags:
                shared = note_tags & cand_tags
                if shared:
                    overlap_ratio = len(shared) / len(note_tags)
                    tag_confidence = min(0.6, overlap_ratio * 0.6)
                    confidence += tag_confidence
                    reasons.append(f"shared tags: {', '.join(sorted(shared))}")

            # Signal 2: title mention in body
            if cand_title and cand_title.lower() in note_body_lower:
                confidence += 0.5
                reasons.append(f"body mentions '{cand_title}'")

            if confidence >= min_confidence:
                suggestions.append(
                    LinkSuggestion(
                        from_path=note.note_path,
                        to_path=candidate.note_path,
                        to_title=cand_title or candidate.note_path.split("/")[-1].replace(".md", ""),
                        reason=" + ".join(reasons),
                        confidence=round(min(confidence, 1.0), 3),
                    )
                )

    suggestions.sort(key=lambda s: s.confidence, reverse=True)
    return suggestions


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_tags(tags_field) -> set[str]:
    """Normalise tags whether stored as a list, comma-string, or empty."""
    if isinstance(tags_field, list):
        return {t.strip().lower() for t in tags_field if t.strip()}
    if isinstance(tags_field, str):
        return {t.strip().lower() for t in tags_field.split(",") if t.strip()}
    return set()


def _normalise_link(text: str) -> str:
    """Lower-case and strip .md extension for link deduplication."""
    return text.lower().replace(".md", "").strip()

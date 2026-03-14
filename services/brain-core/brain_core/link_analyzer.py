"""
BrainDock unresolved-link analyzer.

Scans all NoteSnapshot objects for wikilinks that don't resolve to an
existing note and identifies structural issues:

  missing_notes    — wikilinks that appear but have no corresponding note
  hub_candidates   — titles referenced by HUB_THRESHOLD or more notes
  merge_candidates — pairs of existing notes with very similar titles
  repeated_concepts — missing-note candidates that recur across the vault

Usage:
    from brain_core.link_analyzer import analyze_missing_links
    result = analyze_missing_links(notes)
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import List

from pydantic import BaseModel

from .models import NoteSnapshot

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)")

HUB_THRESHOLD    = 3     # referenced by this many notes → hub candidate
MERGE_SIMILARITY = 0.60  # Jaccard token overlap → merge candidate


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class MissingNoteCandidate(BaseModel):
    """A wikilink target that has no corresponding note in the vault."""
    title: str
    reference_count: int
    referenced_by: List[str]   # note_paths that contain the link


class HubCandidate(BaseModel):
    """A note title (existing or missing) linked from many notes."""
    title: str
    reference_count: int
    exists: bool  # True if a note with this title exists


class MergeCandidate(BaseModel):
    """A pair of notes whose titles are very similar (possible merge)."""
    path_a: str
    title_a: str
    path_b: str
    title_b: str
    similarity: float  # Jaccard similarity [0, 1]


class MissingLinksAnalysis(BaseModel):
    missing_notes: List[MissingNoteCandidate] = []
    repeated_concepts: List[MissingNoteCandidate] = []
    hub_candidates: List[HubCandidate] = []
    merge_candidates: List[MergeCandidate] = []
    total_links_scanned: int = 0
    unresolved_count: int = 0
    restructure_suggestions: List[str] = []


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def analyze_missing_links(notes: List[NoteSnapshot]) -> MissingLinksAnalysis:
    """
    Analyse wikilinks across all notes and identify structural issues.

    Args:
        notes: All NoteSnapshot objects from the vault.

    Returns:
        MissingLinksAnalysis with missing, hub, and merge candidates.
    """
    title_to_path = _build_title_map(notes)

    # Count link references: normalized link text → list of referring note_paths
    link_refs: dict[str, list[str]] = defaultdict(list)
    total_links = 0

    for note in notes:
        seen_in_note: set[str] = set()
        for link in _iter_links(note):
            norm = link.strip().lower()
            if norm and norm not in seen_in_note:
                link_refs[norm].append(note.note_path)
                seen_in_note.add(norm)
                total_links += 1

    # Missing notes: links with no matching note
    missing: list[MissingNoteCandidate] = []
    unresolved_count = 0
    for link_norm, referrers in link_refs.items():
        if link_norm not in title_to_path:
            missing.append(
                MissingNoteCandidate(
                    title=link_norm,
                    reference_count=len(referrers),
                    referenced_by=referrers,
                )
            )
            unresolved_count += len(referrers)
    missing.sort(key=lambda m: m.reference_count, reverse=True)
    repeated_concepts = [m for m in missing if m.reference_count >= 2]

    # Hub candidates: any title referenced by HUB_THRESHOLD+ distinct notes
    hub_candidates: list[HubCandidate] = []
    for link_norm, referrers in link_refs.items():
        if len(referrers) >= HUB_THRESHOLD:
            hub_candidates.append(
                HubCandidate(
                    title=link_norm,
                    reference_count=len(referrers),
                    exists=link_norm in title_to_path,
                )
            )
    hub_candidates.sort(key=lambda h: h.reference_count, reverse=True)

    merge_candidates = _find_merge_candidates(notes)
    restructure_suggestions = _build_restructure_suggestions(
        repeated_concepts,
        hub_candidates,
        merge_candidates,
    )

    return MissingLinksAnalysis(
        missing_notes=missing,
        repeated_concepts=repeated_concepts,
        hub_candidates=hub_candidates,
        merge_candidates=merge_candidates,
        total_links_scanned=total_links,
        unresolved_count=unresolved_count,
        restructure_suggestions=restructure_suggestions,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_links(content: str) -> List[str]:
    """Extract all [[wikilink]] targets from raw note content."""
    return _WIKILINK_RE.findall(content)


def _iter_links(note: NoteSnapshot) -> List[str]:
    """
    Return link targets from raw content when available, otherwise fall back to
    the snapshot's parsed links from Obsidian metadata.
    """
    if note.content.strip():
        extracted = _extract_links(note.content)
        if extracted:
            return extracted
    return list(note.links)


def _build_title_map(notes: List[NoteSnapshot]) -> dict[str, str]:
    """Map normalised title and filename → note_path for link resolution."""
    result: dict[str, str] = {}
    for note in notes:
        title = note.frontmatter.get("title", "").strip().lower()
        if title:
            result[title] = note.note_path
        filename = note.note_path.split("/")[-1].replace(".md", "").lower()
        if filename:
            result[filename] = note.note_path
    return result


def _find_merge_candidates(notes: List[NoteSnapshot]) -> List[MergeCandidate]:
    """Return pairs of existing notes with very similar titles."""
    candidates: List[MergeCandidate] = []
    tokenised = [
        (
            note,
            _title_tokens(
                note.frontmatter.get("title", "") or note.note_path.split("/")[-1]
            ),
        )
        for note in notes
    ]
    for i, (note_a, a_tokens) in enumerate(tokenised):
        if not a_tokens:
            continue
        for note_b, b_tokens in tokenised[i + 1 :]:
            if not b_tokens:
                continue
            sim = _jaccard(a_tokens, b_tokens)
            if sim >= MERGE_SIMILARITY:
                candidates.append(
                    MergeCandidate(
                        path_a=note_a.note_path,
                        title_a=note_a.frontmatter.get("title", ""),
                        path_b=note_b.note_path,
                        title_b=note_b.frontmatter.get("title", ""),
                        similarity=round(sim, 3),
                    )
                )
    candidates.sort(key=lambda c: c.similarity, reverse=True)
    return candidates


def _build_restructure_suggestions(
    repeated_concepts: List[MissingNoteCandidate],
    hub_candidates: List[HubCandidate],
    merge_candidates: List[MergeCandidate],
) -> List[str]:
    suggestions: List[str] = []

    if repeated_concepts:
        top = repeated_concepts[0]
        suggestions.append(
            f"Create a note or hub for [[{top.title}]]; it is referenced by "
            f"{top.reference_count} notes."
        )

    missing_hubs = [hub for hub in hub_candidates if not hub.exists]
    if missing_hubs:
        top = missing_hubs[0]
        suggestions.append(
            f"Treat [[{top.title}]] as a topic hub candidate; it is referenced "
            f"from {top.reference_count} notes."
        )

    if merge_candidates:
        top = merge_candidates[0]
        suggestions.append(
            f"Review '{top.title_a}' and '{top.title_b}' for a possible merge "
            f"(similarity {top.similarity:.2f})."
        )

    return suggestions[:3]


def _title_tokens(title: str) -> set[str]:
    """Lowercase alphanumeric words of 3+ chars from a title."""
    words = re.sub(r"[^a-z0-9 ]", "", title.lower()).split()
    return {w for w in words if len(w) >= 3}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0

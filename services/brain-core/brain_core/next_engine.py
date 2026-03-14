"""
BrainDock 5-level next engine — heuristic scoring implementation.

Scoring model (from PRD):
    score = 0.22I + 0.18U + 0.14R + 0.14F + 0.12D + 0.10M + 0.10S

Dimensions:
    I  Importance          — list membership (Goals > Bucket List > Everyday > other)
                             + goal-neglect boost (+0.2) for Goals notes stale 30+ days
    U  Urgency             — proximity to due_at
    R  Recency             — how recently the note was created (newer = more relevant)
    F  Fragmentation       — how many required frontmatter fields are missing
    D  Decay               — staleness (days since updated_at)
    M  Momentum            — current status (active > pending > stale)
    S  Structural_weakness — missing links, missing summary, no reminder
                             + unresolved wikilinks fraction (Milestone 5)

The engine picks the top candidate for each of the five levels and returns
the highest-scoring Focus (L5) suggestion with L3/L4 candidates as alternates.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, NamedTuple, Optional, Tuple

from .link_analyzer import analyze_missing_links
from .models import NextLevel, NextSuggestion, NoteSnapshot, ReminderSnapshot
from .reminders.adapter import PROTECTED_LISTS

# ---------------------------------------------------------------------------
# Scoring weights (PRD)
# ---------------------------------------------------------------------------

WEIGHTS = dict(
    importance=0.22,
    urgency=0.18,
    recency=0.14,
    fragmentation=0.14,
    decay=0.12,
    momentum=0.10,
    structural_weakness=0.10,
)

_REQUIRED_FM = {"brain_id", "type", "title", "status", "source", "sync_state"}
_LIST_IMPORTANCE = {"Goals": 1.0, "Bucket List": 0.7, "Everyday": 0.5}
_STATUS_MOMENTUM = {"active": 1.0, "pending": 0.6, "stale": 0.1, "done": 0.0}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class ScoredNote(NamedTuple):
    score: float
    note: NoteSnapshot
    signals: dict
    drivers: List[str]


def compute_score(
    importance: float = 0.0,
    urgency: float = 0.0,
    recency: float = 0.0,
    fragmentation: float = 0.0,
    decay: float = 0.0,
    momentum: float = 0.0,
    structural_weakness: float = 0.0,
) -> float:
    """Return a [0, 1] weighted score. All inputs should be in [0, 1]."""
    return (
        WEIGHTS["importance"]         * importance
        + WEIGHTS["urgency"]          * urgency
        + WEIGHTS["recency"]          * recency
        + WEIGHTS["fragmentation"]    * fragmentation
        + WEIGHTS["decay"]            * decay
        + WEIGHTS["momentum"]         * momentum
        + WEIGHTS["structural_weakness"] * structural_weakness
    )


def suggest_next(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
    active_note_path: Optional[str] = None,
) -> NextSuggestion:
    """
    Return the highest-leverage next suggestion given current vault state.

    Computes per-note scores, resolves one candidate per level, and returns
    the Focus (L5) suggestion. Up to two lower-level candidates become alternates.

    Args:
        notes:            Vault NoteSnapshot list.
        reminders:        Reminders snapshot list (may be empty).
        active_note_path: Currently open note path (optional context).
    """
    if not notes and not reminders:
        return _fallback_suggestion()

    link_analysis = analyze_missing_links(notes)
    scored = _score_all(notes, reminders)

    l1 = _capture_next(notes)
    l2 = _link_next(scored)
    l3 = _action_next(notes, reminders)
    l4 = _restructure_next(notes, link_analysis)
    l5 = _focus_next(scored, active_note_path)

    # L1 (Capture/Inbox) always takes priority — an unprocessed inbox blocks everything.
    if l1 is not None and _has_inbox_items(notes):
        alternates = [s.primary for s in [l3, l4] if s is not None][:2]
        return l1.model_copy(update={"alternates": alternates})

    # Otherwise prefer the highest-level suggestion available.
    primary = l5 or l4 or l3 or l2 or l1
    if primary is None:
        return _fallback_suggestion()

    # Build alternates from levels below primary (skip None, take up to 2)
    lower_candidates = [s for s in [l3, l4, l2, l1] if s is not None and s is not primary]
    alternates = [s.primary for s in lower_candidates[:2]]
    return primary.model_copy(update={"alternates": alternates})


# ---------------------------------------------------------------------------
# Level implementations
# ---------------------------------------------------------------------------


def _capture_next(notes: List[NoteSnapshot]) -> Optional[NextSuggestion]:
    """L1: What should be captured or fleshed out?"""
    inbox = [n for n in notes if "/Inbox/" in n.note_path]
    if inbox:
        return NextSuggestion(
            level=NextLevel.capture,
            primary=f"Process '{_title(inbox[0])}' from your Inbox",
            explanation=(
                f"You have {len(inbox)} item(s) in Brain/Inbox waiting to be "
                "classified and moved to the right folder."
            ),
        )
    # Find notes with missing brain_id (captured without plugin)
    missing_id = [n for n in notes if not n.frontmatter.get("brain_id")]
    if missing_id:
        return NextSuggestion(
            level=NextLevel.capture,
            primary=f"Add brain_id to '{_title(missing_id[0])}'",
            explanation="This note has no brain_id. Add frontmatter so BrainDock can track it.",
        )
    return None


def _link_next(scored: List[ScoredNote]) -> Optional[NextSuggestion]:
    """L2: What notes need links added?"""
    no_links = [s for s in scored if not s.note.links and s.note.frontmatter.get("type") != "task"]
    if no_links:
        best = max(no_links, key=lambda s: s.score)
        return NextSuggestion(
            level=NextLevel.link,
            primary=f"Add links to '{_title(best.note)}'",
            explanation=(
                "This note has no outbound links. Connect it to a related project, "
                "idea, or research note to improve discoverability."
            ),
            note_path=best.note.note_path,
        )
    return None


def _action_next(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
) -> Optional[NextSuggestion]:
    """L3: What action (reminder) should be created or clarified?"""
    # Tasks with list_name but no reminder_id
    unsynced_tasks = [
        n for n in notes
        if n.frontmatter.get("type") == "task"
        and n.frontmatter.get("list_name") in PROTECTED_LISTS
        and not n.frontmatter.get("reminder_id")
    ]
    if unsynced_tasks:
        best = unsynced_tasks[0]
        return NextSuggestion(
            level=NextLevel.action,
            primary=f"Create a reminder for '{_title(best)}'",
            explanation=(
                f"'{_title(best)}' is a task in {best.frontmatter.get('list_name')} "
                "with no linked reminder. Run Sync Reminders to create one."
            ),
            note_path=best.note_path,
        )
    # Tasks with no due date
    tasks_no_due = [
        n for n in notes
        if n.frontmatter.get("type") == "task" and not n.frontmatter.get("due_at")
    ]
    if tasks_no_due:
        best = tasks_no_due[0]
        return NextSuggestion(
            level=NextLevel.action,
            primary=f"Set a due date for '{_title(best)}'",
            explanation="Tasks without due dates tend to be forgotten. Schedule this one.",
            note_path=best.note_path,
        )
    return None


def _restructure_next(notes: List[NoteSnapshot], link_analysis=None) -> Optional[NextSuggestion]:
    """L4: What should be merged, promoted, or cleaned up?"""
    # Ideas with multiple links → promote candidates
    promotion_candidates = [
        n for n in notes
        if n.frontmatter.get("type") == "idea"
        and n.frontmatter.get("status") in ("active", "pending")
        and len(n.links) >= 2
    ]
    if promotion_candidates:
        best = promotion_candidates[0]
        return NextSuggestion(
            level=NextLevel.restructure,
            primary=f"Promote '{_title(best)}' from Idea to Project",
            explanation=(
                f"This idea has {len(best.links)} links and looks ready to become a project. "
                "Use 'Promote Idea to Project' (coming in Milestone 4)."
            ),
            note_path=best.note_path,
        )
    # Research without summary
    research_no_summary = [
        n for n in notes
        if n.frontmatter.get("type") == "research"
        and not _has_real_summary(n)
    ]
    if research_no_summary:
        best = research_no_summary[0]
        return NextSuggestion(
            level=NextLevel.restructure,
            primary=f"Write a summary for '{_title(best)}'",
            explanation=(
                "Research notes without summaries are hard to discover. "
                "Add a one-paragraph synthesis to the summary field."
            ),
            note_path=best.note_path,
        )
    if link_analysis and link_analysis.restructure_suggestions:
        return NextSuggestion(
            level=NextLevel.restructure,
            primary=link_analysis.restructure_suggestions[0],
            explanation=(
                "Repeated unresolved links and similar note titles suggest the "
                "vault would benefit from a cleanup pass."
            ),
        )
    return None


def _focus_next(
    scored: List[ScoredNote],
    active_note_path: Optional[str],
) -> Optional[NextSuggestion]:
    """L5: Highest-leverage next move across the whole system."""
    if not scored:
        return None

    # If there's an active note, boost it slightly (context affinity)
    if active_note_path:
        for idx, s in enumerate(scored):
            if s.note.note_path == active_note_path:
                boosted = ScoredNote(s.score + 0.05, s.note, s.signals, s.drivers)
                scored = [boosted] + [x for x in scored if x.note.note_path != active_note_path]
                break

    best = max(scored, key=lambda s: s.score)
    n = best.note
    driver_text = ", ".join(best.drivers[:3]) if best.drivers else "importance and momentum"
    return NextSuggestion(
        level=NextLevel.focus,
        primary=f"Focus on: {_title(n)}",
        explanation=(
            f"Scored {best.score:.2f}; strongest drivers: {driver_text}. "
            f"Type: {n.frontmatter.get('type', '?')}, "
            f"Status: {n.frontmatter.get('status', '?')}, "
            f"List: {n.frontmatter.get('list_name') or 'none'}."
        ),
        note_path=n.note_path,
    )


# ---------------------------------------------------------------------------
# Scorer
# ---------------------------------------------------------------------------


def _score_all(
    notes: List[NoteSnapshot],
    reminders: List[ReminderSnapshot],
) -> List[ScoredNote]:
    """Score every non-review, non-dashboard note and return sorted list."""
    now = datetime.now(tz=timezone.utc)

    # Pre-compute all known titles + filenames for unresolved-link detection
    known_titles: set[str] = set()
    for n in notes:
        title = n.frontmatter.get("title", "").strip().lower()
        if title:
            known_titles.add(title)
        filename = n.note_path.split("/")[-1].replace(".md", "").lower()
        if filename:
            known_titles.add(filename)

    results: List[ScoredNote] = []
    for note in notes:
        fm = note.frontmatter
        if fm.get("type") in ("review", "dashboard"):
            continue

        signals, drivers = _compute_signal_bundle(note, reminders, now, known_titles)
        score = compute_score(**signals)
        results.append(ScoredNote(score=score, note=note, signals=signals, drivers=drivers))

    results.sort(key=lambda s: s.score, reverse=True)
    return results


def _compute_signals(
    note: NoteSnapshot,
    reminders: List[ReminderSnapshot],
    now: datetime,
    known_titles: Optional[set] = None,
) -> dict:
    signals, _ = _compute_signal_bundle(note, reminders, now, known_titles)
    return signals


def _compute_signal_bundle(
    note: NoteSnapshot,
    reminders: List[ReminderSnapshot],
    now: datetime,
    known_titles: Optional[set] = None,
) -> Tuple[dict, List[str]]:
    fm = note.frontmatter

    # Importance — list membership
    list_name  = fm.get("list_name", "")
    importance = _LIST_IMPORTANCE.get(list_name, 0.4)

    # Urgency — due date proximity
    due_raw = fm.get("due_at", "")
    urgency = _urgency_from_due(due_raw, now)

    # Recency — days since created_at (newer = higher recency)
    created_raw = fm.get("created_at", "")
    recency = _recency_from_created(created_raw, now)

    # Fragmentation — missing required fields
    missing = len(_REQUIRED_FM - set(fm.keys()))
    fragmentation = min(missing / len(_REQUIRED_FM), 1.0)

    # Decay — staleness
    updated_raw = fm.get("updated_at") or fm.get("last_touched", "")
    decay = _decay_from_updated(updated_raw, now)

    # Goal-neglect boost: Goals notes not updated in 30+ days deserve attention
    drivers: List[str] = []

    if list_name == "Goals" and updated_raw:
        updated = _parse_iso(updated_raw)
        if updated and (now - updated).days >= 30:
            importance = min(importance + 0.2, 1.0)
            drivers.append("neglected goal")

    if list_name == "Bucket List" and _bucket_list_ready(note, now):
        importance = min(importance + 0.15, 1.0)
        drivers.append("bucket-list item ready for activation")

    # Momentum — status
    status   = fm.get("status", "pending")
    momentum = _STATUS_MOMENTUM.get(status, 0.3)
    weekly_momentum = _weekly_momentum(note, now)
    momentum = min((momentum + weekly_momentum) / 2, 1.0)
    if weekly_momentum >= 0.8:
        drivers.append("weekly momentum")

    # Structural weakness — no links, no summary, no reminder, unresolved links
    structural_weakness = 0.0
    if not note.links:
        structural_weakness += 0.4
        drivers.append("isolated note")
    if fm.get("type") == "research" and not _has_real_summary(note):
        structural_weakness += 0.4
        drivers.append("research needs synthesis")
    if fm.get("type") == "task" and not fm.get("reminder_id"):
        structural_weakness += 0.2
        drivers.append("task missing reminder link")
    if fm.get("type") == "task" and fm.get("list_name") == "Everyday" and not note.links:
        structural_weakness += 0.15
        drivers.append("everyday task lacks context note")
    # Unresolved wikilinks penalty (Milestone 5): only when known_titles provided
    if known_titles and note.links:
        unresolved = sum(
            1 for lnk in note.links if lnk.strip().lower() not in known_titles
        )
        structural_weakness += 0.2 * (unresolved / len(note.links))
        if unresolved:
            drivers.append("unresolved-link pressure")
    fragmentation_pressure = _fragmentation_pressure(note, known_titles or set())
    structural_weakness += fragmentation_pressure
    if fragmentation_pressure >= 0.15:
        drivers.append("cross-note fragmentation")

    completion_pressure = _completion_pressure(note, reminders, now)
    urgency = min(1.0, urgency + completion_pressure)
    if completion_pressure >= 0.15:
        drivers.append("completion trend slipping")
    structural_weakness = min(structural_weakness, 1.0)

    if urgency >= 0.9:
        drivers.append("overdue or due now")

    return dict(
        importance=importance,
        urgency=urgency,
        recency=recency,
        fragmentation=fragmentation,
        decay=decay,
        momentum=momentum,
        structural_weakness=structural_weakness,
    ), drivers


# ---------------------------------------------------------------------------
# Signal helpers
# ---------------------------------------------------------------------------


def _urgency_from_due(due_raw: str, now: datetime) -> float:
    if not due_raw:
        return 0.0
    due = _parse_iso(due_raw)
    if due is None:
        return 0.0
    delta_days = (due - now).days
    if delta_days < 0:
        return 1.0   # overdue
    if delta_days == 0:
        return 0.9   # due today
    if delta_days <= 1:
        return 0.75
    if delta_days <= 3:
        return 0.5
    if delta_days <= 7:
        return 0.25
    return 0.1


def _recency_from_created(created_raw: str, now: datetime) -> float:
    if not created_raw:
        return 0.5  # unknown → neutral
    created = _parse_iso(created_raw)
    if created is None:
        return 0.5
    age_days = (now - created).days
    return max(0.0, 1.0 - age_days / 60.0)


def _decay_from_updated(updated_raw: str, now: datetime) -> float:
    if not updated_raw:
        return 0.5  # unknown → neutral
    updated = _parse_iso(updated_raw)
    if updated is None:
        return 0.5
    age_days = (now - updated).days
    return min(age_days / 30.0, 1.0)


def _weekly_momentum(note: NoteSnapshot, now: datetime) -> float:
    updated = _parse_iso(str(note.frontmatter.get("updated_at") or note.frontmatter.get("created_at", "")))
    if updated is None:
        return 0.4
    age_days = max((now - updated).days, 0)
    if age_days <= 2:
        return 1.0
    if age_days <= 7:
        return 0.8
    if age_days <= 14:
        return 0.5
    return 0.2


def _bucket_list_ready(note: NoteSnapshot, now: datetime) -> bool:
    if note.frontmatter.get("status") not in ("active", "pending"):
        return False
    updated = _parse_iso(str(note.frontmatter.get("updated_at") or note.frontmatter.get("created_at", "")))
    if updated is None:
        return False
    return len(note.links) >= 1 and (now - updated).days <= 21


def _fragmentation_pressure(note: NoteSnapshot, known_titles: set[str]) -> float:
    if not known_titles:
        return 0.0
    unresolved = 0
    for lnk in note.links:
        norm = lnk.strip().lower()
        if norm and norm not in known_titles:
            unresolved += 1
    if not note.links:
        return 0.0
    return min(0.2, 0.2 * (unresolved / len(note.links)))


def _completion_pressure(
    note: NoteSnapshot,
    reminders: List[ReminderSnapshot],
    now: datetime,
) -> float:
    list_name = note.frontmatter.get("list_name")
    if not list_name:
        return 0.0
    relevant = [r for r in reminders if r.list_name == list_name]
    if not relevant:
        return 0.0
    completed_recent = 0
    open_items = 0
    for reminder in relevant:
        if reminder.completed_at:
            completed = _parse_iso(reminder.completed_at)
            if completed and (now - completed).days <= 7:
                completed_recent += 1
        else:
            open_items += 1
    total = completed_recent + open_items
    if total == 0:
        return 0.0
    completion_ratio = completed_recent / total
    return max(0.0, 0.2 - completion_ratio * 0.2)


def _parse_iso(value: str) -> Optional[datetime]:
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _has_real_summary(note: NoteSnapshot) -> bool:
    summary = str(note.frontmatter.get("summary", "")).strip().lower()
    placeholders = {"one-paragraph synthesis", "_one-paragraph", "synthesis of this research"}
    return bool(summary) and not any(p in summary for p in placeholders)


def _title(note: NoteSnapshot) -> str:
    return note.frontmatter.get("title") or note.note_path.split("/")[-1].replace(".md", "")


def _has_inbox_items(notes: List[NoteSnapshot]) -> bool:
    return any("/Inbox/" in n.note_path for n in notes)


def _fallback_suggestion() -> NextSuggestion:
    return NextSuggestion(
        level=NextLevel.capture,
        primary="Capture your first idea",
        explanation="Your brain is empty. Use Quick Capture to add your first note.",
        alternates=[],
    )

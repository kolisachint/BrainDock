"""
BrainDock AI agent module — Claude API integration.

Provides three agentic functions consumed by /v1/ai/* endpoints:

  ai_classify        – classify a note's type and suggest tags
  ai_next_narrative  – enrich a next-action suggestion with a narrative paragraph
  ai_review_narrative – summarise vault state as a natural-language paragraph

All functions accept an `enabled` flag and degrade gracefully:
  - enabled=False → deterministic fallback (no API call, no dependency on anthropic)
  - enabled=True + no ANTHROPIC_API_KEY → warning logged, fallback returned
  - enabled=True + API error → fallback returned, error logged

Requires:  pip install 'brain-core[ai]'
Config:    BRAINDOCK_AI_ENABLED=true  +  ANTHROPIC_API_KEY=sk-ant-...
"""

from __future__ import annotations

import logging
import os
from typing import List, Optional

from .models import NoteSnapshot, ReminderSnapshot

log = logging.getLogger(__name__)

_MODEL = "claude-opus-4-6"

# ---------------------------------------------------------------------------
# Public return types (plain dicts so api.py Pydantic models serialise them)
# ---------------------------------------------------------------------------


def ai_classify(
    content: str,
    title: str = "",
    existing_type: Optional[str] = None,
    enabled: bool = False,
) -> dict:
    """
    Classify a note and suggest tags using Claude.

    Returns a dict matching AIClassifyResponse:
      suggested_type, confidence, reasoning, suggested_tags, ai_enabled
    """
    if not enabled:
        return _heuristic_classify(content, title, existing_type)

    try:
        client = _get_client()
        prompt = _classify_prompt(content, title, existing_type)

        response = client.messages.create(
            model=_MODEL,
            max_tokens=512,
            thinking={"type": "adaptive"},
            system=(
                "You are a second-brain assistant. Classify Obsidian notes into BrainDock types. "
                "Respond ONLY with a JSON object matching this schema (no markdown fences):\n"
                '{"suggested_type": string, "confidence": "high"|"medium"|"low", '
                '"reasoning": string, "suggested_tags": [string]}\n'
                "Valid types: idea, research, project, task, review, dashboard"
            ),
            messages=[{"role": "user", "content": prompt}],
        )

        import json
        text = next((b.text for b in response.content if b.type == "text"), "{}")
        data = json.loads(text)
        data["ai_enabled"] = True
        return data

    except Exception as exc:  # noqa: BLE001
        log.warning("ai_classify failed (%s), using heuristic fallback", exc)
        result = _heuristic_classify(content, title, existing_type)
        result["ai_enabled"] = False
        return result


def ai_next_narrative(
    primary: str,
    explanation: str,
    note_path: Optional[str] = None,
    notes: Optional[List[NoteSnapshot]] = None,
    enabled: bool = False,
) -> dict:
    """
    Write a short motivational narrative for the highest-leverage next action.

    Returns a dict matching AINextResponse: narrative, ai_enabled
    """
    if not enabled:
        return {"narrative": explanation, "ai_enabled": False}

    try:
        client = _get_client()
        context_lines = _notes_context(notes or [], max_notes=8)

        prompt = (
            f"The user's highest-leverage next action is:\n"
            f"**{primary}**\n\n"
            f"Heuristic reasoning: {explanation}\n\n"
            f"Vault context (recent / relevant notes):\n{context_lines}\n\n"
            "Write 2–3 sentences motivating the user to act on this now. "
            "Be direct, practical, and specific. No bullet points."
        )

        response = client.messages.create(
            model=_MODEL,
            max_tokens=256,
            thinking={"type": "adaptive"},
            system=(
                "You are a focused productivity coach for a knowledge worker's second brain. "
                "Your job is to write short, energising nudges that connect specific vault notes "
                "to the user's next action. Never be vague or generic."
            ),
            messages=[{"role": "user", "content": prompt}],
        )

        text = next((b.text for b in response.content if b.type == "text"), explanation)
        return {"narrative": text.strip(), "ai_enabled": True}

    except Exception as exc:  # noqa: BLE001
        log.warning("ai_next_narrative failed (%s), using raw explanation", exc)
        return {"narrative": explanation, "ai_enabled": False}


def ai_review_narrative(
    notes: Optional[List[NoteSnapshot]] = None,
    reminders: Optional[List[ReminderSnapshot]] = None,
    focus_hint: str = "",
    enabled: bool = False,
) -> dict:
    """
    Generate a concise narrative paragraph summarising vault state.

    Returns a dict matching AIReviewResponse: narrative, ai_enabled
    """
    notes = notes or []
    reminders = reminders or []

    if not enabled:
        return {"narrative": _fallback_review_narrative(notes, reminders), "ai_enabled": False}

    try:
        client = _get_client()
        context_lines = _notes_context(notes, max_notes=15)
        reminder_lines = "\n".join(
            f"- [{r.list_name}] {r.title}" + (f" (due {r.due_at})" if r.due_at else "")
            for r in reminders[:10]
        ) or "None"

        prompt = (
            f"Vault snapshot ({len(notes)} notes, {len(reminders)} reminders):\n\n"
            f"Recent/relevant notes:\n{context_lines}\n\n"
            f"Active reminders:\n{reminder_lines}\n\n"
            + (f"Focus hint from user: {focus_hint}\n\n" if focus_hint else "")
            + "Write a 3–4 sentence narrative paragraph summarising the user's current "
            "knowledge state and momentum. Highlight what is progressing well, what "
            "deserves attention, and any structural gap worth addressing. "
            "Be specific, reference note titles where relevant."
        )

        response = client.messages.create(
            model=_MODEL,
            max_tokens=384,
            thinking={"type": "adaptive"},
            system=(
                "You are a thoughtful second-brain analyst. You help knowledge workers "
                "understand the shape and momentum of their current thinking by synthesising "
                "their vault into clear, actionable narrative summaries."
            ),
            messages=[{"role": "user", "content": prompt}],
        )

        text = next((b.text for b in response.content if b.type == "text"),
                    _fallback_review_narrative(notes, reminders))
        return {"narrative": text.strip(), "ai_enabled": True}

    except Exception as exc:  # noqa: BLE001
        log.warning("ai_review_narrative failed (%s), using fallback", exc)
        return {
            "narrative": _fallback_review_narrative(notes, reminders),
            "ai_enabled": False,
        }


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _get_client():
    """Return an Anthropic client; raises ImportError or AuthenticationError if unusable."""
    try:
        import anthropic  # noqa: PLC0415
    except ImportError as exc:
        raise ImportError(
            "anthropic package not installed. Run: pip install 'brain-core[ai]'"
        ) from exc

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY environment variable not set. "
            "Set it or use BRAINDOCK_AI_ENABLED=false."
        )

    return anthropic.Anthropic(api_key=api_key)


def _classify_prompt(content: str, title: str, existing_type: Optional[str]) -> str:
    lines = []
    if title:
        lines.append(f"Title: {title}")
    if existing_type:
        lines.append(f"Current frontmatter type: {existing_type}")
    lines.append(f"\nNote content (first 800 chars):\n{content[:800]}")
    return "\n".join(lines)


def _heuristic_classify(
    content: str, title: str, existing_type: Optional[str]
) -> dict:
    """Rule-based fallback when AI is disabled."""
    text = (title + " " + content).lower()
    if existing_type:
        return {
            "suggested_type": existing_type,
            "confidence": "high",
            "reasoning": "Keeping existing type (AI disabled).",
            "suggested_tags": [],
            "ai_enabled": False,
        }

    type_keywords = {
        "task":     ["todo", "task", "action", "due", "deadline", "[ ]", "[x]"],
        "research": ["paper", "study", "source", "citation", "research", "literature"],
        "project":  ["project", "milestone", "sprint", "deliverable", "roadmap"],
        "idea":     ["idea", "concept", "brainstorm", "hypothesis", "what if"],
        "review":   ["review", "retrospective", "weekly", "daily", "reflection"],
    }
    scores = {t: sum(text.count(k) for k in kw) for t, kw in type_keywords.items()}
    best_type = max(scores, key=scores.get) if any(scores.values()) else "idea"
    confidence = "medium" if scores.get(best_type, 0) > 0 else "low"

    return {
        "suggested_type": best_type,
        "confidence": confidence,
        "reasoning": f"Heuristic: matched keywords for '{best_type}' type (AI disabled).",
        "suggested_tags": [],
        "ai_enabled": False,
    }


def _notes_context(notes: List[NoteSnapshot], max_notes: int = 10) -> str:
    """Build a compact text summary of the most recently touched notes."""
    # Sort by updated_at descending; fall back to note_path alphabetically
    def _sort_key(n: NoteSnapshot):
        return n.frontmatter.get("updated_at", "") or n.frontmatter.get("created_at", "") or ""

    sorted_notes = sorted(notes, key=_sort_key, reverse=True)[:max_notes]
    lines = []
    for n in sorted_notes:
        fm = n.frontmatter
        title = fm.get("title") or n.note_path.split("/")[-1].replace(".md", "")
        ntype = fm.get("type", "?")
        status = fm.get("status", "")
        tags = ", ".join(fm.get("tags", [])[:3])
        line = f"- [{ntype}] {title}"
        if status:
            line += f" ({status})"
        if tags:
            line += f" [{tags}]"
        lines.append(line)
    return "\n".join(lines) if lines else "No notes available."


def _fallback_review_narrative(
    notes: List[NoteSnapshot], reminders: List[ReminderSnapshot]
) -> str:
    task_count = sum(1 for n in notes if n.frontmatter.get("type") == "task")
    idea_count = sum(1 for n in notes if n.frontmatter.get("type") == "idea")
    project_count = sum(1 for n in notes if n.frontmatter.get("type") == "project")
    done_count = sum(1 for n in notes if n.frontmatter.get("status") == "done")

    parts = [f"Your vault contains {len(notes)} notes."]
    if project_count:
        parts.append(f"You have {project_count} active project(s).")
    if task_count:
        parts.append(
            f"There are {task_count} task(s)"
            + (f", {done_count} completed." if done_count else ".")
        )
    if idea_count:
        parts.append(f"{idea_count} idea(s) are waiting to be developed or promoted.")
    if reminders:
        parts.append(f"{len(reminders)} reminder(s) are active in your protected lists.")
    return " ".join(parts)

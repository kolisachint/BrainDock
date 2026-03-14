"""
BrainDock brain-core FastAPI application.

Endpoints:
  GET  /v1/health                – liveness check
  POST /v1/sync/plan             – compute SyncDiff from current snapshots
  POST /v1/sync/apply            – execute SyncDiff: apply reminder-side mutations
  POST /v1/review/run            – run review engine → ReviewNote
  POST /v1/review/daily          – generate daily review content
  POST /v1/review/weekly         – generate weekly review + synthesis content
  POST /v1/next/suggest          – run next engine → NextSuggestion
  POST /v1/dashboards/generate   – generate all managed dashboards → dict[name, content]
  POST /v1/reindex               – (re)build the semantic vector index
  POST /v1/query                 – semantic search across indexed notes
  POST /v1/suggest-links         – suggest missing wiki-links between notes
  POST /v1/links/analyze-missing – analyze unresolved links and restructure pressure
  POST /v1/promote               – promote an idea note to a project
  POST /v1/import/research       – normalize imported research markdown
  POST /v1/ai/classify           – AI-powered note classification + reasoning
  POST /v1/ai/next               – AI-enhanced next-action narrative
  POST /v1/ai/review-narrative   – AI-generated review summary paragraph
"""

from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import __version__
from .agent import ai_classify, ai_next_narrative, ai_review_narrative
from .config import settings
from .daily_review import DailyReviewOutput, generate_daily_review
from .dashboard_generator import generate_all_dashboards
from .link_analyzer import MissingLinksAnalysis, analyze_missing_links
from .link_suggester import LinkSuggestion, suggest_links
from .models import (
    BrainItem,
    NextSuggestRequest,
    NextSuggestion,
    NoteSnapshot,
    ReminderSnapshot,
    ReviewNote,
    ReviewRunRequest,
    SyncDiff,
    SyncPlanRequest,
)
from .next_engine import suggest_next
from .promoter import PromoteResult, promote_idea_to_project
from .reminders.adapter import get_adapter
from .research_importer import ImportResult, import_research_markdown
from .review_engine import run_review
from .sync.engine import compute_sync_diff
from .vector import get_vector_store
from .vector.indexer import full_reindex, query_notes
from .vector.base import VectorResult
from .weekly_review import WeeklyReviewOutput, generate_weekly_review

app = FastAPI(
    title="BrainDock brain-core",
    version=__version__,
    description="Local HTTP service for BrainDock sync, review, and next-engine logic.",
)

# Allow the Obsidian plugin (running in Electron) to call this service.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["app://obsidian.md", "http://localhost", "http://127.0.0.1"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Module-level vector store (singleton, respects BRAINDOCK_VECTOR_STORE flag)
_vector_store = get_vector_store(
    enabled=settings.vector_store_enabled,
    persist_dir=settings.vector_persist_dir,
)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@app.get("/v1/health")
def health() -> dict:
    """Liveness check. Returns service version and status."""
    return {
        "status": "ok",
        "version": __version__,
        "vector_store": "chroma" if settings.vector_store_enabled else "null",
        "reminders_mock": settings.reminders_mock,
    }


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------


class RemindersListResponse(BaseModel):
    reminders: List[ReminderSnapshot]
    source: str  # "mock" | "applescript"


@app.get("/v1/reminders/list", response_model=RemindersListResponse)
def reminders_list() -> RemindersListResponse:
    """
    Fetch all non-completed reminders from the protected lists.

    Uses the real Apple Reminders adapter when BRAINDOCK_REMINDERS_MOCK=false,
    otherwise returns from the in-process mock store.

    The Obsidian plugin calls this before running sync/review/next so it can
    pass real reminder snapshots to the stateless compute endpoints.
    """
    adapter = get_adapter(mock=settings.reminders_mock)
    reminders = adapter.list_reminders()
    source = "mock" if settings.reminders_mock else "applescript"
    return RemindersListResponse(reminders=reminders, source=source)


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------


@app.post("/v1/sync/plan", response_model=SyncDiff)
def sync_plan(request: SyncPlanRequest) -> SyncDiff:
    """
    Compute a SyncDiff from the provided Reminder and Note snapshots.

    Task notes with a protected list_name but no reminder_id will appear in
    to_create_in_reminders.  Reminders with no note_path will appear in
    to_create_in_notes.
    """
    return compute_sync_diff(notes=request.notes, reminders=request.reminders)


class SyncApplyResult(BaseModel):
    reminders_created: int = 0
    reminders_updated: int = 0
    errors: List[str] = Field(default_factory=list)
    # note-side items are returned for the plugin to write
    notes_to_create: List[BrainItem] = Field(default_factory=list)
    notes_to_update: List[BrainItem] = Field(default_factory=list)


@app.post("/v1/sync/apply", response_model=SyncApplyResult)
def sync_apply(diff: SyncDiff) -> SyncApplyResult:
    """
    Execute a SyncDiff — apply reminder-side mutations via the Reminders adapter.

    Reminder-side (done by this service):
      - to_create_in_reminders → adapter.create_reminder()
      - to_update_in_reminders → adapter.update_reminder()

    Note-side (returned for plugin to write):
      - to_create_in_notes / to_update_in_notes are forwarded back as-is.

    Uses real AppleScriptRemindersAdapter when BRAINDOCK_REMINDERS_MOCK=false.
    """
    adapter = get_adapter(mock=settings.reminders_mock)
    result = SyncApplyResult(
        notes_to_create=diff.to_create_in_notes,
        notes_to_update=diff.to_update_in_notes,
    )

    for item in diff.to_create_in_reminders:
        if not item.list_name:
            result.errors.append(f"Skipped create for '{item.title}': no list_name")
            continue
        try:
            adapter.create_reminder(
                list_name=item.list_name,
                title=item.title,
                notes=f"brain_id: {item.brain_id}\nnote_path: {item.note_path or ''}",
                due_at=item.due_at,
                brain_id=item.brain_id,
            )
            result.reminders_created += 1
        except Exception as exc:  # noqa: BLE001
            result.errors.append(f"Failed to create '{item.title}': {exc}")

    for item in diff.to_update_in_reminders:
        if not item.reminder_id:
            result.errors.append(f"Skipped update for '{item.title}': no reminder_id")
            continue
        try:
            adapter.update_reminder(
                reminder_id=item.reminder_id,
                title=item.title,
                due_at=item.due_at,
            )
            result.reminders_updated += 1
        except Exception as exc:  # noqa: BLE001
            result.errors.append(f"Failed to update '{item.title}': {exc}")

    return result


# ---------------------------------------------------------------------------
# Review
# ---------------------------------------------------------------------------


class DailyReviewRequest(BaseModel):
    reminders: List[ReminderSnapshot] = []
    notes: List[NoteSnapshot] = []
    brain_root: str = "Brain"
    review_date: Optional[str] = None


class WeeklyReviewRequest(BaseModel):
    reminders: List[ReminderSnapshot] = []
    notes: List[NoteSnapshot] = []
    brain_root: str = "Brain"
    review_date: Optional[str] = None


@app.post("/v1/review/run", response_model=ReviewNote)
def review_run(request: ReviewRunRequest) -> ReviewNote:
    """
    Run the review engine and return a ReviewNote with suggestions.

    Checks performed:
      - Missing frontmatter fields
      - Tasks with no due date
      - Reminders with no linked note
      - Idea promotion candidates
      - Research notes missing summary
      - Stale notes (not updated in 14+ days)
      - Inbox overflow
    """
    return run_review(notes=request.notes, reminders=request.reminders)


@app.post("/v1/review/daily", response_model=DailyReviewOutput)
def review_daily(request: DailyReviewRequest) -> DailyReviewOutput:
    return generate_daily_review(
        notes=request.notes,
        reminders=request.reminders,
        brain_root=request.brain_root,
        review_date=_parse_date_or_none(request.review_date),
    )


@app.post("/v1/review/weekly", response_model=WeeklyReviewOutput)
def review_weekly(request: WeeklyReviewRequest) -> WeeklyReviewOutput:
    return generate_weekly_review(
        notes=request.notes,
        reminders=request.reminders,
        brain_root=request.brain_root,
        review_date=_parse_date_or_none(request.review_date),
        vector_store=_vector_store,
    )


# ---------------------------------------------------------------------------
# Next engine
# ---------------------------------------------------------------------------


@app.post("/v1/next/suggest", response_model=NextSuggestion)
def next_suggest(request: NextSuggestRequest) -> NextSuggestion:
    """
    Return the highest-leverage next action given current vault state.

    Scores all notes using the PRD formula and returns the top Focus (L5)
    suggestion with up to two alternates from lower levels.
    """
    return suggest_next(
        notes=request.notes,
        reminders=request.reminders,
        active_note_path=request.active_note_path,
    )


# ---------------------------------------------------------------------------
# Dashboard generation
# ---------------------------------------------------------------------------


class DashboardsRequest(BaseModel):
    reminders: list[ReminderSnapshot] = []
    notes: list[NoteSnapshot] = []


class DashboardsResponse(BaseModel):
    dashboards: Dict[str, str]  # filename → full markdown content


@app.post("/v1/dashboards/generate", response_model=DashboardsResponse)
def dashboards_generate(request: DashboardsRequest) -> DashboardsResponse:
    """
    Generate (or regenerate) all managed dashboards.

    Returns a dict mapping dashboard filename to full markdown content.
    The plugin writes each file to Brain/Dashboards/<name>, using
    inject_generated_section() to preserve manually-written content.

    Dashboards generated:
      - Goals.md
      - Bucket List.md
      - Everyday.md
      - Open Loops.md
      - Weekly Focus.md
    """
    dashboards = generate_all_dashboards(
        notes=request.notes,
        reminders=request.reminders,
    )
    return DashboardsResponse(dashboards=dashboards)


# ---------------------------------------------------------------------------
# Semantic retrieval
# ---------------------------------------------------------------------------


class ReindexRequest(BaseModel):
    notes: List[NoteSnapshot] = []


class ReindexResponse(BaseModel):
    indexed_count: int
    vector_store: str  # "null" | "chroma"


@app.post("/v1/reindex", response_model=ReindexResponse)
def reindex(request: ReindexRequest) -> ReindexResponse:
    """
    (Re)build the semantic vector index from the provided notes.

    Replaces the entire index on each call. Notes without a brain_id are
    skipped.  Returns the number of items indexed.

    Requires BRAINDOCK_VECTOR_STORE=true and `pip install 'brain-core[vector]'`.
    When the vector store is disabled (null mode), indexed_count is always 0.
    """
    count = full_reindex(_vector_store, request.notes)
    store_name = "chroma" if settings.vector_store_enabled else "null"
    return ReindexResponse(indexed_count=count, vector_store=store_name)


class QueryRequest(BaseModel):
    text: str
    n_results: int = 5


class QueryResponse(BaseModel):
    results: List[VectorResult]
    vector_store: str


@app.post("/v1/query", response_model=QueryResponse)
def semantic_query(request: QueryRequest) -> QueryResponse:
    """
    Semantic search across indexed notes.

    Returns up to *n_results* notes most similar to the query text.
    Results are sorted by score descending (1.0 = identical, 0.0 = unrelated).
    Returns an empty list when the store is empty or the query is blank.
    """
    results = query_notes(_vector_store, request.text, request.n_results)
    store_name = "chroma" if settings.vector_store_enabled else "null"
    return QueryResponse(results=results, vector_store=store_name)


# ---------------------------------------------------------------------------
# Link suggestions
# ---------------------------------------------------------------------------


class SuggestLinksRequest(BaseModel):
    notes: List[NoteSnapshot] = []
    min_confidence: float = 0.2


class SuggestLinksResponse(BaseModel):
    suggestions: List[LinkSuggestion]


@app.post("/v1/suggest-links", response_model=SuggestLinksResponse)
def suggest_links_endpoint(request: SuggestLinksRequest) -> SuggestLinksResponse:
    """
    Suggest missing wiki-links between notes.

    Uses tag overlap and title mentions as heuristic signals.
    Suggestions are sorted by confidence descending.
    Only notes above *min_confidence* are returned.
    """
    suggestions = suggest_links(
        notes=request.notes,
        min_confidence=request.min_confidence,
    )
    return SuggestLinksResponse(suggestions=suggestions)


class MissingLinksRequest(BaseModel):
    notes: List[NoteSnapshot] = []


@app.post("/v1/links/analyze-missing", response_model=MissingLinksAnalysis)
def analyze_missing_links_endpoint(request: MissingLinksRequest) -> MissingLinksAnalysis:
    return analyze_missing_links(request.notes)


# ---------------------------------------------------------------------------
# Idea promotion
# ---------------------------------------------------------------------------


class PromoteRequest(BaseModel):
    note: NoteSnapshot


@app.post("/v1/promote", response_model=PromoteResult)
def promote(request: PromoteRequest) -> PromoteResult:
    """
    Validate and compute promotion of an Idea note to a Project.

    Returns updated frontmatter when success=True.  The plugin applies
    the frontmatter changes and moves the note to Brain/Projects/.
    No I/O is performed on the service side.
    """
    return promote_idea_to_project(request.note)


# ---------------------------------------------------------------------------
# Research import
# ---------------------------------------------------------------------------


class ImportResearchRequest(BaseModel):
    raw_content: str
    notes: List[NoteSnapshot] = []
    brain_root: str = "Brain"
    source_url: Optional[str] = None
    source_label: Optional[str] = None


@app.post("/v1/import/research", response_model=ImportResult)
def import_research(request: ImportResearchRequest) -> ImportResult:
    return import_research_markdown(
        raw_content=request.raw_content,
        existing_notes=request.notes,
        brain_root=request.brain_root,
        source_url=request.source_url,
        source_label=request.source_label,
    )


def _parse_date_or_none(raw: Optional[str]):
    if not raw:
        return None
    try:
        return __import__("datetime").date.fromisoformat(raw)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# AI / agentic endpoints  (require BRAINDOCK_AI_ENABLED=true + ANTHROPIC_API_KEY)
# ---------------------------------------------------------------------------


class AIClassifyRequest(BaseModel):
    content: str
    title: str = ""
    existing_type: Optional[str] = None


class AIClassifyResponse(BaseModel):
    suggested_type: str
    confidence: str          # "high" | "medium" | "low"
    reasoning: str
    suggested_tags: List[str] = Field(default_factory=list)
    ai_enabled: bool


@app.post("/v1/ai/classify", response_model=AIClassifyResponse)
def ai_classify_endpoint(request: AIClassifyRequest) -> AIClassifyResponse:
    """
    Use Claude to classify a note and suggest tags.

    When BRAINDOCK_AI_ENABLED=false (default), returns a deterministic
    heuristic result without calling the API.
    """
    return ai_classify(
        content=request.content,
        title=request.title,
        existing_type=request.existing_type,
        enabled=settings.ai_enabled,
    )


class AINextRequest(BaseModel):
    primary: str
    explanation: str
    note_path: Optional[str] = None
    notes: List[NoteSnapshot] = []


class AINextResponse(BaseModel):
    narrative: str
    ai_enabled: bool


@app.post("/v1/ai/next", response_model=AINextResponse)
def ai_next_endpoint(request: AINextRequest) -> AINextResponse:
    """
    Enrich a next-action suggestion with an AI-written narrative paragraph.

    Falls back to the raw explanation when AI is disabled.
    """
    return ai_next_narrative(
        primary=request.primary,
        explanation=request.explanation,
        note_path=request.note_path,
        notes=request.notes,
        enabled=settings.ai_enabled,
    )


class AIReviewRequest(BaseModel):
    notes: List[NoteSnapshot] = []
    reminders: List[ReminderSnapshot] = []
    focus_hint: str = ""


class AIReviewResponse(BaseModel):
    narrative: str
    ai_enabled: bool


@app.post("/v1/ai/review-narrative", response_model=AIReviewResponse)
def ai_review_endpoint(request: AIReviewRequest) -> AIReviewResponse:
    """
    Generate a concise AI-written narrative paragraph summarising vault state.

    Falls back to a structured summary when AI is disabled.
    """
    return ai_review_narrative(
        notes=request.notes,
        reminders=request.reminders,
        focus_hint=request.focus_hint,
        enabled=settings.ai_enabled,
    )

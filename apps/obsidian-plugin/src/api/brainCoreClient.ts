/**
 * BrainDock brain-core HTTP client.
 *
 * All methods return null / false on network errors so the plugin can degrade
 * gracefully when the Python service is not running.
 *
 * Base URL comes from plugin settings (default: http://127.0.0.1:8765).
 */

import type {
  BrainItem,
  NoteSnapshot,
  NextSuggestion,
  ReviewNote,
  ReminderSnapshot,
  SyncDiff,
} from "braindock-shared-models";

export interface DashboardsResponse {
  dashboards: Record<string, string>; // filename → markdown content
}

export interface RemindersListResponse {
  reminders: ReminderSnapshot[];
  source: "mock" | "applescript";
}

export interface VectorResult {
  id: string;
  note_path: string;
  title: string;
  excerpt: string;
  score: number;
}

export interface QueryResponse {
  results: VectorResult[];
  vector_store: string;
}

export interface ReindexResponse {
  indexed_count: number;
  vector_store: string;
}

export interface LinkSuggestion {
  from_path: string;
  to_path: string;
  to_title: string;
  reason: string;
  confidence: number;
}

export interface SuggestLinksResponse {
  suggestions: LinkSuggestion[];
}

export interface MissingNoteCandidate {
  title: string;
  reference_count: number;
  referenced_by: string[];
}

export interface HubCandidate {
  title: string;
  reference_count: number;
  exists: boolean;
}

export interface MergeCandidate {
  path_a: string;
  title_a: string;
  path_b: string;
  title_b: string;
  similarity: number;
}

export interface MissingLinksAnalysis {
  missing_notes: MissingNoteCandidate[];
  repeated_concepts: MissingNoteCandidate[];
  hub_candidates: HubCandidate[];
  merge_candidates: MergeCandidate[];
  total_links_scanned: number;
  unresolved_count: number;
  restructure_suggestions: string[];
}

export interface DailyReviewOutput {
  review_date: string;
  note_path: string;
  content: string;
  frontmatter_fields: Record<string, unknown>;
}

export interface WeeklyReviewOutput {
  week_label: string;
  review_path: string;
  synthesis_path: string;
  review_content: string;
  synthesis_content: string;
  review_frontmatter_fields: Record<string, unknown>;
  synthesis_frontmatter_fields: Record<string, unknown>;
}

export interface ImportResearchResult {
  brain_id: string;
  title: string;
  note_path: string;
  normalized_content: string;
  source_url?: string;
  warnings: string[];
  linked_note_paths: string[];
  suggested_links: Array<{
    note_path: string;
    title: string;
    reason: string;
  }>;
}

export interface PromoteResult {
  success: boolean;
  note_path: string;
  brain_id?: string;
  updated_frontmatter: Record<string, unknown>;
  error?: string;
}

export interface SyncApplyResult {
  reminders_created: number;
  reminders_updated: number;
  errors: string[];
  notes_to_create: BrainItem[];
  notes_to_update: BrainItem[];
}

export interface AIReviewResponse {
  narrative: string;
  ai_enabled: boolean;
}

export class BrainCoreClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/$/, "");
  }

  // ---------------------------------------------------------------------------
  // Health
  // ---------------------------------------------------------------------------

  /** Returns true if the brain-core service is reachable. */
  async checkHealth(): Promise<boolean> {
    try {
      const resp = await fetch(`${this.baseUrl}/v1/health`, {
        method: "GET",
        signal: AbortSignal.timeout(3000),
      });
      return resp.ok;
    } catch {
      return false;
    }
  }

  // ---------------------------------------------------------------------------
  // Reminders
  // ---------------------------------------------------------------------------

  /**
   * Fetch all non-completed reminders from the protected lists via brain-core.
   * Returns null if the service is unreachable.
   */
  async listReminders(): Promise<RemindersListResponse | null> {
    try {
      const resp = await fetch(`${this.baseUrl}/v1/reminders/list`, {
        method: "GET",
        signal: AbortSignal.timeout(10000),
      });
      if (!resp.ok) return null;
      return (await resp.json()) as RemindersListResponse;
    } catch {
      return null;
    }
  }

  // ---------------------------------------------------------------------------
  // Sync
  // ---------------------------------------------------------------------------

  /**
   * Compute a SyncDiff from the current vault + reminders snapshots.
   * Returns null if the service is unreachable.
   */
  async syncPlan(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[]
  ): Promise<SyncDiff | null> {
    return this._post<SyncDiff>("/v1/sync/plan", { notes, reminders });
  }

  /**
   * Apply a SyncDiff: mutate Apple Reminders (create/update) via the service.
   * The response includes note-side items for the plugin to write.
   * Returns null if the service is unreachable.
   */
  async syncApply(diff: SyncDiff): Promise<SyncApplyResult | null> {
    return this._post<SyncApplyResult>("/v1/sync/apply", diff);
  }

  // ---------------------------------------------------------------------------
  // Review
  // ---------------------------------------------------------------------------

  /**
   * Run the review engine and return a ReviewNote.
   * Returns null if the service is unreachable.
   */
  async runReview(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[]
  ): Promise<ReviewNote | null> {
    return this._post<ReviewNote>("/v1/review/run", { notes, reminders });
  }

  async runDailyReview(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[],
    brainRoot: string,
    reviewDate?: string
  ): Promise<DailyReviewOutput | null> {
    return this._post<DailyReviewOutput>("/v1/review/daily", {
      notes,
      reminders,
      brain_root: brainRoot,
      review_date: reviewDate,
    });
  }

  async runWeeklyReview(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[],
    brainRoot: string,
    reviewDate?: string
  ): Promise<WeeklyReviewOutput | null> {
    return this._post<WeeklyReviewOutput>("/v1/review/weekly", {
      notes,
      reminders,
      brain_root: brainRoot,
      review_date: reviewDate,
    });
  }

  // ---------------------------------------------------------------------------
  // Next engine
  // ---------------------------------------------------------------------------

  /**
   * Ask the next engine for the highest-leverage next action.
   * Returns null if the service is unreachable.
   */
  async suggestNext(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[],
    activeNotePath?: string
  ): Promise<NextSuggestion | null> {
    return this._post<NextSuggestion>("/v1/next/suggest", {
      notes,
      reminders,
      active_note_path: activeNotePath,
    });
  }

  // ---------------------------------------------------------------------------
  // Dashboards
  // ---------------------------------------------------------------------------

  /**
   * Generate all managed dashboards.
   * Returns null if the service is unreachable.
   */
  async generateDashboards(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[]
  ): Promise<DashboardsResponse | null> {
    return this._post<DashboardsResponse>("/v1/dashboards/generate", {
      notes,
      reminders,
    });
  }

  // ---------------------------------------------------------------------------
  // Semantic retrieval (Milestone 4)
  // ---------------------------------------------------------------------------

  /**
   * Trigger a full reindex of the semantic vector store.
   * Requires BRAINDOCK_VECTOR_STORE=true on the service side.
   */
  async reindex(notes: NoteSnapshot[]): Promise<ReindexResponse | null> {
    return this._post<ReindexResponse>("/v1/reindex", { notes });
  }

  /**
   * Semantic search across indexed notes.
   * Returns empty results when the vector store is disabled (null mode).
   */
  async queryBrain(
    text: string,
    nResults: number = 5
  ): Promise<QueryResponse | null> {
    return this._post<QueryResponse>("/v1/query", {
      text,
      n_results: nResults,
    });
  }

  // ---------------------------------------------------------------------------
  // Link suggestions (Milestone 4)
  // ---------------------------------------------------------------------------

  /**
   * Suggest missing wiki-links between notes based on tag overlap and title mentions.
   */
  async suggestLinks(
    notes: NoteSnapshot[],
    minConfidence: number = 0.2
  ): Promise<SuggestLinksResponse | null> {
    return this._post<SuggestLinksResponse>("/v1/suggest-links", {
      notes,
      min_confidence: minConfidence,
    });
  }

  async analyzeMissingLinks(
    notes: NoteSnapshot[]
  ): Promise<MissingLinksAnalysis | null> {
    return this._post<MissingLinksAnalysis>("/v1/links/analyze-missing", {
      notes,
    });
  }

  // ---------------------------------------------------------------------------
  // Idea promotion (Milestone 4)
  // ---------------------------------------------------------------------------

  /**
   * Validate and compute the promotion of an Idea note to a Project.
   * Returns updated_frontmatter on success for the plugin to apply.
   */
  async promoteIdea(note: NoteSnapshot): Promise<PromoteResult | null> {
    return this._post<PromoteResult>("/v1/promote", { note });
  }

  async importResearchMarkdown(
    rawContent: string,
    notes: NoteSnapshot[],
    brainRoot: string,
    sourceUrl?: string,
    sourceLabel?: string
  ): Promise<ImportResearchResult | null> {
    return this._post<ImportResearchResult>("/v1/import/research", {
      raw_content: rawContent,
      notes,
      brain_root: brainRoot,
      source_url: sourceUrl,
      source_label: sourceLabel,
    });
  }

  // ---------------------------------------------------------------------------
  // AI enrichment — used by review commands only
  // (BRAINDOCK_AI_ENABLED=true + ANTHROPIC_API_KEY required on service side)
  // ---------------------------------------------------------------------------

  /**
   * Generate a concise AI narrative paragraph summarising vault state.
   * Used by Review My Brain, Run Daily Review, and Run Weekly Review.
   * Falls back to a structured summary when AI is disabled.
   */
  async aiReviewNarrative(
    notes: NoteSnapshot[],
    reminders: ReminderSnapshot[],
    focusHint: string = ""
  ): Promise<AIReviewResponse | null> {
    return this._post<AIReviewResponse>("/v1/ai/review-narrative", {
      notes,
      reminders,
      focus_hint: focusHint,
    });
  }

  // ---------------------------------------------------------------------------
  // Private
  // ---------------------------------------------------------------------------

  private async _post<T>(path: string, body: unknown): Promise<T | null> {
    try {
      const resp = await fetch(`${this.baseUrl}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(10000),
      });
      if (!resp.ok) return null;
      return (await resp.json()) as T;
    } catch {
      return null;
    }
  }
}

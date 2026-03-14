/**
 * BrainDock shared models.
 *
 * These TypeScript interfaces mirror the Pydantic models in
 * services/brain-core/brain_core/models.py.
 *
 * Keep both in sync when fields are added or changed.
 */

// ---------------------------------------------------------------------------
// Enums / union types
// ---------------------------------------------------------------------------

export type ItemType = "idea" | "research" | "project" | "task" | "review" | "dashboard";

export type ItemStatus = "pending" | "active" | "done" | "stale";

export type ItemSource = "reminders" | "obsidian" | "ai_capture";

export type SyncState = "unsynced" | "synced" | "conflict";

export type SuggestionType = "merge" | "split" | "rename" | "move" | "promote" | "clarify" | "create";

export type NextLevel = 1 | 2 | 3 | 4 | 5;

// ---------------------------------------------------------------------------
// Core canonical object
// ---------------------------------------------------------------------------

/**
 * Base model for every BrainDock canonical object (Idea, Research, Project,
 * Task, Review, Dashboard).
 */
export interface BrainItem {
  brain_id: string;
  type: ItemType;
  title: string;
  status: ItemStatus;
  source: ItemSource;
  /** One of the protected Apple Reminders lists, or another list name. */
  list_name?: string;
  note_path?: string;
  reminder_id?: string;
  /** ISO datetime string. */
  due_at?: string;
  tags: string[];
  links: string[];
  /** ISO datetime string. */
  last_touched?: string;
  sync_state: SyncState;
}

// ---------------------------------------------------------------------------
// Specialised object types (extend BrainItem with domain-specific fields)
// ---------------------------------------------------------------------------

export interface Idea extends BrainItem {
  type: "idea";
  linked_projects?: string[];
  linked_research?: string[];
}

export interface Research extends BrainItem {
  type: "research";
  topics?: string[];
  summary?: string;
  linked_ideas?: string[];
  linked_projects?: string[];
}

export interface Project extends BrainItem {
  type: "project";
  linked_ideas?: string[];
  linked_research?: string[];
  linked_tasks?: string[];
}

export interface Task extends BrainItem {
  type: "task";
  note_path?: string;
}

export interface Review extends BrainItem {
  type: "review";
  reviewed_at?: string;
}

export interface Dashboard extends BrainItem {
  type: "dashboard";
  linked_lists?: string[];
}

// ---------------------------------------------------------------------------
// Sync payloads
// ---------------------------------------------------------------------------

export interface ReminderSnapshot {
  id: string;
  list_name: string;
  title: string;
  notes?: string;
  due_at?: string;
  completed_at?: string;
  brain_id?: string;
  note_path?: string;
}

export interface NoteSnapshot {
  brain_id?: string;
  note_path: string;
  frontmatter: Record<string, unknown>;
  content: string;
  links: string[];
}

export interface SyncDiff {
  to_create_in_reminders: BrainItem[];
  to_update_in_reminders: BrainItem[];
  to_create_in_notes: BrainItem[];
  to_update_in_notes: BrainItem[];
}

// ---------------------------------------------------------------------------
// Review payloads
// ---------------------------------------------------------------------------

export interface ReviewSuggestion {
  suggestion_type: SuggestionType;
  title: string;
  rationale: string;
  affected_paths: string[];
}

export interface ReviewNote {
  title: string;
  /** Full markdown content of the review note. */
  content: string;
  suggestions: ReviewSuggestion[];
}

// ---------------------------------------------------------------------------
// Next-engine payloads
// ---------------------------------------------------------------------------

export interface NextSuggestion {
  /** 1 = capture, 2 = link, 3 = action, 4 = restructure, 5 = focus */
  level: NextLevel;
  primary: string;
  explanation: string;
  note_path?: string;
  /** Up to two alternative suggestions. */
  alternates: string[];
}

// ---------------------------------------------------------------------------
// API request wrappers
// ---------------------------------------------------------------------------

export interface SyncPlanRequest {
  reminders: ReminderSnapshot[];
  notes: NoteSnapshot[];
}

export interface ReviewRunRequest {
  reminders: ReminderSnapshot[];
  notes: NoteSnapshot[];
}

export interface NextSuggestRequest {
  reminders: ReminderSnapshot[];
  notes: NoteSnapshot[];
  active_note_path?: string;
}

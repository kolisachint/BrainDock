/**
 * BrainDock note writer utilities (pure functions, no Vault I/O).
 *
 * Handles:
 * - Resolving vault paths from type + title
 * - Building YAML frontmatter
 * - Rendering section-based note bodies
 * - Generating append-log entries for existing notes
 *
 * Vault writes are performed by the caller (QuickCaptureModal in main.ts).
 * Mirrors brain_core/note_writer.py — keep both in sync.
 */

import type { NoteType } from "./classifier";

// ---------------------------------------------------------------------------
// Path resolution
// ---------------------------------------------------------------------------

const FOLDER_MAP: Record<NoteType | "review" | "dashboard", string> = {
  idea:      "Ideas",
  research:  "Research",
  project:   "Projects",
  task:      "Tasks",
  review:    "Reviews",
  dashboard: "Dashboards",
};

/** Strip characters illegal in filenames and trim to 80 chars. */
export function sanitizeTitle(title: string): string {
  return title
    .replace(/[\\/*?:"<>|#\[\]]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 80);
}

/** Return the vault-relative path for a note. */
export function resolveNotePath(
  brainRoot: string,
  type: NoteType,
  title: string
): string {
  const folder = FOLDER_MAP[type];
  const filename = sanitizeTitle(title);
  return `${brainRoot}/${folder}/${filename}.md`;
}

// ---------------------------------------------------------------------------
// Frontmatter
// ---------------------------------------------------------------------------

export interface NoteFrontmatter {
  brain_id: string;
  type: NoteType;
  title: string;
  status: "pending" | "active" | "done" | "stale";
  source: "obsidian" | "reminders" | "ai_capture";
  created_at: string;
  updated_at: string;
  list_name?: string;
  reminder_id?: string;
  due_at?: string;
  note_path?: string;
  tags: string[];
  sync_state: "unsynced" | "synced" | "conflict";
}

/** Render a YAML frontmatter block from the given fields. */
export function buildFrontmatter(fm: NoteFrontmatter): string {
  const lines: string[] = [
    "---",
    `brain_id: ${fm.brain_id}`,
    `type: ${fm.type}`,
    `title: "${fm.title.replace(/"/g, '\\"')}"`,
    `status: ${fm.status}`,
    `source: ${fm.source}`,
    `created_at: ${fm.created_at}`,
    `updated_at: ${fm.updated_at}`,
  ];

  if (fm.list_name)   lines.push(`list_name: ${fm.list_name}`);
  if (fm.reminder_id) lines.push(`reminder_id: ${fm.reminder_id}`);
  if (fm.due_at)      lines.push(`due_at: ${fm.due_at}`);
  if (fm.note_path)   lines.push(`note_path: ${fm.note_path}`);

  const tagList = fm.tags.length ? `[${fm.tags.join(", ")}]` : "[]";
  lines.push(`tags: ${tagList}`);
  lines.push(`sync_state: ${fm.sync_state}`);
  lines.push("---");
  return lines.join("\n");
}

/** Return an ISO UTC timestamp string (seconds precision). */
export function nowIso(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

// ---------------------------------------------------------------------------
// Body templates
// ---------------------------------------------------------------------------

export function buildNoteBody(type: NoteType, title: string): string {
  switch (type) {
    case "idea":     return ideaBody(title);
    case "research": return researchBody(title);
    case "project":  return projectBody(title);
    case "task":     return taskBody(title);
  }
}

function ideaBody(title: string): string {
  return [
    `# ${title}`,
    "",
    "## The idea",
    "",
    "_What is this about?_",
    "",
    "## Why it matters",
    "",
    "_What problem does this solve or opportunity does it create?_",
    "",
    "## Open questions",
    "",
    "- [ ]",
    "",
    "## Next steps",
    "",
    "- [ ]",
    "",
    "## Links",
    "",
    "-",
  ].join("\n");
}

function researchBody(title: string): string {
  return [
    `# ${title}`,
    "",
    "## Summary",
    "",
    "_One-paragraph synthesis of this research topic._",
    "",
    "## Findings",
    "",
    "-",
    "",
    "## Open questions",
    "",
    "- [ ]",
    "",
    "## Sources",
    "",
    "-",
    "",
    "## Decisions made",
    "",
    "-",
  ].join("\n");
}

function projectBody(title: string): string {
  return [
    `# ${title}`,
    "",
    "## Goal",
    "",
    "_What does success look like?_",
    "",
    "## Context",
    "",
    "_Why does this matter now?_",
    "",
    "## Tasks",
    "",
    "- [ ]",
    "",
    "## Open questions",
    "",
    "- [ ]",
    "",
    "## Research & references",
    "",
    "-",
    "",
    "## Notes & decisions",
    "",
    "-",
  ].join("\n");
}

function taskBody(title: string): string {
  return [
    `# ${title}`,
    "",
    "## Context",
    "",
    "_Why does this task exist?_",
    "",
    "## Acceptance criteria",
    "",
    "- [ ]",
    "",
    "## Notes",
    "",
    "-",
  ].join("\n");
}

// ---------------------------------------------------------------------------
// Full note assembly
// ---------------------------------------------------------------------------

/** Return the complete note string: frontmatter + blank line + body. */
export function buildNoteContent(fm: NoteFrontmatter, title: string): string {
  return buildFrontmatter(fm) + "\n\n" + buildNoteBody(fm.type, title) + "\n";
}

/** Build a timestamped log entry to append to an existing note. */
export function buildAppendEntry(text: string): string {
  const ts = new Date().toLocaleString("sv-SE", {
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit",
  }).replace("T", " ");
  return `\n\n---\n*Captured ${ts}*\n\n${text}\n`;
}

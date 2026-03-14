/**
 * Deterministic note-type classifier.
 *
 * Rules (checked in priority order):
 *   1. task      – input contains a time-cue word/phrase
 *   2. research  – input starts with a research-intent prefix
 *   3. project   – input starts with a project-intent prefix
 *   4. idea      – everything else
 *
 * Mirrors brain_core/classifier.py — keep both in sync.
 *
 * TODO (Milestone 4): optionally call /v1/classify for AI-assisted classification.
 */

export type NoteType = "idea" | "research" | "project" | "task";

// ---------------------------------------------------------------------------
// Rule sets
// ---------------------------------------------------------------------------

const TIME_CUES: string[] = [
  "tomorrow",
  "today",
  "tonight",
  "this morning",
  "this evening",
  "by eod",
  "by end of day",
  "by end of week",
  "next week",
  "this week",
  "asap",
  "deadline",
  "due",
  "schedule",
  "scheduled",
  "remind",
  "reminder",
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
];

const RESEARCH_PREFIXES: string[] = [
  "research",
  "explore",
  "investigate",
  "look into",
  "study",
  "find out",
  "learn about",
  "learn how",
  "understand",
  "dig into",
  "read about",
  "review literature",
];

const PROJECT_PREFIXES: string[] = [
  "build",
  "create",
  "refine",
  "ship",
  "launch",
  "design",
  "develop",
  "implement",
  "start",
  "make",
  "draft",
  "write",
  "prototype",
  "set up",
  "setup",
  "deploy",
  "publish",
];

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

/**
 * Classify free-text input into a NoteType.
 *
 * @example
 * classify("Build AI research workflow")  // → "project"
 * classify("Research Apple Reminders")    // → "research"
 * classify("Refine BrainDock PRD tomorrow") // → "task"
 * classify("An interesting AI thought")   // → "idea"
 */
export function classify(text: string): NoteType {
  const lower = text.toLowerCase().trim();

  if (hasTimeCue(lower)) return "task";
  if (startsWithAny(lower, RESEARCH_PREFIXES)) return "research";
  if (startsWithAny(lower, PROJECT_PREFIXES)) return "project";
  return "idea";
}

// ---------------------------------------------------------------------------
// Private helpers
// ---------------------------------------------------------------------------

function hasTimeCue(lower: string): boolean {
  for (const cue of TIME_CUES) {
    if (cue.includes(" ")) {
      if (lower.includes(cue)) return true;
    } else {
      // Word-boundary check via regex
      if (new RegExp(`\\b${escapeRegex(cue)}\\b`).test(lower)) return true;
    }
  }
  return false;
}

function startsWithAny(lower: string, prefixes: string[]): boolean {
  for (const prefix of prefixes) {
    if (lower.startsWith(prefix)) {
      const rest = lower.slice(prefix.length);
      if (!rest || !/^[a-z]/i.test(rest)) return true;
    }
  }
  return false;
}

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

import {
  App,
  Modal,
  Notice,
  Plugin,
  TFile,
  TextComponent,
} from "obsidian";
import { readFile } from "node:fs/promises";
import {
  BrainDockSettings,
  BrainDockSettingTab,
  DEFAULT_SETTINGS,
} from "./settings";
import { newBrainId } from "./utils/idGen";
import { classify, type NoteType } from "./utils/classifier";
import {
  buildAppendEntry,
  buildNoteContent,
  nowIso,
  resolveNotePath,
  type NoteFrontmatter,
} from "./utils/noteWriter";
import { buildNoteSnapshots } from "./vault/snapshot";
import { BrainCoreClient } from "./api/brainCoreClient";
import {
  GENERATED_START,
  GENERATED_END,
} from "./utils/dashboardMarkers";

// ---------------------------------------------------------------------------
// Vault helpers
// ---------------------------------------------------------------------------

async function ensureFolder(app: App, folderPath: string): Promise<void> {
  if (!app.vault.getAbstractFileByPath(folderPath)) {
    await app.vault.createFolder(folderPath);
  }
}

async function ensureNote(
  app: App,
  filePath: string,
  content: string
): Promise<TFile> {
  const parts = filePath.split("/");
  if (parts.length > 1) {
    await ensureFolder(app, parts.slice(0, -1).join("/"));
  }
  const existing = app.vault.getAbstractFileByPath(filePath);
  if (existing instanceof TFile) return existing;
  return app.vault.create(filePath, content);
}

/**
 * Write or update a managed BrainDock file.
 * If the file already exists and contains BrainDock markers, replace only the
 * generated section (preserves manually written content above the marker).
 * If no markers exist, overwrite the file entirely.
 */
async function writeManagedNote(
  app: App,
  filePath: string,
  newContent: string
): Promise<void> {
  const parts = filePath.split("/");
  if (parts.length > 1) {
    await ensureFolder(app, parts.slice(0, -1).join("/"));
  }
  const existing = app.vault.getAbstractFileByPath(filePath);
  if (existing instanceof TFile) {
    const current = await app.vault.read(existing);
    const startIdx = current.indexOf(GENERATED_START);
    const endIdx   = current.indexOf(GENERATED_END);
    if (startIdx !== -1 && endIdx !== -1) {
      // Replace just the generated section
      const before = current.slice(0, startIdx);
      const after  = current.slice(endIdx + GENERATED_END.length);
      const startInNew = newContent.indexOf(GENERATED_START);
      const endInNew   = newContent.indexOf(GENERATED_END);
      if (startInNew !== -1 && endInNew !== -1) {
        const newBlock = newContent.slice(startInNew, endInNew + GENERATED_END.length);
        await app.vault.modify(existing, before + newBlock + after);
        return;
      }
    }
    await app.vault.modify(existing, newContent);
  } else {
    await app.vault.create(filePath, newContent);
  }
}

function buildManagedFrontmatter(
  fields: Record<string, unknown>,
  title: string
): string {
  const now = nowIso();
  const brainId = typeof fields.brain_id === "string" ? fields.brain_id : newBrainId();
  const lines = [
    "---",
    `brain_id: ${brainId}`,
    `type: ${String(fields.type ?? "review")}`,
    `title: "${String(fields.title ?? title).replace(/"/g, '\\"')}"`,
    `status: ${String(fields.status ?? "pending")}`,
    `source: ${String(fields.source ?? "obsidian")}`,
    `created_at: ${String(fields.created_at ?? now)}`,
    `updated_at: ${now}`,
  ];

  for (const [key, value] of Object.entries(fields)) {
    if (
      ["brain_id", "type", "title", "status", "source", "created_at", "updated_at", "tags", "sync_state"].includes(key) ||
      value === undefined
    ) {
      continue;
    }
    if (Array.isArray(value)) {
      lines.push(`${key}: [${value.map(v => JSON.stringify(v)).join(", ")}]`);
    } else {
      lines.push(`${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`);
    }
  }

  const tags = Array.isArray(fields.tags) ? fields.tags : [];
  lines.push(`tags: [${tags.map(tag => JSON.stringify(tag)).join(", ")}]`);
  lines.push(`sync_state: ${String(fields.sync_state ?? "unsynced")}`);
  lines.push("---");
  return lines.join("\n");
}

async function writeManagedReviewLikeNote(
  app: App,
  filePath: string,
  bodyContent: string,
  frontmatterFields: Record<string, unknown>
): Promise<TFile> {
  const existing = app.vault.getAbstractFileByPath(filePath);
  if (existing instanceof TFile) {
    await writeManagedNote(app, filePath, bodyContent);
    return existing;
  }

  const frontmatter = buildManagedFrontmatter(frontmatterFields, filePath.split("/").pop()?.replace(".md", "") ?? "Review");
  return ensureNote(app, filePath, `${frontmatter}\n\n${bodyContent}`);
}

function todayDateString(): string {
  return new Date().toISOString().slice(0, 10);
}

function yearString(): string {
  return todayDateString().slice(0, 4);
}

// ---------------------------------------------------------------------------
// Quick Capture Modal
// ---------------------------------------------------------------------------

const TYPE_LABELS: Record<NoteType, string> = {
  idea:     "Idea",
  research: "Research",
  project:  "Project",
  task:     "Task",
};

class QuickCaptureModal extends Modal {
  private plugin: BrainDockPlugin;
  private inputEl!: TextComponent;
  private previewEl!: HTMLElement;

  constructor(app: App, plugin: BrainDockPlugin) {
    super(app);
    this.plugin = plugin;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h3", { text: "BrainDock: Quick Capture" });
    contentEl.createEl("p", {
      text: "Type an idea, task, project, or research topic. " +
            "BrainDock classifies it and creates the right note.",
      cls: "setting-item-description",
    });

    this.inputEl = new TextComponent(contentEl);
    this.inputEl.inputEl.style.cssText = "width:100%;margin-top:8px;";
    this.inputEl.setPlaceholder(
      "e.g. Build AI research workflow / Research Reminders sync / Fix login bug tomorrow"
    );

    this.previewEl = contentEl.createEl("p", { cls: "setting-item-description" });
    this.previewEl.style.marginTop = "6px";
    this._updatePreview("");

    this.inputEl.inputEl.addEventListener("input", () =>
      this._updatePreview(this.inputEl.getValue())
    );
    this.inputEl.inputEl.addEventListener("keydown", async (e) => {
      if (e.key === "Enter") await this.capture();
    });

    const btn = contentEl.createEl("button", { text: "Capture" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => this.capture());

    setTimeout(() => this.inputEl.inputEl.focus(), 50);
  }

  private _updatePreview(text: string) {
    if (!text.trim()) {
      this.previewEl.setText("Type something to see its type...");
      return;
    }
    const type = classify(text);
    this.previewEl.setText(`→ Will create a ${TYPE_LABELS[type]} note`);
  }

  async capture() {
    const text = this.inputEl.getValue().trim();
    if (!text) { new Notice("Nothing to capture."); return; }

    const root = this.plugin.settings.brainRoot;
    const type = classify(text);
    const id   = newBrainId();
    const path = resolveNotePath(root, type, text);
    const now  = nowIso();

    const existing = this.app.vault.getAbstractFileByPath(path);
    if (existing instanceof TFile) {
      const current = await this.app.vault.read(existing);
      await this.app.vault.modify(existing, current + buildAppendEntry(text));
      new Notice(`Appended to existing ${TYPE_LABELS[type]}: ${path}`);
      await this.app.workspace.getLeaf(false).openFile(existing);
    } else {
      const fm: NoteFrontmatter = {
        brain_id:   id,
        type,
        title:      text,
        status:     type === "task" ? "pending" : "active",
        source:     "obsidian",
        created_at: now,
        updated_at: now,
        tags:       [],
        sync_state: "unsynced",
      };
      const file = await ensureNote(this.app, path, buildNoteContent(fm, text));
      new Notice(`Created ${TYPE_LABELS[type]}: ${path}`);
      await this.app.workspace.getLeaf(false).openFile(file);
    }
    this.close();
  }

  onClose() { this.contentEl.empty(); }
}

// ---------------------------------------------------------------------------
// Next Best Thing Modal
// ---------------------------------------------------------------------------

class NextBestThingModal extends Modal {
  private primary: string;
  private explanation: string;
  private alternates: string[];
  private level: number;
  private notePath?: string;
  private plugin: BrainDockPlugin;

  constructor(
    app: App,
    plugin: BrainDockPlugin,
    primary: string,
    explanation: string,
    alternates: string[],
    level: number,
    notePath?: string
  ) {
    super(app);
    this.plugin      = plugin;
    this.primary     = primary;
    this.explanation = explanation;
    this.alternates  = alternates;
    this.level       = level;
    this.notePath    = notePath;
  }

  onOpen() {
    const { contentEl } = this;
    const LEVEL_LABELS = ["", "Capture", "Link", "Action", "Restructure", "Focus"];
    contentEl.createEl("h3", { text: `BrainDock: Next Best Thing (L${this.level} ${LEVEL_LABELS[this.level]})` });

    contentEl.createEl("p", { text: this.primary }).style.fontWeight = "bold";
    contentEl.createEl("p", {
      text: this.explanation,
      cls: "setting-item-description",
    });

    if (this.notePath) {
      const link = contentEl.createEl("p");
      const a = link.createEl("a", { text: `Open: ${this.notePath}` });
      a.style.cursor = "pointer";
      a.addEventListener("click", async () => {
        const file = this.app.vault.getAbstractFileByPath(this.notePath!);
        if (file instanceof TFile) {
          await this.app.workspace.getLeaf(false).openFile(file);
        }
        this.close();
      });
    }

    if (this.alternates.length) {
      contentEl.createEl("h4", { text: "Alternates" });
      const ul = contentEl.createEl("ul");
      for (const alt of this.alternates) {
        ul.createEl("li", { text: alt });
      }
    }

    const btn = contentEl.createEl("button", { text: "Dismiss" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => this.close());
  }

  onClose() { this.contentEl.empty(); }
}

// ---------------------------------------------------------------------------
// Ask My Brain Modal
// ---------------------------------------------------------------------------

class AskBrainModal extends Modal {
  private plugin: BrainDockPlugin;
  private inputEl!: HTMLInputElement;

  constructor(app: App, plugin: BrainDockPlugin) {
    super(app);
    this.plugin = plugin;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h3", { text: "BrainDock: Ask My Brain" });
    contentEl.createEl("p", {
      text: "Enter a question or topic to search your notes semantically.",
      cls: "setting-item-description",
    });

    this.inputEl = contentEl.createEl("input");
    this.inputEl.type = "text";
    this.inputEl.placeholder = "e.g. machine learning research, goal planning";
    this.inputEl.style.cssText = "width:100%;margin-top:8px;";

    const btn = contentEl.createEl("button", { text: "Search" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => this.search());
    this.inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") this.search();
    });

    setTimeout(() => this.inputEl.focus(), 50);
  }

  private async search() {
    const text = this.inputEl.value.trim();
    if (!text) { new Notice("Enter a search query."); return; }

    const result = await this.plugin.client.queryBrain(text, 5);
    if (!result) {
      new Notice("BrainDock: semantic query failed — is brain-core running?");
      return;
    }
    if (result.vector_store === "null") {
      new Notice(
        "BrainDock: vector store is disabled.\n" +
        "Set BRAINDOCK_VECTOR_STORE=true and run 'Reindex Brain' first."
      );
      return;
    }
    this.close();

    if (result.results.length === 0) {
      new Notice("BrainDock: no matches found. Try 'Reindex Brain' first.");
      return;
    }

    new SemanticResultsModal(this.app, text, result.results).open();
  }

  onClose() { this.contentEl.empty(); }
}

// ---------------------------------------------------------------------------
// Semantic Results Modal
// ---------------------------------------------------------------------------

class SemanticResultsModal extends Modal {
  constructor(
    app: App,
    private query: string,
    private results: Array<{ note_path: string; title: string; excerpt: string; score: number }>
  ) { super(app); }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h3", { text: `Results for: "${this.query}"` });
    for (const r of this.results) {
      const item = contentEl.createEl("div");
      item.style.cssText = "margin-bottom:12px;border-bottom:1px solid var(--background-modifier-border);padding-bottom:8px;";
      const link = item.createEl("a", { text: r.title || r.note_path });
      link.style.cssText = "font-weight:bold;cursor:pointer;display:block;";
      link.addEventListener("click", async () => {
        const file = this.app.vault.getAbstractFileByPath(r.note_path);
        if (file instanceof TFile) {
          await this.app.workspace.getLeaf(false).openFile(file);
        }
        this.close();
      });
      item.createEl("p", {
        text: `Score: ${(r.score * 100).toFixed(0)}% — ${r.excerpt}`,
        cls: "setting-item-description",
      }).style.margin = "2px 0 0";
    }
    const btn = contentEl.createEl("button", { text: "Close" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => this.close());
  }

  onClose() { this.contentEl.empty(); }
}

// ---------------------------------------------------------------------------
// Link Suggestions Modal
// ---------------------------------------------------------------------------

class LinkSuggestionsModal extends Modal {
  constructor(
    app: App,
    private suggestions: Array<{ from_path: string; to_title: string; reason: string; confidence: number }>
  ) { super(app); }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h3", { text: `BrainDock: Link Suggestions (${this.suggestions.length})` });
    contentEl.createEl("p", {
      text: "These notes may benefit from a wikilink. Add them manually where appropriate.",
      cls: "setting-item-description",
    });

    const top = this.suggestions.slice(0, 10);
    for (const s of top) {
      const item = contentEl.createEl("div");
      item.style.cssText = "margin-bottom:10px;border-bottom:1px solid var(--background-modifier-border);padding-bottom:6px;";
      const fromName = s.from_path.split("/").pop()?.replace(".md", "") ?? s.from_path;
      item.createEl("p", {
        text: `${fromName} → [[${s.to_title}]]`,
      }).style.fontWeight = "bold";
      item.createEl("p", {
        text: `${s.reason} (${(s.confidence * 100).toFixed(0)}% confidence)`,
        cls: "setting-item-description",
      }).style.margin = "2px 0 0";
    }

    const btn = contentEl.createEl("button", { text: "Dismiss" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => this.close());
  }

  onClose() { this.contentEl.empty(); }
}

class MissingLinksAnalysisModal extends Modal {
  constructor(
    app: App,
    private analysis: {
      unresolved_count: number;
      missing_notes: Array<{ title: string; reference_count: number }>;
      hub_candidates: Array<{ title: string; reference_count: number; exists: boolean }>;
      merge_candidates: Array<{ title_a: string; title_b: string; similarity: number }>;
      restructure_suggestions: string[];
    }
  ) { super(app); }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h3", { text: "BrainDock: Analyze Missing Links" });
    contentEl.createEl("p", {
      text: `${this.analysis.unresolved_count} unresolved link reference(s) found.`,
      cls: "setting-item-description",
    });

    const section = (title: string, items: string[]) => {
      contentEl.createEl("h4", { text: title });
      const ul = contentEl.createEl("ul");
      if (items.length === 0) {
        ul.createEl("li", { text: "None." });
        return;
      }
      for (const item of items.slice(0, 6)) {
        ul.createEl("li", { text: item });
      }
    };

    section(
      "Missing note candidates",
      this.analysis.missing_notes.map(m => `[[${m.title}]] referenced by ${m.reference_count} notes`)
    );
    section(
      "Hub candidates",
      this.analysis.hub_candidates.map(
        h => `${h.exists ? "Existing" : "Missing"} hub [[${h.title}]] (${h.reference_count} refs)`
      )
    );
    section(
      "Possible merges",
      this.analysis.merge_candidates.map(
        m => `${m.title_a} ↔ ${m.title_b} (${Math.round(m.similarity * 100)}%)`
      )
    );
    section("Suggested restructures", this.analysis.restructure_suggestions);

    const btn = contentEl.createEl("button", { text: "Dismiss" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => this.close());
  }

  onClose() { this.contentEl.empty(); }
}

class ImportResearchModal extends Modal {
  private plugin: BrainDockPlugin;
  private pathInput!: TextComponent;
  private sourceUrlInput!: TextComponent;
  private sourceLabelInput!: TextComponent;

  constructor(app: App, plugin: BrainDockPlugin) {
    super(app);
    this.plugin = plugin;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h3", { text: "BrainDock: Import Research Markdown" });
    contentEl.createEl("p", {
      text: "Import a local markdown export, normalize it, and move it into Brain/Research.",
      cls: "setting-item-description",
    });

    this.pathInput = new TextComponent(contentEl);
    this.pathInput.setPlaceholder("/absolute/path/to/export.md");
    this.pathInput.inputEl.style.cssText = "width:100%;margin-top:8px;";

    this.sourceUrlInput = new TextComponent(contentEl);
    this.sourceUrlInput.setPlaceholder("Optional source URL");
    this.sourceUrlInput.inputEl.style.cssText = "width:100%;margin-top:8px;";

    this.sourceLabelInput = new TextComponent(contentEl);
    this.sourceLabelInput.setPlaceholder("Optional source label, e.g. Perplexity export");
    this.sourceLabelInput.inputEl.style.cssText = "width:100%;margin-top:8px;";

    const btn = contentEl.createEl("button", { text: "Import" });
    btn.style.marginTop = "12px";
    btn.addEventListener("click", () => void this.submit());
  }

  private async submit() {
    const path = this.pathInput.getValue().trim();
    if (!path) {
      new Notice("Enter a markdown file path to import.");
      return;
    }
    await this.plugin.importResearchMarkdown(
      path,
      this.sourceUrlInput.getValue().trim() || undefined,
      this.sourceLabelInput.getValue().trim() || undefined
    );
    this.close();
  }

  onClose() { this.contentEl.empty(); }
}

// ---------------------------------------------------------------------------
// Plugin
// ---------------------------------------------------------------------------

export default class BrainDockPlugin extends Plugin {
  settings!: BrainDockSettings;
  client!: BrainCoreClient;

  async onload() {
    await this.loadSettings();
    this.client = new BrainCoreClient(this.settings.brainCoreUrl);
    this.addSettingTab(new BrainDockSettingTab(this.app, this));

    // ------------------------------------------------------------------
    // Quick Capture
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "quick-capture",
      name: "Quick Capture",
      callback: () => new QuickCaptureModal(this.app, this).open(),
    });

    // ------------------------------------------------------------------
    // Sync Reminders
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "sync-reminders",
      name: "Sync Reminders",
      callback: () => this.syncReminders(),
    });

    // ------------------------------------------------------------------
    // Review My Brain
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "review-my-brain",
      name: "Review My Brain",
      callback: () => this.reviewMyBrain(),
    });

    this.addCommand({
      id:   "run-daily-review",
      name: "Run Daily Review",
      callback: () => this.runDailyReview(),
    });

    this.addCommand({
      id:   "run-weekly-review",
      name: "Run Weekly Review",
      callback: () => this.runWeeklyReview(),
    });

    // ------------------------------------------------------------------
    // Generate Dashboards
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "generate-dashboards",
      name: "Generate Dashboards",
      callback: () => this.generateDashboards(),
    });

    // ------------------------------------------------------------------
    // What's My Next Best Thing?
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "next-best-thing",
      name: "What's My Next Best Thing?",
      callback: () => this.nextBestThing(),
    });

    // ------------------------------------------------------------------
    // Reindex Brain
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "reindex-brain",
      name: "Reindex Brain",
      callback: () => this.reindexBrain(),
    });

    // ------------------------------------------------------------------
    // Ask My Brain
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "ask-my-brain",
      name: "Ask My Brain",
      callback: () => new AskBrainModal(this.app, this).open(),
    });

    // ------------------------------------------------------------------
    // Suggest Links
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "suggest-links",
      name: "Suggest Links",
      callback: () => this.suggestLinks(),
    });

    this.addCommand({
      id:   "analyze-missing-links",
      name: "Analyze Missing Links",
      callback: () => this.analyzeMissingLinks(),
    });

    // ------------------------------------------------------------------
    // Promote Idea to Project
    // ------------------------------------------------------------------
    this.addCommand({
      id:   "promote-idea-to-project",
      name: "Promote Idea to Project",
      callback: () => this.promoteIdeaToProject(),
    });

    this.addCommand({
      id:   "import-research-markdown",
      name: "Import Research Markdown",
      callback: () => new ImportResearchModal(this.app, this).open(),
    });

    console.log("BrainDock loaded (Milestone 6: two-way sync + agentic AI).");
  }

  onunload() {
    console.log("BrainDock unloaded.");
  }

  async loadSettings() {
    this.settings = Object.assign({}, DEFAULT_SETTINGS, await this.loadData());
  }

  async saveSettings() {
    await this.saveData(this.settings);
    // Recreate client when URL changes
    this.client = new BrainCoreClient(this.settings.brainCoreUrl);
  }

  // -------------------------------------------------------------------------
  // Command implementations
  // -------------------------------------------------------------------------

  private async syncReminders(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice(
        "BrainDock: brain-core service is not running.\n" +
        "Start it with: cd services/brain-core && python -m brain_core.main"
      );
      return;
    }

    new Notice("BrainDock: building vault snapshot…");
    const root  = this.settings.brainRoot;
    const notes = await buildNoteSnapshots(this.app, root);

    // Fetch reminders from brain-core (mock or real Apple Reminders based on
    // BRAINDOCK_REMINDERS_MOCK env var on the service side)
    const remindersResp = await this.client.listReminders();
    const reminders = remindersResp?.reminders ?? [];

    const diff = await this.client.syncPlan(notes, reminders);
    if (!diff) {
      new Notice("BrainDock: sync failed — could not get plan from brain-core.");
      return;
    }

    // Apply reminder-side changes via the service (two-way sync)
    // syncApply calls create_reminder / update_reminder on the adapter
    // and returns note-side items for us to write.
    const applied = await this.client.syncApply(diff);

    // Determine which note items to create (prefer apply result, fall back to diff)
    const notesToCreate = applied?.notes_to_create ?? diff.to_create_in_notes;
    let created = 0;

    // Apply note-side changes: create notes for reminders that have none
    for (const item of notesToCreate) {
      const path = `${root}/Tasks/${item.title.slice(0, 80)}.md`;
      const now  = nowIso();
      const fm: NoteFrontmatter = {
        brain_id:    item.brain_id,
        type:        "task",
        title:       item.title,
        status:      "pending",
        source:      "reminders",
        created_at:  now,
        updated_at:  now,
        list_name:   item.list_name,
        reminder_id: item.reminder_id,
        due_at:      item.due_at,
        tags:        item.tags ?? [],
        sync_state:  "synced",
      };
      await ensureNote(this.app, path, buildNoteContent(fm, item.title));
      created++;
    }

    const remindersCreated = applied?.reminders_created ?? 0;
    const remindersUpdated = applied?.reminders_updated ?? 0;
    const applyErrors      = applied?.errors ?? [];
    const source           = remindersResp?.source ?? "none";

    let notice =
      `BrainDock Sync (reminders: ${source}):\n` +
      `  Notes created: ${created}\n` +
      `  Reminders created: ${remindersCreated}\n` +
      `  Reminders updated: ${remindersUpdated}`;
    if (applyErrors.length > 0) {
      notice += `\n  Errors: ${applyErrors.length} (see console)`;
      console.warn("BrainDock sync errors:", applyErrors);
    }
    new Notice(notice);
  }

  private async reviewMyBrain(): Promise<void> {
    const root  = this.settings.brainRoot;
    const today = todayDateString();
    const year  = yearString();
    const path  = `${root}/Reviews/${year}/${today} Review.md`;

    const online = await this.client.checkHealth();

    let content: string;
    if (online) {
      new Notice("BrainDock: scanning vault for review…");
      const notes         = await buildNoteSnapshots(this.app, root);
      const remindersResp = await this.client.listReminders();
      const reminders     = remindersResp?.reminders ?? [];

      // Fetch AI narrative in parallel with heuristic review
      const [reviewNote, aiReview] = await Promise.all([
        this.client.runReview(notes, reminders),
        this.client.aiReviewNarrative(notes, reminders),
      ]);

      if (reviewNote) {
        const id  = newBrainId();
        const now = nowIso();
        const fm  = [
          "---",
          `brain_id: ${id}`,
          `type: review`,
          `title: "${today} Brain Review"`,
          `status: pending`,
          `source: obsidian`,
          `created_at: ${now}`,
          `updated_at: ${now}`,
          `tags: []`,
          `sync_state: unsynced`,
          "---",
        ].join("\n");
        const aiSection = aiReview
          ? `\n## AI Analysis\n\n${aiReview.narrative}\n`
          : "";
        content = fm + "\n\n" + aiSection + reviewNote.content + "\n";
      } else {
        content = this._stubReviewContent(today);
      }
    } else {
      new Notice("BrainDock: brain-core offline — creating stub review note.");
      content = this._stubReviewContent(today);
    }

    const file = await ensureNote(this.app, path, content);
    await this.app.workspace.getLeaf(false).openFile(file);
    new Notice(`Review note: ${path}`);
  }

  private async runDailyReview(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }

    new Notice("BrainDock: generating daily review…");
    const { notes, reminders } = await this.getBrainState();

    // Run heuristic daily review + AI narrative in parallel
    const [result, aiReview] = await Promise.all([
      this.client.runDailyReview(
        notes,
        reminders,
        this.settings.brainRoot,
        todayDateString()
      ),
      this.client.aiReviewNarrative(notes, reminders, "daily review"),
    ]);

    if (!result) {
      new Notice("BrainDock: daily review failed.");
      return;
    }

    // Inject AI narrative block after the first h1 heading if available
    let finalContent = result.content;
    if (aiReview) {
      const h1End = finalContent.indexOf("\n", finalContent.indexOf("# "));
      const aiBlock = `\n\n> **AI Analysis:** ${aiReview.narrative}\n`;
      finalContent = h1End !== -1
        ? finalContent.slice(0, h1End + 1) + aiBlock + finalContent.slice(h1End + 1)
        : finalContent + aiBlock;
    }

    const file = await writeManagedReviewLikeNote(
      this.app,
      result.note_path,
      finalContent,
      result.frontmatter_fields
    );
    await this.app.workspace.getLeaf(false).openFile(file);
    new Notice(`BrainDock: daily review updated at ${result.note_path}`);
  }

  private async runWeeklyReview(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }

    new Notice("BrainDock: generating weekly review and synthesis…");
    const { notes, reminders } = await this.getBrainState();

    // Run weekly review + AI synthesis narrative in parallel.
    // AI is most valuable here: synthesising a full week of activity into
    // a coherent narrative that the heuristic engine cannot match.
    const [result, aiSynthesis] = await Promise.all([
      this.client.runWeeklyReview(
        notes,
        reminders,
        this.settings.brainRoot,
        todayDateString()
      ),
      this.client.aiReviewNarrative(notes, reminders, "weekly synthesis"),
    ]);

    if (!result) {
      new Notice("BrainDock: weekly review failed.");
      return;
    }

    // Prepend AI narrative to synthesis note if available
    let synthesisContent = result.synthesis_content;
    if (aiSynthesis) {
      synthesisContent =
        `> **AI Synthesis:** ${aiSynthesis.narrative}\n\n` + synthesisContent;
    }

    const reviewFile = await writeManagedReviewLikeNote(
      this.app,
      result.review_path,
      result.review_content,
      result.review_frontmatter_fields
    );
    await writeManagedReviewLikeNote(
      this.app,
      result.synthesis_path,
      synthesisContent,
      result.synthesis_frontmatter_fields
    );
    await this.app.workspace.getLeaf(false).openFile(reviewFile);
    new Notice(`BrainDock: weekly review updated at ${result.review_path}`);
  }

  private async generateDashboards(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice(
        "BrainDock: brain-core service is not running. " +
        "Start it to generate dashboards."
      );
      return;
    }

    new Notice("BrainDock: generating dashboards…");
    const root          = this.settings.brainRoot;
    const notes         = await buildNoteSnapshots(this.app, root);
    const remindersResp = await this.client.listReminders();
    const reminders     = remindersResp?.reminders ?? [];
    const result        = await this.client.generateDashboards(notes, reminders);

    if (!result) {
      new Notice("BrainDock: dashboard generation failed.");
      return;
    }

    const dashboardsRoot = `${root}/Dashboards`;
    let count = 0;
    for (const [filename, markdown] of Object.entries(result.dashboards)) {
      const filePath = `${dashboardsRoot}/${filename}`;
      await writeManagedNote(this.app, filePath, markdown);
      count++;
    }
    new Notice(`BrainDock: ${count} dashboards updated in ${dashboardsRoot}/`);
  }

  private async nextBestThing(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice(
        "BrainDock: brain-core service is not running. " +
        "Start it for next-engine suggestions."
      );
      return;
    }

    new Notice("BrainDock: computing next suggestion…");
    const root          = this.settings.brainRoot;
    const notes         = await buildNoteSnapshots(this.app, root);
    const remindersResp = await this.client.listReminders();
    const reminders     = remindersResp?.reminders ?? [];
    const activeFile    = this.app.workspace.getActiveFile();

    const suggestion = await this.client.suggestNext(
      notes,
      reminders,
      activeFile?.path
    );

    if (!suggestion) {
      new Notice("BrainDock: could not get suggestion from brain-core.");
      return;
    }

    new NextBestThingModal(
      this.app,
      this,
      suggestion.primary,
      suggestion.explanation,
      suggestion.alternates,
      suggestion.level,
      suggestion.note_path
    ).open();
  }

  private async reindexBrain(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }
    new Notice("BrainDock: indexing vault for semantic search…");
    const notes  = await buildNoteSnapshots(this.app, this.settings.brainRoot);
    const result = await this.client.reindex(notes);
    if (!result) {
      new Notice("BrainDock: reindex failed.");
      return;
    }
    if (result.vector_store === "null") {
      new Notice(
        "BrainDock: vector store is disabled.\n" +
        "Set BRAINDOCK_VECTOR_STORE=true in the service .env to enable semantic search."
      );
    } else {
      new Notice(`BrainDock: indexed ${result.indexed_count} notes into ${result.vector_store}.`);
    }
  }

  private async suggestLinks(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }
    new Notice("BrainDock: analysing vault for link suggestions…");
    const notes  = await buildNoteSnapshots(this.app, this.settings.brainRoot);
    const result = await this.client.suggestLinks(notes);
    if (!result) {
      new Notice("BrainDock: suggest links failed.");
      return;
    }
    if (result.suggestions.length === 0) {
      new Notice("BrainDock: no link suggestions — vault looks well-connected.");
      return;
    }
    new LinkSuggestionsModal(this.app, result.suggestions).open();
  }

  private async analyzeMissingLinks(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }

    new Notice("BrainDock: analysing unresolved links…");
    const notes = await buildNoteSnapshots(this.app, this.settings.brainRoot);
    const result = await this.client.analyzeMissingLinks(notes);
    if (!result) {
      new Notice("BrainDock: missing-link analysis failed.");
      return;
    }
    new MissingLinksAnalysisModal(this.app, result).open();
  }

  private async promoteIdeaToProject(): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }
    const activeFile = this.app.workspace.getActiveFile();
    if (!activeFile) {
      new Notice("BrainDock: open an Idea note to promote it.");
      return;
    }
    const root = this.settings.brainRoot;
    const notes = await buildNoteSnapshots(this.app, root);
    const note  = notes.find(n => n.note_path === activeFile.path);
    if (!note) {
      new Notice("BrainDock: active note is not inside the Brain folder.");
      return;
    }
    const result = await this.client.promoteIdea(note as never);
    if (!result) {
      new Notice("BrainDock: promotion request failed.");
      return;
    }
    if (!result.success) {
      new Notice(`BrainDock: cannot promote — ${result.error}`);
      return;
    }
    // Write updated frontmatter back into the note
    const fm = result.updated_frontmatter as Record<string, unknown>;
    const fmLines = Object.entries(fm)
      .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
      .join("\n");
    const current = await this.app.vault.read(activeFile);
    // Replace frontmatter block
    const closeIdx = current.indexOf("\n---", 3);
    const newContent = closeIdx !== -1
      ? `---\n${fmLines}\n---` + current.slice(closeIdx + 4)
      : `---\n${fmLines}\n---\n\n` + current;
    await this.app.vault.modify(activeFile, newContent);
    new Notice(`BrainDock: '${activeFile.name}' promoted to Project!`);
  }

  async importResearchMarkdown(
    sourcePath: string,
    sourceUrl?: string,
    sourceLabel?: string
  ): Promise<void> {
    const online = await this.client.checkHealth();
    if (!online) {
      new Notice("BrainDock: brain-core service is not running.");
      return;
    }

    let rawContent: string;
    try {
      rawContent = await readFile(sourcePath, "utf8");
    } catch {
      new Notice(`BrainDock: could not read ${sourcePath}`);
      return;
    }

    new Notice("BrainDock: importing research markdown…");
    const notes = await buildNoteSnapshots(this.app, this.settings.brainRoot);
    const result = await this.client.importResearchMarkdown(
      rawContent,
      notes,
      this.settings.brainRoot,
      sourceUrl,
      sourceLabel
    );
    if (!result) {
      new Notice("BrainDock: research import failed.");
      return;
    }

    const file = await ensureNote(this.app, result.note_path, result.normalized_content);
    await this.app.vault.modify(file, result.normalized_content);
    await this.app.workspace.getLeaf(false).openFile(file);
    new Notice(
      `BrainDock: imported '${result.title}' into ${result.note_path}` +
      (result.suggested_links.length ? ` with ${result.suggested_links.length} suggested link(s).` : ".")
    );
  }

  // -------------------------------------------------------------------------
  // Private helpers
  // -------------------------------------------------------------------------

  private _stubReviewContent(today: string): string {
    const id  = newBrainId();
    const now = nowIso();
    return [
      "---",
      `brain_id: ${id}`,
      `type: review`,
      `title: "${today} Brain Review"`,
      `status: pending`,
      `source: obsidian`,
      `created_at: ${now}`,
      `updated_at: ${now}`,
      `tags: []`,
      `sync_state: unsynced`,
      "---",
      "",
      `# Brain Review – ${today}`,
      "",
      "> brain-core was offline when this review was created.",
      "> Start the service and re-run 'Review My Brain' to get full analysis.",
      "",
      "## Open loops",
      "- [ ] Review items in Brain/Inbox",
      "",
      "## Suggestions",
      "_Start brain-core for full suggestions._",
      "",
    ].join("\n");
  }

  private async getBrainState() {
    const notes = await buildNoteSnapshots(this.app, this.settings.brainRoot);
    const remindersResp = await this.client.listReminders();
    const reminders = remindersResp?.reminders ?? [];
    return { notes, reminders };
  }
}

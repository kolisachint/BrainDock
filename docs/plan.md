---
name: braindock-foundation-and-milestones
overview: Milestone-based implementation plan for BrainDock with an Obsidian plugin front-end, a local Python brain-core service, two-way Apple Reminders sync, and review/next engines, starting from the simplest viable MVP.
todos:
  - id: m0-scaffold
    content: Set up repo scaffold with monorepo structure, empty plugin, brain-core, and shared-models packages, and create docs/plan.md from the approved plan.
    status: pending
  - id: m1-plugin-skeleton
    content: Implement Obsidian plugin skeleton with commands, vault integration, and basic Brain folder operations, without external services.
    status: pending
  - id: m2-brain-core-skeleton
    content: Create Python brain-core service with FastAPI endpoints and shared model definitions, wired to the plugin client with stub logic.
    status: pending
  - id: m3-reminders-sync-mvp
    content: Build minimal two-way Apple Reminders sync through Python, syncing only Goals, Bucket List, and Everyday with Obsidian notes.
    status: pending
  - id: m4-review-engine
    content: Implement review engine to generate Obsidian review notes and restructure suggestions based on vault and reminders state.
    status: pending
  - id: m5-next-engine
    content: Implement 5-level next engine with scoring logic and Obsidian UI for next suggestions.
    status: pending
  - id: m6-hardening
    content: Polish local-first behavior, error handling, and documentation for daily use and distribution.
    status: pending
isProject: false
---

## BrainDock Implementation Plan

### High-level architecture

BrainDock will be built as a **local-first dual-runtime system**:

- **Obsidian plugin (`apps/obsidian-plugin`)**: TypeScript UI and vault integration for capture, dashboards, commands, and showing review/next suggestions.
- **Python brain-core service (`services/brain-core`)**: Local HTTP API for parsing, sync orchestration, ranking, and review/next engines.
- **Shared models package (`packages/shared-models`)**: Language-agnostic JSON schemas/interfaces for the canonical objects (`Idea`, `Research`, `Project`, `Task`, `Review`, `Dashboard`) and sync payloads.
- **Apple Reminders bridge**: A thin, local bridge process accessed from Python (preferred) or directly from TS for CRUD on reminders while preserving `Goals`, `Bucket List`, and `Everyday`.

Obsidian remains the **knowledge layer** (Markdown vault), Apple Reminders remains the **operational scheduling layer**, and BrainDock coordinates them.

```mermaid
flowchart LR
  user[User]
  obsidianPlugin[ObsidianPlugin]
  brainCore[BrainCoreService]
  vault[ObsidianVault]
  reminders[AppleReminders]
  vectorStore[LocalVectorStore]

  user --> obsidianPlugin
  obsidianPlugin --> vault
  obsidianPlugin <--> brainCore
  brainCore --> vault
  brainCore --> vectorStore
  brainCore <--> reminders
```



### Recommended repo scaffold

At the end of Milestone 0, the repo will be structured as:

```text
apps/
  obsidian-plugin/
services/
  brain-core/
packages/
  shared-models/
templates/
  sample-vault/
    Brain/
      Inbox/
      Ideas/
      Research/
      Projects/
      Tasks/
      Daily/
      Reviews/
      Dashboards/
.docs/
  PRD.md
  plan.md   <— this document (to be created from this plan)
```

---

### Cross-cutting interfaces: TS ↔ Python

**Canonical JSON models (defined in `packages/shared-models`)**

- `**BrainItem`** (base for objects):
  - `brain_id: string`
  - `type: "idea" | "research" | "project" | "task" | "review" | "dashboard"`
  - `title: string`
  - `status: "pending" | "active" | "done" | "stale"` (extensible)
  - `source: "reminders" | "obsidian" | "ai_capture"`
  - `list_name?: "Goals" | "Bucket List" | "Everyday" | string` (string but validated to those three for reminders)
  - `note_path?: string`
  - `reminder_id?: string`
  - `due_at?: string` (ISO datetime)
  - `tags?: string[]`
  - `links?: string[]`
  - `last_touched?: string`
  - `sync_state?: "unsynced" | "synced" | "conflict"`.
- **Sync payloads**:
  - `ReminderSnapshot { id, list_name, title, notes, due_at, completed_at, brain_id?, note_path? }`
  - `NoteSnapshot { brain_id?, note_path, frontmatter, content, links }`
  - `SyncDiff { toCreateInReminders[], toUpdateInReminders[], toCreateInNotes[], toUpdateInNotes[] }`.

These will be defined as **TypeScript types** in `packages/shared-models/src/index.ts` and **mirrored as Pydantic models** in `services/brain-core/brain_core/schemas.py`.

**TS → Python transport layer**

- **Protocol**: Local HTTP JSON API (simplest, debuggable, language-agnostic).
- **Python server**: FastAPI (or Flask as a fallback) running on `http://127.0.0.1:8765`.
- **TS client**: `apps/obsidian-plugin/src/api/brainCoreClient.ts` using `fetch`.

**Core endpoints (initial surface)**

- `POST /v1/health` – health check, returns version, status.
- `POST /v1/sync/plan` – input: `ReminderSnapshot[]` and `NoteSnapshot[]`; output: `SyncDiff` to be applied by plugin and/or Python side.
- `POST /v1/review/run` – input: current snapshots, optional config; output: `ReviewNote { note_content, suggestions[] }`.
- `POST /v1/next/suggest` – input: current state and context; output: `NextSuggestion { level, primary, alternates[] }`.

The **Obsidian plugin never writes outside the vault**, and the Python service never touches user accounts directly beyond local Reminders access.

---

### Milestone 0: Repo scaffold & plan

**Goal**: Create a minimal but opinionated monorepo skeleton and documentation, without implementing domain logic.

**Files to create**

- Root:
  - `README.md` – high-level overview and quickstart.
  - `.gitignore` – Node, Python, Obsidian plugin artifacts.
  - `package.json` – workspace config (pnpm or npm) for TS pieces.
  - `pnpm-workspace.yaml` (or `npm` workspaces alternative).
- `docs/plan.md` – materialized version of this plan.
- `apps/obsidian-plugin/`:
  - `package.json` – plugin-specific scripts (`build`, `dev`, `test`).
  - `tsconfig.json` – TS config targeting Obsidian environments.
  - `src/main.ts` – plugin entry with `BrainDockPlugin` stub.
  - `src/settings.ts` – settings tab stub (`BrainDockSettings`).
- `services/brain-core/`:
  - `pyproject.toml` – Python project config (e.g., `uv`/`poetry` + FastAPI + uvicorn + pydantic + chromadb).
  - `brain_core/__init__.py` – package marker.
- `packages/shared-models/`:
  - `package.json` – shared TS package.
  - `tsconfig.json`.
  - `src/index.ts` – shared TS types.
- `templates/sample-vault/Brain/` – directory skeleton matching PRD vault structure.

**Dependencies**

- Root: `pnpm` or `npm`.
- Obsidian plugin: `typescript`, `obsidian` types, `esbuild`/`rollup` for bundling.
- Python: `fastapi`, `uvicorn`, `pydantic`, `chromadb` (for future), `python-dotenv`.

**MVP orientation**

- Only stub interfaces; **no real sync or vector search** yet.
- Ensure everything builds and tests run (even if tests are trivial).

**Risks & unknowns**

- Choice of monorepo tooling (pnpm vs npm vs yarn) – can be swapped later, but decide early.
- Obsidian plugin build tooling (Rollup vs esbuild) – affecting later features.

**Test strategy**

- Root-level `pnpm lint` and `pnpm test` that simply confirm TS compilation and Python environment setup.

**Commands after Milestone 0**

- `pnpm install` (or `npm install`) at repo root.
- `pnpm -C apps/obsidian-plugin run build`.
- `cd services/brain-core && uv run pytest` (or `poetry run pytest`, placeholder empty test suite).

---

### Milestone 1: Obsidian plugin skeleton (MVP UI + local vault ops)

**Goal**: A working BrainDock Obsidian plugin that can be loaded, read/write notes in the `Brain/` structure, and expose basic commands – **without** talking to Apple Reminders or Python yet.

**Files to create/extend**

- `apps/obsidian-plugin/`:
  - `manifest.json` – Obsidian plugin metadata.
  - `src/main.ts` – implement `BrainDockPlugin` extending Obsidian `Plugin` with:
    - Commands:
      - `BrainDock: Quick Capture` (captures a line into `Brain/Inbox/...`).
      - `BrainDock: Review My Brain` (creates a stub review note in `Brain/Reviews/`).
      - `BrainDock: What’s My Next Best Thing?` (calls stub logic for now).
    - Vault integration using `Vault` and `MetadataCache`.
  - `src/settings.ts` – settings for:
    - Path to `Brain` root folder.
    - Optional Python brain-core base URL (`http://127.0.0.1:8765`).
  - `src/models/brainItem.ts` – TS version of `BrainItem` type, importing shared models once wired.
  - `src/obsidian/vaultAdapter.ts` – helper for reading/writing YAML frontmatter and body.
  - `src/ui/nextPanel.ts` – minimal UI panel/Modal placeholder for “Next best thing” suggestions.

**Dependencies**

- Obsidian `obsidian` typing package.
- `js-yaml` or similar for frontmatter, or use Obsidian `parseFrontMatter` helpers.

**Interfaces with Python**

- None yet – only a configurable **base URL** setting and a stub client.
  - `src/api/brainCoreClient.ts` – returns mocked responses for `/v1/health`, `/v1/next/suggest`.

**MVP orientation**

- All commands operate **purely on local Markdown** within vault.
- Simple `Quick Capture` writes `Inbox/Capture-YYYYMMDD.md` with frontmatter similar to PRD.

**Risks & unknowns**

- Obsidian mobile behavior for path handling.
- User’s existing vault layouts may not match `Brain/`; plugin must allow configurable root but PRD structure remains the default.

**Test strategy**

- TS unit tests for `vaultAdapter` (using in-memory mocks or Obsidian type stubs).
- Manual plugin loading in a test vault.

**Commands after Milestone 1**

- `pnpm -C apps/obsidian-plugin run build`.
- Load plugin in Obsidian dev vault and verify:
  - `Quick Capture` creates a note in `Brain/Inbox/`.
  - `Review My Brain` creates a dated note in `Brain/Reviews/`.

---

### Milestone 2: Python brain-core skeleton

**Goal**: A local Python service exposing the core HTTP endpoints and shared models, but only performing minimal logic (e.g., echoing, simple scoring, no real sync yet).

**Files to create/extend**

- `services/brain-core/`:
  - `pyproject.toml` – add `fastapi`, `uvicorn`, `pydantic`, `chromadb`.
  - `brain_core/schemas.py` – Pydantic models mirroring `BrainItem`, `ReminderSnapshot`, `NoteSnapshot`, `SyncDiff`, `ReviewNote`, `NextSuggestion`.
  - `brain_core/api.py` – FastAPI app with routes:
    - `POST /v1/health`.
    - `POST /v1/sync/plan` (stub: returns empty diff).
    - `POST /v1/review/run` (stub: returns a placeholder review note string).
    - `POST /v1/next/suggest` (stub: returns a hard-coded suggestion).
  - `brain_core/main.py` – entrypoint running `uvicorn`.
  - `tests/test_health.py` – simple API test.
- `packages/shared-models/src/index.ts` – fill in actual TS interfaces matching `schemas.py`.

**Dependencies**

- Python: `fastapi`, `uvicorn[standard]`, `pydantic`, `pytest`, `chromadb` (unused but installed for later).
- TS: `zod` (optional) for runtime validation if desired.

**Interfaces with TS**

- Implement `apps/obsidian-plugin/src/api/brainCoreClient.ts` to:
  - Send `health` request to `http://127.0.0.1:8765/v1/health`.
  - Use `NextSuggestion` endpoint when the Python service is reachable; otherwise, fallback to a local stub.

**MVP orientation**

- No database or persistence beyond in-memory.
- Vector store integration stubbed; implement later once core flows stabilize.

**Risks & unknowns**

- How users will start/stop the Python service (manual, helper script, or plugin shell call). For MVP, assume **manual start with clear docs**.
- Security of local HTTP server – bound to `localhost` only.

**Test strategy**

- Python `pytest` for API endpoints (using FastAPI test client).
- TS integration test (mock fetch) to validate client contracts.

**Commands after Milestone 2**

- `cd services/brain-core && uv run uvicorn brain_core.api:app --reload` (or similar).
- `pnpm -C apps/obsidian-plugin run build` then test `BrainDock: What’s My Next Best Thing?` hitting local service.

---

### Milestone 3: Two-way Apple Reminders sync interface (MVP)

**Goal**: Establish a minimal, constrained two-way sync between Apple Reminders and Obsidian, while **strictly preserving** `Goals`, `Bucket List`, and `Everyday` lists and remaining local-first.

**Files to create/extend**

- `services/brain-core/`:
  - `brain_core/reminders/client.py` – abstraction over Apple Reminders:
    - For MVP, this may wrap an existing bridge (e.g., `apple-reminders-mcp` binary or AppleScript helper) via subprocess calls.
    - Methods: `list_reminders(list_names)`, `create_reminder(...)`, `update_reminder(...)`, `complete_reminder(...)`.
  - `brain_core/sync/engine.py` – logic that:
    - Takes `ReminderSnapshot[]` and `NoteSnapshot[]`.
    - Computes `SyncDiff` respecting:
      - `Goals`, `Bucket List`, `Everyday` stay intact (no list renames or merges).
      - No new top-level lists created.
  - Extend `brain_core/api.py` `POST /v1/sync/plan` to call `sync.engine`.
- `apps/obsidian-plugin/`:
  - `src/obsidian/snapshot.ts` – build `NoteSnapshot[]` from vault using `MetadataCache`.
  - `src/commands/syncReminders.ts` – implement `BrainDock: Sync Reminders` command:
    - Calls `/v1/sync/plan`.
    - Applies `SyncDiff` for note-side operations.
  - `src/commands/createFromReminder.ts` – optional helper to pull a single reminder into a note.

**Dependencies**

- Local Reminders bridge tool (TBD):
  - For MVP, may be a CLI script or a small Python/macos-specific helper invoked via `subprocess`.
  - The exact dependency (e.g., `apple-reminders-mcp`) is a **risk** and will likely require experimentation.

**Interfaces with TS**

- TS does **not** talk to Reminders directly; it calls Python sync endpoints.
- Python sync endpoint returns:
  - `SyncDiff.toCreateInNotes[]` – the plugin creates or updates notes accordingly.
  - `SyncDiff.toCreateInReminders[]` – Python directly manipulates Reminders via `client.py`.

**MVP orientation**

- Start with **read-only import** from the three lists into Obsidian, then gradually enable note→reminder updates.
- Limit scope: only tasks in `Goals`, `Bucket List`, `Everyday` with simple titles and optional due dates.

**Risks & unknowns**

- macOS APIs and permission model for accessing Reminders from Python.
- Stability of third-party bridge libraries; fallback may be custom AppleScript or Swift helper.

**Test strategy**

- Python unit tests for `sync.engine` with in-memory mock reminders and notes.
- Integration test on a development Mac profile (manual):
  - Create a reminder in `Goals`, run sync, see Obsidian note appear.
  - Edit note, rerun sync, confirm reminder updated.

**Commands after Milestone 3**

- Start Python service.
- In Obsidian dev vault, run:
  - `BrainDock: Sync Reminders` and verify bi-directional behavior for a few sample items.

---

### Milestone 4: Review engine

**Goal**: Implement a review engine that inspects vault + reminders and generates structured review notes and restructure suggestions **without automatically mutating structure** (approve-first by default).

**Files to create/extend**

- `services/brain-core/`:
  - `brain_core/review/engine.py` – core logic performing:
    - Detection of vague reminders (short titles, missing context, no linked note).
    - Duplicated ideas or tasks based on string similarity and tags.
    - Stale projects (`last_touched` older than a threshold).
    - Missing dashboards or missing-link edges.
  - `brain_core/review/templates.py` – functions that render a `ReviewNote` markdown string.
  - Extend `/v1/review/run` to:
    - Accept `NoteSnapshot[]` and `ReminderSnapshot[]`.
    - Return a `ReviewNote { title, content, suggestions[] }`.
- `apps/obsidian-plugin/`:
  - `src/commands/reviewMyBrain.ts` – call `/v1/review/run`, then create a note under `Brain/Reviews/YYYY/YYYY-MM-DD Review.md`.
  - `src/ui/reviewSuggestions.ts` – optional panel to show suggestions with quick links.

**Dependencies**

- Python: `scikit-learn` or lightweight `rapidfuzz` for string similarity (optional; can start with plain heuristics).
- ChromaDB (if used) for semantic similarity across notes for more advanced de-duping (future, not needed for MVP).

**Interfaces with TS**

- TS only passes snapshots and writes the final review note to the vault.

**MVP orientation**

- Use simple heuristics (length, tag overlap, due date, recency) before introducing embeddings.
- No automatic restructure; only **suggestions** that the user can act on.

**Risks & unknowns**

- How noisy suggestions feel in practice; need tuning.

**Test strategy**

- Python unit tests with small fixture graphs of `NoteSnapshot[]`/`ReminderSnapshot[]` to ensure expected suggestions.
- Manual test: run review on small sample vault and validate suggestions are meaningful.

**Commands after Milestone 4**

- `uv run pytest` in `services/brain-core` to validate review tests.
- In Obsidian, run `BrainDock: Review My Brain` and inspect generated review note.

---

### Milestone 5: 5-level next engine

**Goal**: Implement the full 5-level “find next thing” engine using the scoring model from the PRD and surface it in Obsidian UI.

**Files to create/extend**

- `services/brain-core/`:
  - `brain_core/next/engine.py` – implement the five levels:
    - `capture_next` – find missing properties, orphaned ideas, empty sections.
    - `link_next` – suggest missing links between related items.
    - `action_next` – suggest reminders to create/clarify/complete.
    - `restructure_next` – suggest merges/splits/renames **without touching `Goals`, `Bucket List`, `Everyday`**.
    - `focus_next` – choose highest-leverage next item using the scoring formula.
  - `brain_core/next/scoring.py` – encapsulate
  score = 0.22I + 0.18U + 0.14R + 0.14F + 0.12D + 0.10M + 0.10S
  - with clear mapping from domain features to `I, U, R, F, D, M, S`.
  - Wire `engine.py` into `/v1/next/suggest`.
- `apps/obsidian-plugin/`:
  - `src/commands/nextBestThing.ts` – call `/v1/next/suggest` and display:
    - Primary suggestion.
    - Up to two alternates.
  - `src/ui/nextPanel.ts` – render suggestions with context and direct links to notes or commands.

**Dependencies**

- Python: possibly `numpy` for vector math (optional; pure Python may suffice initially).

**Interfaces with TS**

- TS sends:
  - Current cursor context (optional): active note path, selection, recent notes.
  - Aggregated state summaries from `NoteSnapshot[]`/`ReminderSnapshot[]` if cached.
- Python returns `NextSuggestion` with `level: 1..5` and `explanation` so UI can label the suggestion.

**MVP orientation**

- Start with **deterministic scoring rules** and only a few signals per metric.
- Keep the UI simple: a modal with 1–3 suggestions and buttons to “Open note”, “Create reminder”, or “Mark done”.

**Risks & unknowns**

- Choosing good defaults for scoring weights/mappings.
- Avoiding analysis paralysis: too many suggestions vs. one clear recommendation.

**Test strategy**

- Python unit tests for scoring functions.
- Scenario tests that confirm the correct suggestion is chosen given contrived data.

**Commands after Milestone 5**

- `uv run pytest` in `services/brain-core` focused on `next/` tests.
- In Obsidian, run `BrainDock: What’s My Next Best Thing?` and verify it returns meaningful output across all 5 levels.

---

### Milestone 6: Hardening, local-first polish, and distribution

**Goal**: Tighten local-first guarantees, improve error handling, and prepare for daily-driver usage.

**Key tasks**

- **Local-first & privacy**:
  - Ensure no external network calls in default mode (only local HTTP between plugin and Python service).
  - Make any optional AI enrichment explicitly opt-in and configurable.
- **Failure modes**:
  - Graceful degradation when Python service or Reminders bridge is offline.
  - Clear status indicator in UI when sync/review/next features are limited.
- **Docs & onboarding**:
  - Expand `README.md` with:
    - Install steps for plugin.
    - Starting/stopping Python service.
    - Setting up `Brain` folder and Apple Reminders lists.
  - Add `CONTRIBUTING.md` and `docs/architecture.md` summarizing Obsidian–Python–Reminders topology.

**Files to create/extend**

- `docs/architecture.md` – architecture diagram and explanation.
- `apps/obsidian-plugin/src/ui/statusBar.ts` – small status indicator for sync/service state.
- Additional tests for error conditions and permission denials.

**Risks & unknowns**

- Plugin distribution (private vs public Obsidian community plugin) and its constraints.

**Test strategy**

- End-to-end manual testing on a real vault with real Reminders.
- Basic load testing of `next` and `review` on a larger sample vault.

**Commands after Milestone 6**

- Full check: `pnpm lint && pnpm test` plus `uv run pytest`.
- Build plugin bundle for distribution.

---

### Summary of MVP scope

The **MVP** should aim to complete **Milestones 0–3** with **simplified versions** of Milestones 4 and 5:

- Obsidian plugin can:
  - Capture into `Brain/Inbox/`.
  - Generate simple review notes.
  - Sync a subset of reminders from `Goals`, `Bucket List`, `Everyday` into Obsidian and back.
- Python brain-core:
  - Provides health, sync, basic review, and a minimal `next` suggestion endpoint.
- No people-profile notes, no new top-level reminder taxonomies, and strict preservation of the three lists.

Once you approve this plan, the next step will be to **materialize it into `docs/plan.md`** and start Milestone 0 implementation.
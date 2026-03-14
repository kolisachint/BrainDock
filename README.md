# BrainDock

A **local-first second-brain assistant** that connects [Obsidian](https://obsidian.md) and Apple Reminders.

BrainDock captures ideas, research, projects, and tasks from either side, keeps them in two-way sync, enriches them with AI, and continuously surfaces the next best action using a 5-level context engine.

> **Current status:** Full two-way Apple Reminders sync, daily/weekly review synthesis, AI-enriched review narratives (opt-in), semantic search, link analysis, research import, and a 5-level next-focus engine. 246 tests passing.

---

## Repo structure

```
apps/
  obsidian-plugin/       TypeScript Obsidian plugin (capture, reviews, next, research import)
services/
  brain-core/            Python FastAPI service (sync, reviews, synthesis, next engines)
packages/
  shared-models/         Shared TypeScript types + JSON schemas
templates/               Markdown templates for each object type
sample-vault/            Realistic sample Obsidian vault for testing
docs/
  PRD.md                 Product requirements
  plan.md                Milestone-by-milestone implementation plan
```

---

## Vault structure (managed by plugin)

```
Brain/
  Inbox/       Quick captures land here
  Ideas/       Raw insights and hypotheses
  Research/    Collected findings and open questions
  Projects/    Active work with tasks and linked context
  Tasks/       Standalone task notes
  Daily/       Daily notes
  Reviews/     Periodic brain review notes
  Dashboards/  Auto-generated summary dashboards
```

---

## Setup

### 1. Prerequisites

| Tool | Version |
|------|---------|
| Node.js | ≥ 20 |
| pnpm | ≥ 9 |
| Python | ≥ 3.11 |
| [uv](https://docs.astral.sh/uv/) | latest |

### 2. Install JavaScript dependencies

```bash
pnpm install
```

### 3. Build the Obsidian plugin

```bash
pnpm -C apps/obsidian-plugin run build
```

This outputs `apps/obsidian-plugin/main.js`.

### 4. Load the plugin in Obsidian

1. Create a test vault (or use the provided `sample-vault/`).
2. In Obsidian → Settings → Community plugins → turn off **Safe mode**.
3. Click **Load unpacked plugin** and point it at `apps/obsidian-plugin/`.
4. Enable **BrainDock** in the plugin list.

### 5. Set up the Python brain-core service

```bash
cd services/brain-core
uv sync --extra dev
```

Copy the example environment file and edit as needed:

```bash
cp .env.example .env
# Set BRAINDOCK_VAULT_ROOT to your Obsidian vault's absolute path
```

For the included sample vault:

```bash
cat > services/brain-core/.env <<'EOF'
BRAINDOCK_HOST=127.0.0.1
BRAINDOCK_PORT=8765
BRAINDOCK_VAULT_ROOT=/absolute/path/to/BrainDock/sample-vault
BRAINDOCK_BRAIN_ROOT=Brain
BRAINDOCK_VECTOR_STORE=false
BRAINDOCK_AI_ENABLED=false
EOF
```

Start the service:

```bash
uv run python -m brain_core.main
# Listening on http://127.0.0.1:8765
```

### 6. Run Python tests

```bash
cd services/brain-core
uv run pytest
```

---

## Available commands (in Obsidian)

| Command | AI? | Description |
|---------|-----|-------------|
| `BrainDock: Quick Capture` | — | Classify and capture a thought into the right vault folder |
| `BrainDock: Sync Reminders` | — | Two-way sync: creates notes from reminders, pushes tasks to Apple Reminders |
| `BrainDock: Review My Brain` | ✦ | Heuristic review note + AI narrative paragraph |
| `BrainDock: Run Daily Review` | ✦ | Idempotent daily review note + AI analysis callout |
| `BrainDock: Run Weekly Review` | ✦ | Weekly review + synthesis note with AI-written synthesis paragraph |
| `BrainDock: Generate Dashboards` | — | Refresh all 5 managed dashboards idempotently |
| `BrainDock: What's My Next Best Thing?` | — | Heuristic 5-level next-focus recommendation |
| `BrainDock: Ask My Brain` | — | Semantic search (requires `BRAINDOCK_VECTOR_STORE=true`) |
| `BrainDock: Suggest Links` | — | Suggest missing wiki-links based on tag overlap and title mentions |
| `BrainDock: Analyze Missing Links` | — | Show unresolved-link pressure, hub candidates, and merge hints |
| `BrainDock: Promote Idea to Project` | — | Validate and promote a mature idea note to a project |
| `BrainDock: Import Research Markdown` | — | Normalize a local markdown export into `Brain/Research/` |

✦ AI enrichment is optional. Set `BRAINDOCK_AI_ENABLED=true` + `ANTHROPIC_API_KEY` in `.env` and run `pip install 'brain-core[ai]'`. Falls back to heuristic output when disabled.

## Generated outputs

Daily and weekly review flows are idempotent. BrainDock rewrites only the generated section, preserving manual notes above the markers.

Example managed paths:

- `Brain/Reviews/2026/2026-03-14 Daily Review.md`
- `Brain/Reviews/2026/2026-W11 Weekly Review.md`
- `Brain/Reviews/2026/2026-W11 Synthesis.md`
- `Brain/Dashboards/Goals.md`
- `Brain/Dashboards/Open Loops.md`

Dashboard upgrades now surface:

- unresolved links needing note creation
- stale research needing synthesis
- goals with no recent movement
- bucket-list items ready for activation or deferral
- everyday tasks lacking context notes

## Research import flow

1. Run `BrainDock: Import Research Markdown`.
2. Paste an absolute path to a local markdown export.
3. Optionally add a source URL or source label such as `Perplexity export`.
4. BrainDock normalizes frontmatter, inserts a summary placeholder, suggests related links, and writes the note into `Brain/Research/`.

This import flow is local-only and does not require a live external API.

---

## Plugin settings

| Setting | Default | Description |
|---------|---------|-------------|
| Brain root folder | `Brain` | Vault folder managed by BrainDock |
| Brain-core service URL | `http://127.0.0.1:8765` | Local Python service URL |
| Auto-apply changes | `false` | Apply sync/restructure without confirmation |

---

## Reminder lists (protected)

BrainDock will **never** rename, merge, or delete these Apple Reminders lists:

- **Goals**
- **Bucket List**
- **Everyday**

Sync is scoped to these three lists in the MVP.

---

## Development

### Lint

```bash
pnpm lint                          # TypeScript type-check across all packages
cd services/brain-core && uv run ruff check .
```

### Watch mode (plugin)

```bash
pnpm -C apps/obsidian-plugin run dev
```

---

## Milestones

| # | Name | Status |
|---|------|--------|
| 0 | Repo scaffold | ✅ Done |
| 1 | Obsidian plugin skeleton | ✅ Done |
| 2 | Python brain-core skeleton | ✅ Done |
| 3 | Two-way Apple Reminders sync | ✅ Done |
| 4 | Review engine + semantic search + link/promote | ✅ Done |
| 5 | Continuous review + synthesis + research import | ✅ Done |
| 6 | Two-way sync apply + AI review narratives | ✅ Done |
| 7 | Hardening & distribution | 🔲 Planned |

---

## License

MIT

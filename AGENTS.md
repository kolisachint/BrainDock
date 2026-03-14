# BrainDock AI Agents

This file documents the AI layer in BrainDock — what it does, when it runs, and how to configure it.

---

## Design principle

**AI is used only where synthesis across many signals genuinely outperforms deterministic heuristics.**
Capture, classification, sync, link suggestions, and next-action scoring all use deterministic engines — they are fast, offline, and do not require an API key. AI enriches only the review/synthesis layer, where pulling together a week or day of activity into coherent prose is the task.

---

## Active AI surface: `/brain_core/agent.py`

Three functions, all accepting `enabled: bool`. When `enabled=False` (default), they return a deterministic fallback with no API call.

| Function | Endpoint | When called by plugin | What it does |
|---|---|---|---|
| `ai_review_narrative` | `POST /v1/ai/review-narrative` | Review My Brain, Daily Review, Weekly Synthesis | 3–4 sentence narrative summarising vault momentum, open loops, and patterns |
| `ai_classify` | `POST /v1/ai/classify` | Not wired to any plugin command | Classifies note type + suggests tags — available for programmatic use |
| `ai_next_narrative` | `POST /v1/ai/next` | Not wired to any plugin command | Motivational nudge for a next-action — available for programmatic use |

The last two endpoints exist and are tested, but the plugin does **not** call them. The next-action engine's heuristic scoring is the intelligence there; AI would only add latency.

---

## Model

| Field | Value |
|---|---|
| Model | `claude-opus-4-6` |
| Thinking | `{type: "adaptive"}` — Claude decides how much to think |
| Timeouts | No per-request timeout (service handles via FastAPI) |
| Fallback | All functions return heuristic output when AI is unavailable |

---

## Plugin commands that use AI

| Command | AI call | What is added |
|---|---|---|
| `Review My Brain` | `ai_review_narrative` | `## AI Analysis` section prepended to the review note |
| `Run Daily Review` | `ai_review_narrative` | `> **AI Analysis:** ...` callout block injected after the heading |
| `Run Weekly Review` | `ai_review_narrative` | `> **AI Synthesis:** ...` callout block prepended to the synthesis note |

All three calls run **in parallel** with the heuristic computation (`Promise.all`). If AI fails or is disabled, the note is still generated without the AI block.

---

## Configuration

```env
# Enable AI enrichment (default: false — safe for offline use)
BRAINDOCK_AI_ENABLED=true

# Required when AI is enabled
ANTHROPIC_API_KEY=sk-ant-...
```

Install the optional `anthropic` package:

```bash
pip install 'brain-core[ai]'
```

---

## Error handling

- Missing `ANTHROPIC_API_KEY` → warning logged, fallback returned
- `anthropic` package not installed → `ImportError` caught, fallback returned
- API error / timeout → warning logged, fallback returned
- `BRAINDOCK_AI_ENABLED=false` → no API call, no error, heuristic returned immediately

---

## Adding new AI surfaces

Before adding a new AI call to the plugin, ask:

1. **Does the output require synthesising many notes/signals?** (review, restructure, synthesis — yes; classify, rank, sort — no)
2. **Would a deterministic heuristic give 80% of the value?** If yes, use the heuristic.
3. **Is the user waiting for this?** If it's blocking a command, add it in `Promise.all` alongside the heuristic call so it doesn't gate the result.
4. **Does it degrade gracefully?** Always wrap in try/catch and fall back to the heuristic output.

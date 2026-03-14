Absolutely — here is the rewritten PRD in one clean markdown, updated to focus on **ideas, research, projects, tasks, and two-way sync**.

# BrainDock PRD

## 1. Overview

### Product definition

BrainDock is a local-first second-brain assistant for Obsidian and Apple Reminders. It captures ideas, research, projects, and tasks from either side, syncs them both ways, enriches them with AI, and continuously improves structure through review and next-step suggestions.

Obsidian is the canonical knowledge layer for notes, synthesis, dashboards, and long-form thinking, while Apple Reminders is the fast capture, scheduling, and notification layer. The product must preserve the user’s existing Apple Reminders buckets: `Goals`, `Bucket List`, and `Everyday`.

### Problem

Important thoughts and actions begin in different places, which creates fragmented context, weak follow-through, and poor discoverability across ideas, research, and daily execution. The user also wants the system to review both Obsidian and Apple Reminders, suggest restructures, and recommend the next best thing using a 5-level context model.

### Goals

- Auto-populate Obsidian from AI-generated content, reminder captures, and note refinements.
- Keep Apple Reminders and Obsidian in **two-way** sync, so either tool can be the first capture surface.
- Preserve the existing reminder buckets: `Goals`, `Bucket List`, and `Everyday`.
- Build and manage a second brain in Obsidian around ideas, research, projects, tasks, and reviews.
- Review both systems regularly and suggest restructure, cleanup, and missing context.
- Provide a 5-level “find next thing” engine that works from local note context up to system-wide focus selection.

### Non-goals

- Do not replace Obsidian as the primary note system.
- Do not replace Apple Reminders as the primary scheduling and notification system.
- Do not introduce a new top-level task taxonomy beyond `Goals`, `Bucket List`, and `Everyday`.
- Do not create people-profile style documentation in Obsidian.

## 2. System design

### Architecture

BrainDock has two runtimes:

- An Obsidian plugin for capture, command palette actions, note creation, note updates, dashboards, and in-vault review workflows.
- A local Python service for parsing, retrieval, ranking, review jobs, and optional AI enrichment.

The Obsidian side should write directly to vault files using Obsidian’s Vault API, and it should inspect note links and metadata using `MetadataCache` so the system can detect stale notes, unresolved links, and graph structure changes. The Apple Reminders side should use a macOS bridge that can create, read, update, complete, and organize reminders with due dates and notes. [docs.obsidian](https://docs.obsidian.md/Plugins/Vault)

### Storage model

- Obsidian Markdown is the long-term source of truth for knowledge.
- Apple Reminders is the operational source of truth for scheduled actions.
- A local vector/search layer supports semantic and fuzzy retrieval.

Chroma should be the default MVP vector layer because it supports local embedding functions with a low-friction setup, while sqlite-vec should remain the planned upgrade path for a tighter SQLite-native implementation later. [perplexity](https://www.perplexity.ai/podcast)

### Canonical objects

BrainDock should manage these primary object types:

- Idea
- Research
- Project
- Task
- Review
- Dashboard

Each object should support shared metadata such as:

- `brain_id`
- `type`
- `title`
- `status`
- `source`
- `list_name`
- `note_path`
- `reminder_id`
- `due_at`
- `tags`
- `links`
- `last_touched`
- `sync_state`

### Vault structure

```text
Brain/
  Inbox/
  Ideas/
  Research/
  Projects/
  Tasks/
  Daily/
  Reviews/
  Dashboards/
```

### Reminder lists

These lists must remain unchanged:

- `Goals`
- `Bucket List`
- `Everyday`

### Sample note schemas

```yaml
---
brain_id: bd_2026_1001
type: idea
title: Build AI research workflow for Obsidian
status: active
source: reminders|obsidian|ai_capture
list_name: Goals
tags: [ai, obsidian, workflow]
linked_projects: []
linked_research: []
sync_state: synced
---
Need a low-friction way to capture research, refine it, and turn it into action.
```

```yaml
---
brain_id: bd_2026_1002
type: research
title: Obsidian + Apple Reminders second brain
status: active
source: obsidian
topics: [knowledge-management, reminders, plugin-design]
summary: Two-way sync between reminders and markdown with review and restructuring.
linked_ideas: []
linked_projects: []
sync_state: synced
---
Collected findings, experiments, decisions, and open questions.
```

```yaml
---
brain_id: bd_2026_1003
type: task
title: Refine BrainDock PRD
list_name: Everyday
status: pending
due_at: 2026-03-17
note_path: Projects/BrainDock.md
source: reminders
sync_state: synced
---
Clarify modules, workflows, and next-engine logic.
```

## 3. Core workflows

### Two-way capture and sync

BrainDock must support capture from either side. If a user creates an item in Apple Reminders first, the system should preserve its list, infer whether it is an idea, research lead, project step, or task, and then create or update the corresponding Obsidian note automatically. [github](https://github.com/shadowfax92/apple-reminders-mcp)

If a user starts in Obsidian first, BrainDock should extract actionable lines, create or update Apple Reminders automatically, and keep the note linked to the relevant project, research topic, or dashboard. Obsidian file updates should go through the vault-aware plugin layer so note changes stay compatible with metadata parsing and graph updates. [docs.obsidian](https://docs.obsidian.md/Reference/TypeScript+API/MetadataCache)

### Review and restructure

BrainDock should run scheduled reviews across both systems and generate a dated review note inside Obsidian. That review should identify vague reminders, duplicated ideas, scattered research, stale projects, missing dashboards, reminders with no note context, and notes that imply actions but have no reminder. [libraries](https://libraries.io/npm/@iflow-mcp%2Fdbmcco-apple-reminders-mcp)

The restructure engine should suggest improvements without changing the top-level reminder buckets. It may rename items, merge similar ideas, split oversized research notes, promote repeated ideas into projects, and create missing dashboard or synthesis notes, while keeping `Goals`, `Bucket List`, and `Everyday` intact.

### Dashboard generation

BrainDock should auto-generate and maintain dashboard notes such as:

- `Dashboards/Goals.md`
- `Dashboards/Bucket List.md`
- `Dashboards/Everyday.md`
- `Dashboards/Open Loops.md`
- `Dashboards/Research Map.md`
- `Dashboards/Weekly Focus.md`

These dashboards should be derived from linked note structure, reminder state, open loops, and review findings.

## 4. Next engine and requirements

### Five-level next engine

BrainDock should implement a 5-level context engine for “find next thing” behavior.

1. **Capture next**  
   What idea, note fragment, research point, or missing property should be added now.

2. **Link next**  
   What related idea, research note, project, task, or dashboard should be connected next.

3. **Action next**  
   What reminder should be created, scheduled, completed, snoozed, or clarified next.

4. **Restructure next**  
   What should be merged, split, renamed, moved, or promoted while preserving `Goals`, `Bucket List`, and `Everyday`.

5. **Focus next**  
   What is the highest-leverage next move across the full system based on importance, urgency, fragmentation, staleness, and momentum.

### Ranking logic

The ranking engine should combine:

- importance
- urgency
- recency
- fragmentation
- decay
- momentum
- structural weakness

Use this first-pass scoring model:

\[
score = 0.22I + 0.18U + 0.14R + 0.14F + 0.12D + 0.10M + 0.10S
\]

Where `I` = importance, `U` = urgency, `R` = recency, `F` = fragmentation, `D` = decay, `M` = momentum, and `S` = structural weakness.

The engine should return one primary suggestion and up to two alternates.

### Functional requirements

- Create or update Obsidian notes automatically from reminder captures, AI-generated content, and Obsidian input.
- Sync reminders two ways between Obsidian context and Apple Reminders scheduling flows. [github](https://github.com/oleksiitymchenko/obsidian-reminders-sync)
- Preserve `Goals`, `Bucket List`, and `Everyday` as the stable reminder lists.
- Review both systems and generate restructure suggestions, missing note suggestions, and follow-up recommendations.
- Answer questions such as:
  - “What ideas am I not progressing?”
  - “What research needs synthesis?”
  - “What should I do next?”
  - “What reminders need better context?”
- Generate dashboards and review notes automatically.
- Support both approve-first mode and auto-apply mode.

### Non-functional requirements

- Local-first by default, with Markdown as the durable knowledge format.
- Minimal-friction capture from desktop and mobile entry points.
- Graceful degradation when reminder sync or AI enrichment is unavailable. [github](https://github.com/shadowfax92/apple-reminders-mcp)
- Clear traceability between reminders and note context through shared IDs and links.
- Fast enough for daily use, with capture and sync feedback in a few seconds.

### Acceptance criteria

- A reminder created in Apple Reminders creates or updates the correct Obsidian note automatically while preserving the original list. [libraries](https://libraries.io/npm/@iflow-mcp%2Fdbmcco-apple-reminders-mcp)
- A note created or edited in Obsidian can generate a scheduled reminder automatically when it contains an actionable follow-up. [github](https://github.com/shadowfax92/apple-reminders-mcp)
- A daily or weekly review note surfaces at least one useful restructure suggestion tied to actual vault or reminder state.
- The system can recommend outputs at all 5 next-action levels.
- The reminder buckets remain `Goals`, `Bucket List`, and `Everyday` after restructuring.

## 5. Delivery plan

### Milestone 1: Core Obsidian layer

- Obsidian plugin scaffold
- Quick capture modal
- Note templates for idea, research, project, task, and review
- Daily note linking
- Markdown writer using vault-aware file updates [docs.obsidian](https://docs.obsidian.md/Plugins/Vault)

### Milestone 2: Two-way reminder sync

- Apple Reminders bridge
- Shared ID model
- Reminder import and sync
- Obsidian-to-reminder task extraction
- Reminder-to-note enrichment flow [github](https://github.com/oleksiitymchenko/obsidian-reminders-sync)

### Milestone 3: Review and restructure

- Review engine
- Duplicate and stale-content detection
- Missing-note and missing-link suggestions
- Dashboard generation
- Restructure recommendations using vault metadata and links [docs.obsidian](https://docs.obsidian.md/Reference/TypeScript+API/MetadataCache)

### Milestone 4: Next engine

- 5-level ranking engine
- Weekly focus recommendation
- Alternate suggestions
- Approve/apply workflow
- Better synthesis prompts for ideas and research[derive? no citation needed]

### Recommended repo structure

```text
apps/
  obsidian-plugin/
services/
  brain-core/
packages/
  shared-models/
templates/
sample-vault/
docs/
  PRD.md
```

### Initial commands

- `BrainDock: Quick Capture`
- `BrainDock: Sync Reminders`
- `BrainDock: Review My Brain`
- `BrainDock: Suggest Restructure`
- `BrainDock: What’s My Next Best Thing?`
- `BrainDock: Convert to Research Note`
- `BrainDock: Promote Idea to Project`

Copy this into `docs/PRD.md`.
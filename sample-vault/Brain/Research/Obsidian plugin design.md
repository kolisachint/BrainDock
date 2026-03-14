---
brain_id: bd_2026_sample_002
type: research
title: "Obsidian plugin design"
status: active
source: obsidian
topics: [obsidian, plugin-development, typescript, vault-api]
summary: "Key patterns and APIs for building a production-quality Obsidian plugin."
linked_ideas: ["Ideas/Build AI research workflow for Obsidian.md"]
linked_projects: ["Projects/BrainDock.md"]
sync_state: synced
captured_at: 2026-03-02
---

## Summary

Obsidian plugins are TypeScript modules that extend the `Plugin` base class.
They use `Vault` for file I/O, `MetadataCache` for link and frontmatter
inspection, and `Workspace` for UI. The build toolchain is esbuild or rollup,
outputting a single `main.js` bundle.

## Findings

- `app.vault.create(path, content)` creates a file; `app.vault.modify(file, content)` updates it.
- `app.metadataCache.getFileCache(file)` gives frontmatter, headings, and links.
- Commands are registered with `this.addCommand({ id, name, callback })`.
- Settings use a `PluginSettingTab` subclass and `loadData` / `saveData`.
- Modals extend `Modal`; ribbon items use `this.addRibbonIcon`.

## Open questions

- [ ] Best way to watch for external file changes (vault sync events)?
- [ ] How to safely test plugin logic without loading Obsidian?

## Sources

- [Obsidian Plugin docs](https://docs.obsidian.md/Plugins/Getting+started/Build+a+plugin)
- [Obsidian TypeScript API](https://docs.obsidian.md/Reference/TypeScript+API)

## Decisions made

- Use esbuild for faster builds during development.
- Keep all vault writes through `Vault` API (never raw `fs`) for compatibility.

## Links

- [[Ideas/Build AI research workflow for Obsidian]]
- [[Projects/BrainDock]]

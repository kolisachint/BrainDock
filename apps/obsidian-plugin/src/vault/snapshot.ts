/**
 * Vault snapshot builder.
 *
 * Reads all Markdown files under the Brain root using MetadataCache plus
 * cached file contents so downstream review and restructuring analysis can
 * inspect unresolved links, summaries, and imported research text.
 */

import { App, TFile, TFolder, Vault } from "obsidian";
import type { NoteSnapshot } from "braindock-shared-models";

/**
 * Walk all .md files under *brainRoot* and build NoteSnapshot objects from
 * MetadataCache (frontmatter + links).
 *
 * @param app       Obsidian App instance.
 * @param brainRoot Vault-relative folder path (e.g. "Brain").
 * @returns         Array of NoteSnapshot, one per .md file found.
 */
export async function buildNoteSnapshots(
  app: App,
  brainRoot: string
): Promise<NoteSnapshot[]> {
  const folder = app.vault.getAbstractFileByPath(brainRoot);
  if (!(folder instanceof TFolder)) return [];

  const files: TFile[] = [];
  Vault.recurseChildren(folder, (abstractFile) => {
    if (abstractFile instanceof TFile && abstractFile.extension === "md") {
      files.push(abstractFile);
    }
  });

  const snapshots: NoteSnapshot[] = [];
  for (const abstractFile of files) {
    const cache = app.metadataCache.getFileCache(abstractFile);
    // Strip the Obsidian internal `position` field from frontmatter
    const { position: _pos, ...rawFm } = cache?.frontmatter ?? {};
    const frontmatter = rawFm as Record<string, unknown>;

    const links: string[] = (cache?.links ?? []).map((l) => l.link);
    const content = await app.vault.cachedRead(abstractFile);

    snapshots.push({
      brain_id:    frontmatter.brain_id as string | undefined,
      note_path:   abstractFile.path,
      frontmatter,
      content,
      links,
    });
  }

  return snapshots;
}

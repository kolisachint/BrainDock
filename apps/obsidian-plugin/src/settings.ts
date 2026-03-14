import { App, PluginSettingTab, Setting } from "obsidian";
import type BrainDockPlugin from "./main";

export interface BrainDockSettings {
  /** Root folder inside the vault where BrainDock manages notes. */
  brainRoot: string;
  /** Base URL of the local Python brain-core service. */
  brainCoreUrl: string;
  /** Whether to automatically apply sync changes without approval prompts. */
  autoApply: boolean;
}

export const DEFAULT_SETTINGS: BrainDockSettings = {
  brainRoot: "Brain",
  brainCoreUrl: "http://127.0.0.1:8765",
  autoApply: false,
};

export class BrainDockSettingTab extends PluginSettingTab {
  plugin: BrainDockPlugin;

  constructor(app: App, plugin: BrainDockPlugin) {
    super(app, plugin);
    this.plugin = plugin;
  }

  display(): void {
    const { containerEl } = this;
    containerEl.empty();
    containerEl.createEl("h2", { text: "BrainDock Settings" });

    new Setting(containerEl)
      .setName("Brain root folder")
      .setDesc("Vault folder where BrainDock manages notes (default: Brain).")
      .addText((text) =>
        text
          .setPlaceholder("Brain")
          .setValue(this.plugin.settings.brainRoot)
          .onChange(async (value) => {
            this.plugin.settings.brainRoot = value.trim() || "Brain";
            await this.plugin.saveSettings();
          })
      );

    new Setting(containerEl)
      .setName("Brain-core service URL")
      .setDesc(
        "URL of the local Python brain-core service. Leave blank to run in offline mode."
      )
      .addText((text) =>
        text
          .setPlaceholder("http://127.0.0.1:8765")
          .setValue(this.plugin.settings.brainCoreUrl)
          .onChange(async (value) => {
            this.plugin.settings.brainCoreUrl = value.trim();
            await this.plugin.saveSettings();
          })
      );

    new Setting(containerEl)
      .setName("Auto-apply changes")
      .setDesc(
        "When enabled, sync and restructure suggestions are applied without confirmation. " +
          "Keep disabled (approve-first mode) until you trust the system."
      )
      .addToggle((toggle) =>
        toggle
          .setValue(this.plugin.settings.autoApply)
          .onChange(async (value) => {
            this.plugin.settings.autoApply = value;
            await this.plugin.saveSettings();
          })
      );
  }
}

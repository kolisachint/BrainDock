/**
 * Sentinel strings used to delimit the BrainDock-generated section inside
 * dashboard files.  Content outside these markers is user-editable and is
 * preserved on regeneration.
 *
 * Must stay in sync with brain_core/dashboard_generator.py GENERATED_START/END.
 */

export const GENERATED_START = "<!-- braindock:generated:start -->";
export const GENERATED_END   = "<!-- braindock:generated:end -->";

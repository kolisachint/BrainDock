/**
 * BrainDock stable ID generation.
 *
 * Format:  bd_YYYYMMDD_<6-char alphanumeric>
 * Example: bd_20260314_k7mx2q
 *
 * Mirrors brain_core/id_gen.py — keep both in sync.
 */

const CHARS = "abcdefghijklmnopqrstuvwxyz0123456789";

/** Generate a new unique brain_id. */
export function newBrainId(): string {
  const d = new Date();
  const datePart =
    String(d.getFullYear()) +
    String(d.getMonth() + 1).padStart(2, "0") +
    String(d.getDate()).padStart(2, "0");
  const suffix = Array.from(
    { length: 6 },
    () => CHARS[Math.floor(Math.random() * CHARS.length)]
  ).join("");
  return `bd_${datePart}_${suffix}`;
}

/** Return true if *value* matches the bd_YYYYMMDD_xxxxxx format. */
export function isValidBrainId(value: string): boolean {
  const parts = value.split("_");
  if (parts.length !== 3) return false;
  const [prefix, datePart, suffix] = parts;
  return (
    prefix === "bd" &&
    datePart.length === 8 &&
    /^\d{8}$/.test(datePart) &&
    suffix.length === 6 &&
    /^[a-z0-9]{6}$/.test(suffix)
  );
}

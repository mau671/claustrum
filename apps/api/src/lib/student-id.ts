/**
 * Per-university student-id (carnet) validation and entry-year derivation.
 *
 * Identity policy lives in `university_identity_config` (one row per
 * university): `student_id_pattern` is a POSIX regex or NULL (generic id
 * accepted), and `entry_year_mode` says whether the entry year may be
 * derived from the id (`prefix4`, e.g. ITCR carnet `2020042209` -> 2020) or
 * must always be declared explicitly (`explicit_only`).
 */

export interface IdentityConfig {
  readonly studentIdPattern: string | null;
  readonly entryYearMode: string;
}

const GENERIC_STUDENT_ID = /^[^\s]{1,20}$/;

/**
 * Validates a student id against the destination university's config.
 * A NULL pattern accepts any non-empty id of 1-20 chars without whitespace.
 * Returns an error message, or null when valid.
 */
export function validateStudentId(carnet: string, config: IdentityConfig): string | null {
  const value = carnet.trim();
  if (value === "") return "El identificador estudiantil es requerido";
  if (config.studentIdPattern) {
    let regex: RegExp;
    try {
      regex = new RegExp(config.studentIdPattern);
    } catch {
      return null;
    }
    return regex.test(value)
      ? null
      : "El identificador estudiantil no tiene el formato esperado para esta universidad";
  }
  return GENERIC_STUDENT_ID.test(value)
    ? null
    : "El identificador estudiantil debe tener entre 1 y 20 caracteres sin espacios";
}

/**
 * Derives the entry year from a student id ONLY when the university's
 * `entry_year_mode` is `prefix4` (first 4 chars are the year). Otherwise
 * returns null and the caller must use the explicitly declared year.
 */
export function deriveEntryYearFromStudentId(
  carnet: string | null | undefined,
  config: IdentityConfig,
): number | null {
  if (config.entryYearMode !== "prefix4" || !carnet) return null;
  const prefix = carnet.trim().slice(0, 4);
  if (!/^\d{4}$/.test(prefix)) return null;
  return Number(prefix);
}

/** Explicit entry year wins; prefix4 derivation is the only fallback. */
export function resolveEntryYear(
  explicitEntryYear: number | null | undefined,
  carnet: string | null | undefined,
  config: IdentityConfig,
): number | null {
  if (explicitEntryYear !== null && explicitEntryYear !== undefined) {
    return explicitEntryYear;
  }
  return deriveEntryYearFromStudentId(carnet, config);
}

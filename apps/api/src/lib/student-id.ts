/**
 * Per-university student-id (carnet) validation.
 *
 * Identity policy lives in `university_identity_config` (one row per
 * university): `student_id_pattern` is a POSIX regex or NULL (generic id
 * accepted).
 */

export interface IdentityConfig {
  readonly studentIdPattern: string | null;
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

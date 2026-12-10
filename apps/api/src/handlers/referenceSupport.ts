import { Effect } from "effect";

import type { SqlClient } from "../services/Database";

import {
  ProfessorAmbiguousError,
  type ProfessorCandidate,
  WriteNotFoundError,
  WriteValidationError,
} from "../domain/Writes";

export interface ProfessorRef {
  readonly professorId?: number;
  readonly professorName?: string;
}

export interface TermRef {
  readonly year: number;
  readonly modality: string;
  readonly period: number;
}

export interface ResolvedProfessor {
  readonly id: number;
  readonly fullName: string;
  readonly universityId: number;
}

const normalizePersonName = (value: string): string =>
  value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");

/**
 * Derives the owning university from a surrogate-id anchor row. Used to scope
 * code/name resolutions and to cross-validate same-tenant references.
 */
export const universityIdForCourse = (
  sql: SqlClient,
  courseId: number,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ university_id: number | string | null }>(
      "SELECT university_id FROM public.course WHERE id = $1",
      [courseId],
    );
    return rows[0]?.university_id === null || rows[0]?.university_id === undefined
      ? null
      : Number(rows[0].university_id);
  });

export const universityIdForTerm = (
  sql: SqlClient,
  termId: number,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ university_id: number | string | null }>(
      `SELECT am.university_id
       FROM public.academic_term at
       JOIN public.academic_modality am ON am.id = at.academic_modality_id
       WHERE at.id = $1`,
      [termId],
    );
    return rows[0]?.university_id === null || rows[0]?.university_id === undefined
      ? null
      : Number(rows[0].university_id);
  });

export const universityIdForCampus = (
  sql: SqlClient,
  campusId: number,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ university_id: number | string | null }>(
      "SELECT university_id FROM public.campus WHERE id = $1",
      [campusId],
    );
    return rows[0]?.university_id === null || rows[0]?.university_id === undefined
      ? null
      : Number(rows[0].university_id);
  });

export const universityIdForStudyPlan = (
  sql: SqlClient,
  studyPlanId: number,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ university_id: number | string | null }>(
      `SELECT au.university_id
       FROM public.study_plan sp
       JOIN public.academic_unit au ON au.id = sp.academic_unit_id
       WHERE sp.id = $1`,
      [studyPlanId],
    );
    return rows[0]?.university_id === null || rows[0]?.university_id === undefined
      ? null
      : Number(rows[0].university_id);
  });

export const resolveProfessor = (
  sql: SqlClient,
  ref: ProfessorRef,
  universityId?: number | null,
): Effect.Effect<
  ResolvedProfessor,
  WriteValidationError | WriteNotFoundError | ProfessorAmbiguousError | Error
> =>
  Effect.gen(function* () {
    const professorId = ref.professorId;
    const professorName = ref.professorName?.trim();

    if (professorId !== undefined && professorId !== null) {
      const rows = yield* sql.unsafe<{
        id: number | string;
        full_name: string;
        university_id: number | string;
      }>("SELECT id, full_name, university_id FROM public.professor WHERE id = $1", [professorId]);
      if (!rows[0]) {
        return yield* new WriteValidationError({
          error: `Profesor ${professorId} no encontrado`,
          path: "professorId",
        });
      }
      const rowUniversityId = Number(rows[0].university_id);
      if (universityId !== undefined && universityId !== null && rowUniversityId !== universityId) {
        return yield* new WriteValidationError({
          error: `Profesor ${professorId} no pertenece a la universidad indicada`,
          path: "professorId",
        });
      }
      return {
        id: Number(rows[0].id),
        fullName: rows[0].full_name,
        universityId: rowUniversityId,
      };
    }

    if (!professorName) {
      return yield* new WriteValidationError({
        error: "Debe indicar professorId o professorName",
      });
    }
    if (universityId === undefined || universityId === null) {
      return yield* new WriteValidationError({
        error:
          "Debe indicar professorId o un contexto de universidad para resolver el profesor por nombre",
        path: "professorName",
      });
    }

    const normalized = normalizePersonName(professorName);
    const rows = yield* sql.unsafe<{
      id: number | string;
      full_name: string;
      university_id: number | string;
    }>(
      `SELECT id, full_name, university_id
       FROM public.professor
       WHERE university_id = $2
         AND regexp_replace(
               upper(extensions.unaccent(full_name)),
               '[^A-Z0-9]+',
               ' ',
               'g'
             ) = $1
       ORDER BY id`,
      [normalized, universityId],
    );

    if (rows.length === 0) {
      return yield* new WriteNotFoundError({
        error: `Profesor "${professorName}" no encontrado`,
      });
    }

    if (rows.length > 1) {
      return yield* new ProfessorAmbiguousError({
        error: `Hay ${rows.length} profesores con el nombre "${professorName}". Reintente con professorId.`,
        candidates: rows.map((row): ProfessorCandidate => ({
          id: Number(row.id),
          fullName: row.full_name,
        })),
      });
    }

    return {
      id: Number(rows[0].id),
      fullName: rows[0].full_name,
      universityId: Number(rows[0].university_id),
    };
  });

export const resolveTermId = (
  sql: SqlClient,
  term: TermRef,
  universityId?: number | null,
): Effect.Effect<number, WriteNotFoundError | WriteValidationError | Error> =>
  Effect.gen(function* () {
    if (universityId === undefined || universityId === null) {
      return yield* new WriteValidationError({
        error: "Debe indicar un contexto de universidad para resolver el periodo",
        path: "term",
      });
    }
    const rows = yield* sql.unsafe<{ id: number | string }>(
      `SELECT at.id
       FROM public.academic_term at
       JOIN public.academic_modality am ON am.id = at.academic_modality_id
       WHERE am.university_id = $4 AND at.year = $1 AND am.code = $2 AND at.period_number = $3`,
      [term.year, term.modality, term.period, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({
        error: `Periodo ${term.year}/${term.modality}/${term.period} no encontrado`,
      });
    }
    return Number(rows[0].id);
  });

export const resolveCourseCodes = (
  sql: SqlClient,
  codes: readonly string[],
  universityId?: number | null,
): Effect.Effect<ReadonlyArray<{ id: number; code: string }>, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const normalized = [...new Set(codes.map((code) => code.trim().toUpperCase()))];
    if (normalized.length === 0) {
      return yield* new WriteValidationError({
        error: "Debe indicar al menos un curso",
      });
    }
    if (universityId === undefined || universityId === null) {
      return yield* new WriteValidationError({
        error: "Debe indicar un contexto de universidad para resolver los cursos",
        path: "courseCodes",
      });
    }

    const rows = yield* sql.unsafe<{ id: number | string; code: string }>(
      "SELECT id, code FROM public.course WHERE university_id = $2 AND code = ANY($1::text[])",
      [normalized, universityId],
    );
    const found = new Map(rows.map((row) => [row.code.toUpperCase(), Number(row.id)]));
    const missing = normalized.filter((code) => !found.has(code));
    if (missing.length > 0) {
      return yield* new WriteValidationError({
        error: `Cursos no encontrados: ${missing.join(", ")}`,
        path: "courseCodes",
      });
    }
    return normalized.map((code) => ({ id: found.get(code)!, code }));
  });

export const resolveCourseId = (
  sql: SqlClient,
  code: string,
  universityId?: number | null,
): Effect.Effect<number, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const rows = yield* resolveCourseCodes(sql, [code], universityId);
    return rows[0].id;
  });

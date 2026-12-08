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
}

const normalizePersonName = (value: string): string =>
  value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");

export const resolveProfessor = (
  sql: SqlClient,
  ref: ProfessorRef,
): Effect.Effect<
  ResolvedProfessor,
  WriteValidationError | WriteNotFoundError | ProfessorAmbiguousError | Error
> =>
  Effect.gen(function* () {
    const professorId = ref.professorId;
    const professorName = ref.professorName?.trim();

    if (professorId !== undefined && professorId !== null) {
      const rows = yield* sql.unsafe<{ id: number | string; full_name: string }>(
        "SELECT id, full_name FROM public.professor WHERE id = $1",
        [professorId],
      );
      if (!rows[0]) {
        return yield* new WriteValidationError({
          error: `Profesor ${professorId} no encontrado`,
        });
      }
      return { id: Number(rows[0].id), fullName: rows[0].full_name };
    }

    if (!professorName) {
      return yield* new WriteValidationError({
        error: "Debe indicar professorId o professorName",
      });
    }

    const normalized = normalizePersonName(professorName);
    const rows = yield* sql.unsafe<{ id: number | string; full_name: string }>(
      `SELECT id, full_name
       FROM public.professor
       WHERE regexp_replace(
               upper(extensions.unaccent(full_name)),
               '[^A-Z0-9]+',
               ' ',
               'g'
             ) = $1
       ORDER BY id`,
      [normalized],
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

    return { id: Number(rows[0].id), fullName: rows[0].full_name };
  });

export const resolveTermId = (
  sql: SqlClient,
  term: TermRef,
): Effect.Effect<number, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string }>(
      `SELECT at.id
       FROM public.academic_term at
       JOIN public.academic_modality am ON am.id = at.academic_modality_id
       WHERE at.year = $1 AND am.code = $2 AND at.period_number = $3`,
      [term.year, term.modality, term.period],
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
): Effect.Effect<ReadonlyArray<{ id: number; code: string }>, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const normalized = [...new Set(codes.map((code) => code.trim().toUpperCase()))];
    if (normalized.length === 0) {
      return yield* new WriteValidationError({
        error: "Debe indicar al menos un curso",
      });
    }

    const rows = yield* sql.unsafe<{ id: number | string; code: string }>(
      "SELECT id, code FROM public.course WHERE code = ANY($1::text[])",
      [normalized],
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
): Effect.Effect<number, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const rows = yield* resolveCourseCodes(sql, [code]);
    return rows[0].id;
  });

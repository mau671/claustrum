import { Effect } from "effect";

import type { SqlClient } from "../services/Database";

import { requireReadInactive, requireScopedWrite } from "../domain/Auth";
import { ForbiddenError, UnauthorizedError } from "../domain/Users";
import {
  ProfessorAmbiguousError,
  WriteBatchError,
  WriteConflictError,
  WriteNotFoundError,
  WriteServerError,
  WriteValidationError,
} from "../domain/Writes";

export const MAX_BATCH_SIZE = 200;

const isTagged = (value: unknown): value is { _tag: string } =>
  typeof value === "object" &&
  value !== null &&
  typeof (value as { _tag?: unknown })._tag === "string";

export const errorMessage = (error: unknown): string => {
  if (isTagged(error)) {
    const record = error as Record<string, unknown>;
    if (typeof record.error === "string" && record.error.length > 0) return record.error;
    if (typeof record.message === "string" && record.message.length > 0) return record.message;
  }
  if (error instanceof Error && error.message.length > 0) return error.message;
  return String(error);
};

const SQLSTATE_CONFLICT = "23505"; // unique_violation
const SQLSTATE_VALIDATION = new Set([
  "23503", // foreign_key_violation
  "23514", // check_violation
  "22P02", // invalid_text_representation
  "22001", // string_data_right_truncation
  "22003", // numeric_value_out_of_range
  "22008", // datetime_field_overflow
]);

export const sqlStateOf = (error: unknown): string | undefined => {
  if (typeof error === "object" && error !== null) {
    const code = (error as { code?: unknown }).code;
    if (typeof code === "string" && /^[0-9A-Z]{5}$/.test(code)) return code;
  }
  const match = /\b(23505|23503|23514|22P02|22001|22003|22008)\b/.exec(errorMessage(error));
  return match?.[1];
};

export const classifyDbError = (
  error: unknown,
  path: string,
): WriteValidationError | WriteConflictError | WriteServerError => {
  const sqlState = sqlStateOf(error);

  if (sqlState === SQLSTATE_CONFLICT) {
    return new WriteConflictError({ error: `Ya existe un registro con esa llave (${path})` });
  }
  if (sqlState === "23503") {
    return new WriteValidationError({
      error: "El recurso relacionado no existe o está en uso",
      path,
    });
  }
  if (sqlState !== undefined && SQLSTATE_VALIDATION.has(sqlState)) {
    return new WriteValidationError({ error: "Valor inválido en la solicitud", path });
  }

  const message = errorMessage(error);

  if (/duplicate key|unique constraint/i.test(message)) {
    return new WriteConflictError({ error: `Ya existe un registro con esa llave (${path})` });
  }
  if (/foreign key/i.test(message)) {
    return new WriteValidationError({
      error: "El recurso relacionado no existe o está en uso",
      path,
    });
  }
  if (
    /not-null|invalid input|check constraint|invalid text representation|out of range|value too long|invalid datetime/i.test(
      message,
    )
  ) {
    return new WriteValidationError({ error: "Valor inválido en la solicitud", path });
  }

  console.error("Write error:", error);
  return new WriteServerError({ error: `No se pudo completar la escritura (${path})` });
};

export const mapDbError = classifyDbError;

export const mapDbErrors = <A, E, R>(
  effect: Effect.Effect<A, E | Error, R>,
  path: string,
): Effect.Effect<
  A,
  Exclude<E, Error> | WriteValidationError | WriteConflictError | WriteServerError,
  R
> =>
  Effect.mapError(effect, (error) =>
    isTagged(error) ? (error as Exclude<E, Error>) : classifyDbError(error, path),
  ) as Effect.Effect<
    A,
    Exclude<E, Error> | WriteValidationError | WriteConflictError | WriteServerError,
    R
  >;

export const mapTransaction = mapDbErrors;

export const mapReadErrors = <A, E, R>(
  effect: Effect.Effect<A, E | Error, R>,
): Effect.Effect<
  A,
  Exclude<E, Error> | WriteValidationError | WriteConflictError | WriteServerError,
  R
> =>
  Effect.mapError(effect, (error) =>
    isTagged(error) ? (error as Exclude<E, Error>) : classifyDbError(error, "/read"),
  ) as Effect.Effect<
    A,
    Exclude<E, Error> | WriteValidationError | WriteConflictError | WriteServerError,
    R
  >;

/**
 * Runs one item, or an array of items, inside a single transaction.
 *
 * - A single object preserves its typed errors (404/409/400…).
 * - An array is all-or-nothing and converts the first failing item into a
 *   `WriteBatchError` carrying `{ index, path, message }`.
 */
export const runBatch = <I, O, E, R>(
  sql: SqlClient,
  input: I | readonly I[],
  path: string,
  runOne: (item: I, index: number) => Effect.Effect<O, E, R>,
): Effect.Effect<
  O | O[],
  | Exclude<E, Error>
  | WriteBatchError
  | WriteValidationError
  | WriteConflictError
  | WriteServerError
  | ProfessorAmbiguousError,
  R
> => {
  const items = Array.isArray(input) ? input : [input];

  if (items.length === 0) {
    return Effect.fail(
      new WriteBatchError({ index: -1, path, message: "La lista no puede estar vacía" }),
    );
  }

  if (items.length > MAX_BATCH_SIZE) {
    return Effect.fail(
      new WriteBatchError({
        index: MAX_BATCH_SIZE,
        path,
        message: `Máximo ${MAX_BATCH_SIZE} elementos por solicitud`,
      }),
    );
  }

  if (!Array.isArray(input)) {
    return mapDbErrors(sql.withTransaction(runOne(items[0], 0)), path);
  }

  return mapDbErrors(
    sql.withTransaction(
      Effect.gen(function* () {
        const output: O[] = [];
        for (let index = 0; index < items.length; index++) {
          const item = items[index];
          const result = yield* runOne(item, index).pipe(
            Effect.mapError((error) => {
              if (isTagged(error) && error._tag === "ProfessorAmbiguousError") {
                return error as unknown as ProfessorAmbiguousError;
              }
              if (isTagged(error) && error._tag === "WriteServerError") {
                return error as unknown as WriteServerError;
              }
              if (!isTagged(error)) {
                const classified = classifyDbError(error, `${path}[${index}]`);
                if (classified instanceof WriteServerError) return classified;
              }
              return new WriteBatchError({
                index,
                path: `${path}[${index}]`,
                message: errorMessage(error),
              });
            }),
          );
          output.push(result);
        }
        return output;
      }),
    ),
    path,
  );
};

export const assertInactiveAccess = (
  includeInactive: boolean,
): Effect.Effect<void, UnauthorizedError | ForbiddenError> =>
  includeInactive ? requireReadInactive() : Effect.void;

export const toBoolean = (value: unknown): boolean => value === true || value === "true";

/**
 * Resolves a university by its slug (`university.slug`). Unknown slug -> 404,
 * inactive university -> 400. This is the ONLY university resolution for
 * slug-prefixed routes; there is no fallback to a default/first university.
 */
export const resolveUniversityBySlug = (
  sql: SqlClient,
  shortName: string,
): Effect.Effect<
  { readonly id: number; readonly slug: string },
  WriteNotFoundError | WriteValidationError | Error
> =>
  Effect.gen(function* () {
    const slug = shortName.trim().toLowerCase();
    const rows = yield* sql.unsafe<{ id: number | string; slug: string; is_active: boolean }>(
      "SELECT id, slug, is_active FROM public.university WHERE slug = $1",
      [slug],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({
        error: `Universidad ${shortName} no encontrada`,
      });
    }
    if (!rows[0].is_active) {
      return yield* new WriteValidationError({
        error: `La universidad ${shortName} está inactiva`,
        path: "shortName",
      });
    }
    return { id: Number(rows[0].id), slug: rows[0].slug };
  });

/** Resolves only the numeric id for a slug (404/400 as above). */
export const resolveUniversityIdBySlug = (
  sql: SqlClient,
  shortName: string,
): Effect.Effect<number, WriteNotFoundError | WriteValidationError | Error> =>
  Effect.map(resolveUniversityBySlug(sql, shortName), (u) => u.id);

/**
 * Guard for writes under `/universities/:shortName/...`: scope permission
 * (admin session or `<scope>:write` API key), API-key university claim must
 * match the slug (403 otherwise), and the slug must resolve to an active
 * university. Returns the resolved university id.
 */
export const requireScopedUniversityWrite = (
  sql: SqlClient,
  scope: "catalog" | "offering",
  shortName: string,
): Effect.Effect<
  number,
  | UnauthorizedError
  | ForbiddenError
  | WriteNotFoundError
  | WriteValidationError
  | WriteConflictError
  | WriteServerError
> =>
  Effect.gen(function* () {
    yield* requireScopedWrite(scope, shortName);
    const university = yield* resolveUniversityBySlug(sql, shortName);
    return university.id;
  }).pipe(
    Effect.mapError((error) =>
      isTagged(error)
        ? (error as UnauthorizedError | ForbiddenError | WriteNotFoundError | WriteValidationError)
        : classifyDbError(error, "/universities/:shortName"),
    ),
  );

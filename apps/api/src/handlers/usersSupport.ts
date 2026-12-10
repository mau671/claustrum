import { Effect } from "effect";

import type { UserAffiliation } from "../domain/Users";
import type { IdentityConfig } from "../lib/student-id";
import type { SqlClient } from "../services/Database";

/** Default (main) university affiliation id for a user, or null when none. */
export const loadDefaultUniversityId = (
  sql: SqlClient,
  userId: string,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ university_id: number | string }>(
      `SELECT university_id
       FROM public.user_university
       WHERE user_id = $1 AND main = TRUE AND is_active = TRUE
       LIMIT 1`,
      [userId],
    );
    return rows[0] ? Number(rows[0].university_id) : null;
  });

/** All active university affiliations of a user, main first. */
export const loadAffiliations = (
  sql: SqlClient,
  userId: string,
): Effect.Effect<UserAffiliation[], Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{
      university_id: number | string;
      university_slug: string;
      carnet: string | null;
      main: boolean;
    }>(
      `SELECT uu.university_id, u.slug AS university_slug, uu.carnet, uu.main
       FROM public.user_university uu
       JOIN public.university u ON u.id = uu.university_id
       WHERE uu.user_id = $1 AND uu.is_active = TRUE
       ORDER BY uu.main DESC, u.name ASC`,
      [userId],
    );
    return rows.map((row): UserAffiliation => ({
      universityId: Number(row.university_id),
      universitySlug: row.university_slug,
      carnet: row.carnet ?? null,
      main: Boolean(row.main),
    }));
  });

/** Identity config for a university (defaults when no row is seeded yet). */
export const loadIdentityConfig = (
  sql: SqlClient,
  universityId: number,
): Effect.Effect<IdentityConfig & { studentIdLabel: string | null }, Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{
      student_id_label: string | null;
      student_id_pattern: string | null;
      entry_year_mode: string;
    }>(
      `SELECT student_id_label, student_id_pattern, entry_year_mode
       FROM public.university_identity_config
       WHERE university_id = $1`,
      [universityId],
    );
    const row = rows[0];
    return {
      studentIdLabel: row?.student_id_label ?? null,
      studentIdPattern: row?.student_id_pattern ?? null,
      entryYearMode: row?.entry_year_mode ?? "explicit_only",
    };
  });

/**
 * Upserts the (user, university) affiliation, optionally setting the carnet.
 * When the user has no main affiliation yet, the new row becomes main.
 * Must run inside the caller's transaction.
 */
export const upsertAffiliation = (
  sql: SqlClient,
  userId: string,
  universityId: number,
  carnet: string | null,
): Effect.Effect<void, Error> =>
  Effect.gen(function* () {
    const existingMain = yield* sql.unsafe<{ id: number | string }>(
      `SELECT id FROM public.user_university
       WHERE user_id = $1 AND main = TRUE AND is_active = TRUE
       LIMIT 1`,
      [userId],
    );
    const becomesMain = existingMain.length === 0;
    yield* sql.unsafe(
      `INSERT INTO public.user_university (user_id, university_id, carnet, main, is_active)
       VALUES ($1, $2, $3, $4, TRUE)
       ON CONFLICT (user_id, university_id) DO UPDATE
         SET carnet = COALESCE(EXCLUDED.carnet, public.user_university.carnet),
             main = public.user_university.main OR EXCLUDED.main,
             is_active = TRUE,
             deactivated_at = NULL`,
      [userId, universityId, carnet, becomesMain],
    );
  });

/**
 * Makes (user, university) the user's main affiliation: clears main on every
 * other affiliation row, then upserts the target row with main=TRUE.
 * Must run inside the caller's transaction.
 */
export const setMainAffiliation = (
  sql: SqlClient,
  userId: string,
  universityId: number,
  carnet: string | null,
): Effect.Effect<void, Error> =>
  Effect.gen(function* () {
    yield* sql.unsafe(
      `UPDATE public.user_university
       SET main = FALSE
       WHERE user_id = $1 AND university_id <> $2 AND main = TRUE`,
      [userId, universityId],
    );
    yield* sql.unsafe(
      `INSERT INTO public.user_university (user_id, university_id, carnet, main, is_active)
       VALUES ($1, $2, $3, TRUE, TRUE)
       ON CONFLICT (user_id, university_id) DO UPDATE
         SET carnet = COALESCE(EXCLUDED.carnet, public.user_university.carnet),
             main = TRUE,
             is_active = TRUE,
             deactivated_at = NULL`,
      [userId, universityId, carnet],
    );
  });

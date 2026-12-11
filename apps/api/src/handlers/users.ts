import type { PgClient } from "@effect/sql-pg";

import * as Effect from "effect/Effect";
import { HttpApiBuilder } from "effect/http-api";
import * as Option from "effect/Option";

import type { FeedbackItem } from "../domain/Feedback";
import type { NotificationItem } from "../domain/Notifications";

import { ClaustrumApi } from "../api/index";
import {
  BadRequestError,
  checkAuth,
  checkRole,
  CurrentUser,
  InternalServerError,
  NotFoundError,
  type UserAcademicProfile,
  type UserAdminItem,
  type UserProfileResponse,
  type UserSortBy,
} from "../domain/Users";
import { toIsoString } from "../lib/date";
import { resolveEntryYear, validateStudentId } from "../lib/student-id";
import { Database, type SqlClient } from "../services/Database";
import {
  loadAffiliations,
  loadIdentityConfig,
  setMainAffiliation,
  upsertAffiliation,
} from "./usersSupport";

interface ProfileRow {
  readonly user_study_plan_id?: number | string | null;
  readonly study_plan_id?: number | string | null;
  readonly campus_id?: number | string | null;
  readonly entry_year?: number | string | null;
  readonly study_plan_name?: string | null;
  readonly campus_name?: string | null;
  readonly default_university_id?: number | string | null;
  readonly main_university_slug?: string | null;
  readonly university_id?: number | string | null;
  readonly academic_unit_id?: number | string | null;
  readonly term_id?: number | string | null;
  readonly carnet?: string | null;
  readonly [key: string]: unknown;
}

interface OnboardingStatusRow {
  readonly onboarding_dismissed_at?: unknown;
  readonly onboarding_completed_at?: unknown;
}

interface AcademicProfileRow {
  readonly user_id: string;
  readonly carnet: string | null;
  readonly default_university_id?: number | string | null;
  readonly university_id: number | string | null;
  readonly university_name: string | null;
  readonly campus_id: number | string | null;
  readonly campus_name: string | null;
  readonly academic_unit_id: number | string | null;
  readonly academic_unit_name: string | null;
  readonly study_plan_id: number | string | null;
  readonly study_plan_name: string | null;
  readonly user_study_plan_id: number | string | null;
  readonly entry_year: number | string | null;
  readonly term_id: number | string | null;
}

interface UserFeedbackDbRow {
  readonly id: number | string;
  readonly type: FeedbackItem["type"];
  readonly content: string;
  readonly is_reviewed: boolean;
  readonly created_at: unknown;
  readonly admin_notes: string | null;
}

interface UserNotificationDbRow {
  readonly id: string;
  readonly user_id: string | null;
  readonly university_id: number | string | null;
  readonly title: string;
  readonly message: string;
  readonly link: string | null;
  readonly is_read: boolean;
  readonly created_at: unknown;
}

interface UserDbRow {
  readonly id: string;
  readonly name: string;
  readonly email: string;
  readonly emailVerified: boolean;
  readonly image: string | null;
  readonly role: string | null;
  readonly banned: boolean | null;
  readonly banReason: string | null;
  readonly banExpires: unknown;
  readonly createdAt: unknown;
  readonly updatedAt: unknown;
  readonly total_count?: number | string;
}

export const UsersHandlers = HttpApiBuilder.group(ClaustrumApi, "users", (handlers) =>
  Effect.gen(function* () {
    const sql = (yield* Database) as unknown as PgClient.PgClient;

    return handlers
      .handle("me", () =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));

          const onboardingRows = yield* sql<OnboardingStatusRow>`
            SELECT onboarding_dismissed_at, onboarding_completed_at
            FROM public."user"
            WHERE id = ${user.id}
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          const profileRows = yield* sql<ProfileRow>`
            SELECT * FROM public.get_user_profile_with_context(${user.id})
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          const onboardingStatus = onboardingRows[0] ?? null;
          const profile = profileRows[0] ?? null;

          const affiliations = yield* loadAffiliations(sql as unknown as SqlClient, user.id).pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );
          const mainAffiliation = affiliations.find((a) => a.main) ?? null;
          const defaultUniversityId =
            profile?.default_university_id !== null && profile?.default_university_id !== undefined
              ? Number(profile.default_university_id)
              : (mainAffiliation?.universityId ?? null);

          const response: UserProfileResponse = {
            id: user.id,
            email: user.email,
            name: user.name,
            role: user.role ?? "user",
            banned: user.banned ?? false,
            session: null,
            user,
            onboardingStatus,
            profileContext: profile,
            defaultUniversityId,
            default_university_id: defaultUniversityId,
            affiliations,
            carnet: mainAffiliation?.carnet ?? profile?.carnet ?? null,
            ...(profile
              ? {
                  userStudyPlanId: Number(profile.user_study_plan_id),
                  studyPlanId: Number(profile.study_plan_id),
                  campusId: Number(profile.campus_id),
                  entryYear: Number(profile.entry_year),
                  studyPlanName: profile.study_plan_name ?? null,
                  campusName: profile.campus_name ?? null,
                  universityId: profile.university_id ? Number(profile.university_id) : null,
                  departmentId: profile.academic_unit_id ? Number(profile.academic_unit_id) : null,
                  academicUnitId: profile.academic_unit_id
                    ? Number(profile.academic_unit_id)
                    : null,
                  termId: profile.term_id ? Number(profile.term_id) : null,
                  carnet: profile.carnet ?? null,
                  user_study_plan_id: Number(profile.user_study_plan_id),
                  study_plan_id: Number(profile.study_plan_id),
                  campus_id: Number(profile.campus_id),
                  entry_year: Number(profile.entry_year),
                  study_plan_name: profile.study_plan_name ?? null,
                  campus_name: profile.campus_name ?? null,
                  academic_unit_id: profile.academic_unit_id
                    ? Number(profile.academic_unit_id)
                    : null,
                  term_id: profile.term_id ? Number(profile.term_id) : null,
                }
              : {}),
          };

          return response;
        }),
      )
      .handle("updateStudyPlan", ({ payload }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));

          const sqlClient = sql as unknown as SqlClient;
          yield* sql
            .withTransaction(
              Effect.gen(function* () {
                if (payload.studyPlanId === undefined || payload.campusId === undefined) {
                  if (payload.universityId === undefined) {
                    return yield* new BadRequestError({
                      error: "Debe indicar universityId o (studyPlanId, campusId)",
                    });
                  }
                  const universityRows = yield* sql<{
                    id: number | string;
                    is_active: boolean;
                  }>`
                    SELECT id, is_active FROM public.university WHERE id = ${payload.universityId}
                  `;
                  if (universityRows.length === 0) {
                    return yield* new BadRequestError({
                      error: "La universidad indicada no existe",
                    });
                  }
                  if (!universityRows[0].is_active) {
                    return yield* new BadRequestError({
                      error: "La universidad indicada está inactiva",
                    });
                  }
                  const carnet = payload.carnet?.trim() ? payload.carnet.trim() : null;
                  if (payload.carnet !== undefined) {
                    // Carnet-only update for an existing affiliation: validate
                    // against that university's identity config and leave the
                    // main affiliation untouched. A null carnet clears it.
                    if (carnet) {
                      const config = yield* loadIdentityConfig(sqlClient, payload.universityId);
                      const carnetError = validateStudentId(carnet, config);
                      if (carnetError) {
                        return yield* new BadRequestError({ error: carnetError });
                      }
                    }
                    const updated = yield* sql<{ id: number | string }>`
                      UPDATE public.user_university
                      SET carnet = ${carnet}
                      WHERE user_id = ${user.id} AND university_id = ${payload.universityId}
                      RETURNING id
                    `;
                    if (updated.length === 0) {
                      return yield* new BadRequestError({
                        error: "La afiliación indicada no existe para el usuario",
                      });
                    }
                    if (payload.entryYear !== undefined && payload.entryYear !== null) {
                      // Applies to the user's active plan(s) of this university;
                      // ignored when the user has none there.
                      yield* sql`
                        UPDATE public.user_study_plan usp
                        SET entry_year = ${payload.entryYear}
                        WHERE usp.user_id = ${user.id}
                          AND usp.is_active = TRUE
                          AND usp.study_plan_id IN (
                            SELECT sp.id
                            FROM public.study_plan sp
                            JOIN public.academic_unit au ON au.id = sp.academic_unit_id
                            WHERE au.university_id = ${payload.universityId}
                          )
                      `;
                    }
                  } else {
                    // Set-main only (no carnet key in payload).
                    yield* setMainAffiliation(sqlClient, user.id, payload.universityId, carnet);
                  }
                  return;
                }

                const planRows = yield* sql<{
                  university_id: number | string;
                  academic_unit_id: number | string;
                }>`
                  SELECT au.university_id, sp.academic_unit_id
                  FROM public.study_plan sp
                  JOIN public.academic_unit au ON au.id = sp.academic_unit_id
                  WHERE sp.id = ${payload.studyPlanId}
                `;
                if (planRows.length === 0) {
                  return yield* new BadRequestError({
                    error: "El plan de estudios indicado no existe",
                  });
                }
                const universityId = Number(planRows[0].university_id);
                if (payload.universityId !== undefined && payload.universityId !== universityId) {
                  return yield* new BadRequestError({
                    error: "La universidad indicada no corresponde al plan de estudios",
                  });
                }
                const campusRows = yield* sql<{ university_id: number | string }>`
                  SELECT university_id FROM public.campus WHERE id = ${payload.campusId}
                `;
                if (campusRows.length === 0) {
                  return yield* new BadRequestError({
                    error: "El campus indicado no existe",
                  });
                }
                if (Number(campusRows[0].university_id) !== universityId) {
                  return yield* new BadRequestError({
                    error: "El campus indicado no pertenece a la universidad del plan de estudios",
                  });
                }

                const carnet = payload.carnet?.trim() ? payload.carnet.trim() : null;
                let entryYear = payload.entryYear ?? null;
                if (carnet) {
                  const config = yield* loadIdentityConfig(sqlClient, universityId);
                  const carnetError = validateStudentId(carnet, config);
                  if (carnetError) {
                    return yield* new BadRequestError({ error: carnetError });
                  }
                  entryYear = resolveEntryYear(entryYear, carnet, config);
                }

                yield* upsertAffiliation(sqlClient, user.id, universityId, carnet);

                yield* sql`
                  INSERT INTO public.user_study_plan (user_id, study_plan_id, campus_id, entry_year, is_active)
                  VALUES (${user.id}, ${payload.studyPlanId}, ${payload.campusId}, ${entryYear ?? new Date().getFullYear()}, true)
                  ON CONFLICT (user_id, study_plan_id, campus_id)
                  DO UPDATE SET
                    entry_year = COALESCE(${entryYear}, public.user_study_plan.entry_year),
                    is_active = TRUE
                `;
              }),
            )
            .pipe(
              Effect.mapError((e) =>
                e instanceof BadRequestError
                  ? e
                  : new InternalServerError({
                      error: `Failed to update study plan: ${e.message}`,
                    }),
              ),
            );

          return { success: true };
        }),
      )
      .handle("submitOnboarding", ({ payload }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));

          const sqlClient = sql as unknown as SqlClient;
          yield* sql
            .withTransaction(
              Effect.gen(function* () {
                if (payload.universityId === undefined || payload.universityId === null) {
                  return yield* new BadRequestError({
                    error: "La universidad es requerida para completar el onboarding",
                  });
                }
                const planRows = yield* sql<{
                  university_id: number | string;
                  academic_unit_id: number | string;
                }>`
                  SELECT au.university_id, sp.academic_unit_id
                  FROM public.study_plan sp
                  JOIN public.academic_unit au ON au.id = sp.academic_unit_id
                  WHERE sp.id = ${payload.studyPlanId}
                `;
                if (planRows.length === 0) {
                  return yield* new BadRequestError({
                    error: "El plan de estudios indicado no existe",
                  });
                }
                const universityId = Number(planRows[0].university_id);
                if (universityId !== payload.universityId) {
                  return yield* new BadRequestError({
                    error: "La universidad indicada no corresponde al plan de estudios",
                  });
                }
                if (Number(planRows[0].academic_unit_id) !== payload.academicUnitId) {
                  return yield* new BadRequestError({
                    error: "La unidad académica indicada no corresponde al plan de estudios",
                  });
                }
                const campusRows = yield* sql<{ university_id: number | string }>`
                  SELECT university_id FROM public.campus WHERE id = ${payload.campusId}
                `;
                if (campusRows.length === 0) {
                  return yield* new BadRequestError({
                    error: "El campus indicado no existe",
                  });
                }
                if (Number(campusRows[0].university_id) !== universityId) {
                  return yield* new BadRequestError({
                    error: "El campus indicado no pertenece a la universidad del plan de estudios",
                  });
                }

                const carnet = payload.carnet?.trim() ? payload.carnet.trim() : null;
                let entryYear = payload.entryYear ?? null;
                if (carnet) {
                  const config = yield* loadIdentityConfig(sqlClient, universityId);
                  const carnetError = validateStudentId(carnet, config);
                  if (carnetError) {
                    return yield* new BadRequestError({ error: carnetError });
                  }
                  entryYear = resolveEntryYear(entryYear, carnet, config);
                }

                yield* upsertAffiliation(sqlClient, user.id, universityId, carnet);

                yield* sql`
                  INSERT INTO public.user_study_plan (user_id, study_plan_id, campus_id, entry_year, is_active)
                  VALUES (${user.id}, ${payload.studyPlanId}, ${payload.campusId}, ${entryYear ?? new Date().getFullYear()}, true)
                  ON CONFLICT (user_id, study_plan_id, campus_id)
                  DO UPDATE SET
                    entry_year = COALESCE(${entryYear}, public.user_study_plan.entry_year),
                    is_active = TRUE
                `;

                yield* sql`
                UPDATE public."user" SET onboarding_completed_at = NOW() WHERE id = ${user.id}
              `;
              }),
            )
            .pipe(
              Effect.mapError((e) =>
                e instanceof BadRequestError
                  ? e
                  : new InternalServerError({
                      error: `Failed to submit onboarding: ${e.message}`,
                    }),
              ),
            );

          return { success: true };
        }),
      )
      .handle("dismissOnboarding", () =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));

          const res = yield* sql<{ id: string }>`
            UPDATE public."user"
            SET onboarding_dismissed_at = NOW()
            WHERE id = ${user.id}
            RETURNING id
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (res.length === 0) {
            return yield* new NotFoundError({ error: "User profile not found" });
          }

          return { success: true };
        }),
      )
      .handle("listUsers", ({ query }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));
          yield* checkRole(user, ["admin"]);

          const searchTerm = query.search?.trim() ? query.search.trim() : null;
          const roleTerm = query.role ?? null;
          const bannedBool = query.banned !== undefined ? query.banned === "true" : null;
          const limit = query.limit ?? 20;
          const offset = query.offset ?? 0;

          const sortColumns: Record<UserSortBy, string> = {
            name: '"name"',
            email: '"email"',
            role: '"role"',
            banned: '"banned"',
            createdAt: '"createdAt"',
            updatedAt: '"updatedAt"',
          };
          const sortColumn = sortColumns[query.sortBy ?? "createdAt"];
          const sortDirection =
            query.sortDesc === false || query.sortDesc === "false" ? "ASC" : "DESC";

          const rows = yield* sql
            .unsafe<UserDbRow>(
              `SELECT id, name, email, "emailVerified", image, role, banned, "banReason", "banExpires", "createdAt", "updatedAt",
                    COUNT(*) OVER()::bigint AS total_count
             FROM better_auth."user"
             WHERE ($1::text IS NULL OR name ILIKE '%' || $1 || '%' OR email ILIKE '%' || $1 || '%')
               AND ($2::text IS NULL OR role = $2)
               AND ($3::boolean IS NULL OR banned = $3)
             ORDER BY ${sortColumn} ${sortDirection}, "createdAt" DESC, "id" ASC
             LIMIT $4 OFFSET $5`,
              [searchTerm, roleTerm, bannedBool, limit, offset],
            )
            .pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

          const total = rows[0]?.total_count ? Number(rows[0].total_count) : 0;
          const users: UserAdminItem[] = rows.map((r) => ({
            id: r.id,
            name: r.name,
            email: r.email,
            emailVerified: Boolean(r.emailVerified),
            image: r.image ?? null,
            role: r.role ?? null,
            banned: r.banned !== null ? Boolean(r.banned) : null,
            banReason: r.banReason ?? null,
            banExpires: toIsoString(r.banExpires),
            createdAt: toIsoString(r.createdAt) ?? "",
            updatedAt: toIsoString(r.updatedAt) ?? "",
          }));

          return { users, total };
        }),
      )
      .handle("getUserById", ({ params }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));
          yield* checkRole(user, ["admin"]);

          const rows = yield* sql<UserDbRow>`
            SELECT id, name, email, "emailVerified", image, role, banned, "banReason", "banExpires", "createdAt", "updatedAt"
            FROM better_auth."user"
            WHERE id = ${params.id}
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (rows.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          const r = rows[0];
          return {
            id: r.id,
            name: r.name,
            email: r.email,
            emailVerified: Boolean(r.emailVerified),
            image: r.image ?? null,
            role: r.role ?? null,
            banned: r.banned !== null ? Boolean(r.banned) : null,
            banReason: r.banReason ?? null,
            banExpires: toIsoString(r.banExpires),
            createdAt: toIsoString(r.createdAt) ?? "",
            updatedAt: toIsoString(r.updatedAt) ?? "",
          };
        }),
      )
      .handle("updateUserRole", ({ params, payload }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));
          yield* checkRole(user, ["admin"]);

          const userRows = yield* sql<{ role: string | null }>`
            SELECT role FROM better_auth."user" WHERE id = ${params.id}
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (userRows.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          const currentRole = userRows[0].role;
          if (currentRole === "admin" && payload.role !== "admin") {
            const adminCountRes = yield* sql<{ count: number }>`
              SELECT COUNT(*)::int AS count
              FROM better_auth."user"
              WHERE role = 'admin' AND banned = false
            `.pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            if ((adminCountRes[0]?.count ?? 0) <= 1) {
              return yield* new BadRequestError({
                error: "No se puede remover el último administrador activo",
              });
            }
          }

          yield* sql`
            UPDATE better_auth."user"
            SET role = ${payload.role}, "updatedAt" = NOW()
            WHERE id = ${params.id}
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          return { success: true };
        }),
      )
      .handle("banUser", ({ params, payload }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));
          yield* checkRole(user, ["admin"]);

          const userRows = yield* sql<{ role: string | null }>`
            SELECT role FROM better_auth."user" WHERE id = ${params.id}
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (userRows.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          if (userRows[0].role === "admin") {
            const adminCountRes = yield* sql<{ count: number }>`
              SELECT COUNT(*)::int AS count
              FROM better_auth."user"
              WHERE role = 'admin' AND banned = false
            `.pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            if ((adminCountRes[0]?.count ?? 0) <= 1) {
              return yield* new BadRequestError({
                error: "No se puede suspender al único administrador activo",
              });
            }
          }

          const banExpires = payload.expiresInSeconds
            ? new Date(Date.now() + payload.expiresInSeconds * 1000)
            : null;
          const reason = payload.reason ?? null;

          yield* sql
            .withTransaction(
              Effect.gen(function* () {
                yield* sql`
                UPDATE better_auth."user"
                SET banned = true, "banReason" = ${reason}, "banExpires" = ${banExpires}, "updatedAt" = NOW()
                WHERE id = ${params.id}
              `;
                yield* sql`
                DELETE FROM better_auth."session" WHERE "userId" = ${params.id}
              `;
              }),
            )
            .pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Failed to ban user: ${e.message}`,
                  }),
              ),
            );

          return { success: true };
        }),
      )
      .handle("unbanUser", ({ params }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));
          yield* checkRole(user, ["admin"]);

          const res = yield* sql<{ id: string }>`
            UPDATE better_auth."user"
            SET banned = false, "banReason" = null, "banExpires" = null, "updatedAt" = NOW()
            WHERE id = ${params.id}
            RETURNING id
          `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (res.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          return { success: true };
        }),
      )
      .handle("deleteUser", ({ params }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = yield* checkAuth(Option.getOrNull(userOption));
          yield* checkRole(user, ["admin"]);

          if (user.id === params.id) {
            const adminCountRes = yield* sql<{ count: number }>`
              SELECT COUNT(*)::int AS count
              FROM better_auth."user"
              WHERE role = 'admin' AND banned = false
            `.pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            if ((adminCountRes[0]?.count ?? 0) <= 1) {
              return yield* new BadRequestError({
                error: "No se puede eliminar a uno mismo si es el único administrador",
              });
            }

            yield* sql`
              DELETE FROM better_auth."user" WHERE id = ${params.id}
            `.pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            return { success: true };
          }

          const res = yield* sql<{ id: string }>`
          DELETE FROM better_auth."user" WHERE id = ${params.id} RETURNING id
        `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (res.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          return { success: true };
        }),
      )
      .handle("updateUserVerification", ({ params, payload }) =>
        Effect.gen(function* () {
          const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
          yield* checkRole(user, ["admin"]);

          const res = yield* sql<{ id: string }>`
            UPDATE better_auth."user"
            SET "emailVerified" = ${payload.verified}, "updatedAt" = NOW()
            WHERE id = ${params.id}::uuid
            RETURNING id
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );

          if (res.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          return { success: true };
        }),
      )
      .handle("getUserAcademicProfile", ({ params }) =>
        Effect.gen(function* () {
          const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
          yield* checkRole(user, ["admin"]);

          const exists = yield* sql<{ id: string }>`
            SELECT id FROM better_auth."user" WHERE id = ${params.id}::uuid
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );
          if (exists.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          const rows = yield* sql<AcademicProfileRow>`
            SELECT * FROM public.get_user_profile_with_context(${params.id}::uuid)
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );
          const flags = yield* sql<OnboardingStatusRow>`
            SELECT onboarding_dismissed_at, onboarding_completed_at
            FROM public."user"
            WHERE id = ${params.id}::uuid
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );

          const affiliations = yield* loadAffiliations(sql as unknown as SqlClient, params.id).pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );
          const mainAffiliation = affiliations.find((a) => a.main) ?? null;

          const r = rows[0];
          const toNumber = (value: number | string | null) =>
            value === null || value === undefined ? null : Number(value);
          const defaultUniversityId =
            toNumber(r?.default_university_id ?? null) ?? mainAffiliation?.universityId ?? null;
          const profile: UserAcademicProfile = {
            user_id: r?.user_id ?? params.id,
            carnet: mainAffiliation?.carnet ?? r?.carnet ?? null,
            default_university_id: defaultUniversityId,
            defaultUniversityId,
            affiliations,
            university_id: toNumber(r?.university_id ?? null),
            university_name: r?.university_name ?? null,
            campus_id: toNumber(r?.campus_id ?? null),
            campus_name: r?.campus_name ?? null,
            academic_unit_id: toNumber(r?.academic_unit_id ?? null),
            academic_unit_name: r?.academic_unit_name ?? null,
            study_plan_id: toNumber(r?.study_plan_id ?? null),
            study_plan_name: r?.study_plan_name ?? null,
            user_study_plan_id: toNumber(r?.user_study_plan_id ?? null),
            entry_year: toNumber(r?.entry_year ?? null),
            term_id: toNumber(r?.term_id ?? null),
            onboarding_completed_at: toIsoString(flags[0]?.onboarding_completed_at),
            onboarding_dismissed_at: toIsoString(flags[0]?.onboarding_dismissed_at),
          };
          return profile;
        }),
      )
      .handle("updateUserAcademicProfile", ({ params, payload }) =>
        Effect.gen(function* () {
          const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
          yield* checkRole(user, ["admin"]);

          const exists = yield* sql<{ id: string }>`
            SELECT id FROM better_auth."user" WHERE id = ${params.id}::uuid
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );
          if (exists.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          const sqlClient = sql as unknown as SqlClient;
          yield* sql
            .withTransaction(
              Effect.gen(function* () {
                let universityId = payload.universityId ?? null;
                let entryYear = payload.entryYear ?? null;

                if (payload.studyPlanId !== undefined && payload.campusId !== undefined) {
                  const planRows = yield* sql<{
                    university_id: number | string;
                  }>`
                    SELECT au.university_id
                    FROM public.study_plan sp
                    JOIN public.academic_unit au ON au.id = sp.academic_unit_id
                    WHERE sp.id = ${payload.studyPlanId}
                  `;
                  if (planRows.length === 0) {
                    return yield* new BadRequestError({
                      error: "El plan de estudios indicado no existe",
                    });
                  }
                  const planUniversityId = Number(planRows[0].university_id);
                  if (universityId !== null && universityId !== planUniversityId) {
                    return yield* new BadRequestError({
                      error: "La universidad indicada no corresponde al plan de estudios",
                    });
                  }
                  universityId = planUniversityId;

                  const campusRows = yield* sql<{ university_id: number | string }>`
                    SELECT university_id FROM public.campus WHERE id = ${payload.campusId}
                  `;
                  if (
                    campusRows.length === 0 ||
                    Number(campusRows[0].university_id) !== universityId
                  ) {
                    return yield* new BadRequestError({
                      error:
                        "El campus indicado no pertenece a la universidad del plan de estudios",
                    });
                  }

                  yield* sql`
                    INSERT INTO public.user_study_plan
                      (user_id, study_plan_id, campus_id, entry_year, is_active)
                    VALUES (
                      ${params.id}::uuid,
                      ${payload.studyPlanId},
                      ${payload.campusId},
                      ${entryYear ?? new Date().getFullYear()},
                      true
                    )
                    ON CONFLICT (user_id, study_plan_id, campus_id)
                    DO UPDATE SET
                      entry_year = COALESCE(${entryYear}, public.user_study_plan.entry_year),
                      is_active = TRUE
                  `;
                }

                if (payload.carnet !== undefined) {
                  const carnet = payload.carnet?.trim() ? payload.carnet.trim() : null;
                  if (universityId === null) {
                    const affiliations = yield* loadAffiliations(sqlClient, params.id);
                    universityId = affiliations.find((a) => a.main)?.universityId ?? null;
                  }
                  if (carnet && universityId !== null) {
                    const config = yield* loadIdentityConfig(sqlClient, universityId);
                    const carnetError = validateStudentId(carnet, config);
                    if (carnetError) {
                      return yield* new BadRequestError({ error: carnetError });
                    }
                    entryYear = resolveEntryYear(entryYear, carnet, config);
                  }
                  if (universityId !== null) {
                    yield* upsertAffiliation(sqlClient, params.id, universityId, carnet);
                  }
                }
              }),
            )
            .pipe(
              Effect.mapError((e) =>
                e instanceof BadRequestError
                  ? e
                  : new InternalServerError({
                      error: `Failed to update profile: ${e.message}`,
                    }),
              ),
            );

          return { success: true };
        }),
      )
      .handle("getUserFeedback", ({ params }) =>
        Effect.gen(function* () {
          const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
          yield* checkRole(user, ["admin"]);

          const rows = yield* sql<UserFeedbackDbRow>`
            SELECT id, type, content, is_reviewed, created_at, admin_notes
            FROM public.user_feedback
            WHERE user_id = ${params.id}::uuid
            ORDER BY created_at DESC
            LIMIT 50
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );

          return rows.map((r): FeedbackItem => ({
            id: Number(r.id),
            type: r.type,
            content: r.content,
            is_reviewed: Boolean(r.is_reviewed),
            created_at: toIsoString(r.created_at) ?? "",
            user_id: params.id,
            admin_notes: r.admin_notes ?? null,
          }));
        }),
      )
      .handle("getUserNotifications", ({ params }) =>
        Effect.gen(function* () {
          const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
          yield* checkRole(user, ["admin"]);

          const rows = yield* sql<UserNotificationDbRow>`
            SELECT id, user_id, university_id, title, message, link, is_read, created_at
            FROM public.notifications
            WHERE user_id = ${params.id}::uuid
            ORDER BY created_at DESC
            LIMIT 50
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );

          return rows.map((r): NotificationItem => ({
            id: r.id,
            user_id: r.user_id,
            university_id: r.university_id === null ? null : Number(r.university_id),
            universityId: r.university_id === null ? null : Number(r.university_id),
            title: r.title,
            message: r.message,
            link: r.link ?? null,
            is_read: Boolean(r.is_read),
            created_at: toIsoString(r.created_at) ?? "",
          }));
        }),
      )
      .handle("sendUserNotification", ({ params, payload }) =>
        Effect.gen(function* () {
          const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
          yield* checkRole(user, ["admin"]);

          const exists = yield* sql<{ id: string }>`
            SELECT id FROM better_auth."user" WHERE id = ${params.id}::uuid
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );
          if (exists.length === 0) {
            return yield* new NotFoundError({ error: "User not found" });
          }

          yield* sql`
            INSERT INTO public.notifications (user_id, title, message, link)
            VALUES (${params.id}::uuid, ${payload.title}, ${payload.message}, ${payload.link ?? null})
          `.pipe(
            Effect.mapError(
              (e) => new InternalServerError({ error: `Database error: ${e.message}` }),
            ),
          );

          return { success: true };
        }),
      );
  }),
);

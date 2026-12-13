import { Effect, Option } from "effect";
import { HttpServerRequest } from "effect/http";
import { HttpApiBuilder } from "effect/http-api";

import type { SqlClient } from "../services/Database";

import { ClaustrumApi } from "../api/index";
import { type AuthUser, CurrentApiKey, CurrentUser, requireApiKeyWrite } from "../domain/Auth";
import { classifyReviewComment } from "../domain/reviewQuality";
import {
  ApiEnv,
  canonicalizeReviewCreatedAt,
  type CreateReviewPayload,
  type CreateReviewResponse,
  type ListReviewsQuery,
  type ModerateReviewResponse,
  type PublicReviewItem,
  type ReviewDetail,
  type ReviewReactionResponse,
  type ReviewReportResponse,
  ReviewBadRequest,
  ReviewForbidden,
  ReviewInternalServerError,
  ReviewNotFound,
  ReviewUnauthorized,
  type SuccessResponse,
} from "../domain/Reviews";
import { WriteValidationError } from "../domain/Writes";
import { toIsoString } from "../lib/date";
import { verifyTurnstileToken } from "../lib/security";
import { Database } from "../services/Database";
import {
  resolveCourseCodes,
  resolveProfessor,
  resolveTermId,
  universityIdForTerm,
} from "./referenceSupport";
import { loadDefaultUniversityId } from "./usersSupport";
import { runBatch } from "./writeSupport";

function isRealProfessorName(fullName: string): boolean {
  const name = fullName.trim();
  if (name.length < 2) return false;
  if (/^(\?|\.|\s)+$/.test(name)) return false;
  if (/profesor|profesora|docente|por designar|sin asignar|staff/i.test(name)) return false;
  return true;
}

interface RawReviewRow {
  review_id: number | string;
  professor_id: string;
  courses: unknown;
  comment: string;
  ease_score: number | string;
  quality_score: number | string;
  clarity_score: number | string;
  fairness_score: number | string;
  attendance_required: boolean;
  grade_received: number | string | null;
  engagement_level: number;
  tags: string[] | null;
  status: string;
  created_at: unknown;
  like_count: number | string | null;
  dislike_count: number | string | null;
  my_reaction: "like" | "dislike" | null;
  total_count: number | string | null;
}

interface RawReviewDetailRow extends RawReviewRow {
  professor_name: string;
  reviewed_at: unknown;
  moderation_note: string | null;
  is_active: boolean | null;
}

interface InsertedReviewRow {
  id: number | string;
  status: string;
  created_at: unknown;
  is_active: boolean | null;
  inserted: boolean;
}

interface ExistingReviewRow {
  id: number | string;
  status: string;
  created_at: unknown;
  is_active: boolean | null;
  inserted?: boolean;
}

const hasModeratorRole = (user: AuthUser): boolean => {
  const roles = (user.role ?? "user").split(",").map((role) => role.trim());
  return roles.some((role) => role === "admin" || role === "moderator");
};

/**
 * Replicates the Python `str(value)` formatting used by the review importer so
 * both paths generate the same `content_hash`.
 *
 * Content-hash identity (legacy-compatible, do not reorder):
 *   professorId | createdAt | comment | qualityScore | easeScore |
 *   gradeReceived | tags (payload order) | courseIds (sorted)
 *
 * `createdAt` participates only when the caller supplies it, after
 * canonicalization to UTC whole seconds (`canonicalizeReviewCreatedAt`); when
 * absent it contributes "" (the historical session path). Fields deliberately
 * EXCLUDED from identity, because the legacy importer hashes never included
 * them and changing the field set would invalidate every stored hash and
 * re-import duplicates: clarityScore, fairnessScore, attendanceRequired,
 * engagementLevel, academicTermId/term, and professorName (resolved to the
 * professor id above). Two submissions differing only in an excluded field
 * therefore deduplicate to the first stored row.
 */
const pythonFloat = (value: number): string => {
  if (value === 0) return "";
  return Number.isInteger(value) ? value.toFixed(1) : String(value);
};

const pythonText = (value: string | number | null | undefined): string => {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return value === 0 ? "" : String(value);
  return value;
};

interface ContentHashInput {
  professorId: number;
  createdAt: string | null;
  comment: string;
  qualityScore: number;
  easeScore: number;
  gradeReceived: string | number | null | undefined;
  tags: readonly string[];
  courseIds: readonly number[];
}

const sha256Hex = (value: string): Effect.Effect<string, Error> =>
  Effect.tryPromise({
    try: async () => {
      const bytes = new TextEncoder().encode(value);
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      return Array.from(new Uint8Array(digest))
        .map((byte) => byte.toString(16).padStart(2, "0"))
        .join("");
    },
    catch: (error) => (error instanceof Error ? error : new Error(String(error))),
  });

const buildContentHash = (input: ContentHashInput): Effect.Effect<string, Error> => {
  const courseIds = input.courseIds.map((id) => String(id)).sort();
  const payload = [
    String(input.professorId),
    input.createdAt ?? "",
    input.comment,
    pythonFloat(input.qualityScore),
    pythonFloat(input.easeScore),
    pythonText(input.gradeReceived),
    input.tags.map((tag) => String(tag)).join(","),
    courseIds.join(","),
  ].join("|");

  return sha256Hex(payload);
};

export const ReviewsApiHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "reviews",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    const requireModeratorSession = (): Effect.Effect<
      AuthUser,
      ReviewUnauthorized | ReviewForbidden
    > =>
      Effect.gen(function* () {
        const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
        if (apiKey) {
          return yield* Effect.fail(
            new ReviewForbidden({
              error: "Las llaves de API no pueden moderar reseñas",
            }),
          );
        }

        const user = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));
        if (!user) {
          return yield* Effect.fail(new ReviewUnauthorized({ error: "No autorizado" }));
        }
        if (user.banned) {
          return yield* Effect.fail(
            new ReviewForbidden({
              error: "Cuenta suspendida",
              reason: user.banReason ?? null,
            }),
          );
        }
        if (!hasModeratorRole(user)) {
          return yield* Effect.fail(
            new ReviewForbidden({
              error: "Acceso denegado: permisos insuficientes",
            }),
          );
        }
        return user;
      });

    return handlers.handleAll({
      list: ({ query }: { query: ListReviewsQuery }) =>
        Effect.gen(function* () {
          const userOpt = yield* Effect.serviceOption(CurrentUser);
          const user = userOpt._tag === "Some" ? userOpt.value : undefined;

          if (user?.banned) {
            return yield* Effect.fail(
              new ReviewForbidden({
                error: "Cuenta suspendida",
                reason: user.banReason ?? null,
              }),
            );
          }

          const singleCourseIds = query.courseId !== undefined ? [query.courseId] : [];
          const rawMultiIds = query.courseIds === undefined ? [] : query.courseIds;
          const multiCourseIds = Array.isArray(rawMultiIds) ? rawMultiIds : [rawMultiIds];
          const uniqueCourseIds = Array.from(
            new Set([...singleCourseIds, ...multiCourseIds]),
          ).slice(0, 100);
          const courseIds = uniqueCourseIds.length > 0 ? uniqueCourseIds : null;

          const professorNumericId = Number(query.professorId);
          const universityRows =
            Number.isInteger(professorNumericId) && professorNumericId > 0
              ? yield* sql
                  .unsafe<{ university_id: number | string }>(
                    "SELECT university_id FROM public.professor WHERE id = $1",
                    [professorNumericId],
                  )
                  .pipe(Effect.orDie)
              : [];
          const universityId = universityRows[0] ? Number(universityRows[0].university_id) : null;

          const rows = yield* sql
            .unsafe<RawReviewRow>(
              "SELECT * FROM public.get_professor_reviews_public($1, $2, $3, $4, $5, $6)",
              [
                query.professorId,
                query.limit,
                query.offset,
                user?.id ?? null,
                courseIds,
                universityId,
              ],
            )
            .pipe(Effect.orDie);

          return (rows as readonly RawReviewRow[]).map((r: RawReviewRow): PublicReviewItem => ({
            review_id: Number(r.review_id),
            professor_id: r.professor_id,
            courses: r.courses ?? [],
            comment: r.comment,
            ease_score:
              r.ease_score !== null && r.ease_score !== undefined ? Number(r.ease_score) : null,
            quality_score:
              r.quality_score !== null && r.quality_score !== undefined
                ? Number(r.quality_score)
                : null,
            clarity_score:
              r.clarity_score !== null && r.clarity_score !== undefined
                ? Number(r.clarity_score)
                : null,
            fairness_score:
              r.fairness_score !== null && r.fairness_score !== undefined
                ? Number(r.fairness_score)
                : null,
            attendance_required:
              r.attendance_required !== null && r.attendance_required !== undefined
                ? Boolean(r.attendance_required)
                : null,
            grade_received:
              r.grade_received !== null && r.grade_received !== undefined
                ? String(r.grade_received)
                : null,
            engagement_level:
              r.engagement_level !== null && r.engagement_level !== undefined
                ? Number(r.engagement_level)
                : null,
            tags: r.tags ?? [],
            status: r.status,
            created_at: toIsoString(r.created_at) ?? "",
            like_count: Number(r.like_count ?? 0),
            dislike_count: Number(r.dislike_count ?? 0),
            my_reaction: r.my_reaction ?? null,
            total_count: Number(r.total_count ?? 0),
          }));
        }),

      create: ({ payload }) =>
        Effect.gen(function* () {
          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          const isBatch = Array.isArray(payload);

          if (apiKey) {
            yield* requireApiKeyWrite("reviews");
          } else {
            if (isBatch) {
              return yield* Effect.fail(
                new ReviewForbidden({
                  error: "Las reseñas por lote requieren una llave de API con reviews:write",
                }),
              );
            }

            const user = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));
            if (user?.banned) {
              return yield* Effect.fail(
                new ReviewForbidden({
                  error: "Cuenta suspendida",
                  reason: user.banReason ?? null,
                }),
              );
            }

            const turnstileToken = (payload as CreateReviewPayload).turnstileToken;
            if (!turnstileToken) {
              return yield* Effect.fail(
                new ReviewBadRequest({ error: "Falta el token anti-spam" }),
              );
            }

            const envOpt = yield* Effect.serviceOption(ApiEnv);
            if (envOpt._tag === "None" || !envOpt.value.TURNSTILE_SECRET_KEY) {
              return yield* Effect.fail(
                new ReviewInternalServerError({
                  error: "Missing Turnstile secret configuration",
                }),
              );
            }

            const reqOpt = yield* Effect.serviceOption(HttpServerRequest.HttpServerRequest);
            const remoteIp =
              reqOpt._tag === "Some" ? (reqOpt.value.headers["cf-connecting-ip"] ?? null) : null;

            const isHuman = yield* Effect.tryPromise({
              try: () => verifyTurnstileToken(turnstileToken, envOpt.value, remoteIp),
              catch: () => new ReviewBadRequest({ error: "Invalid anti-spam token" }),
            });

            if (!isHuman) {
              return yield* Effect.fail(new ReviewBadRequest({ error: "Invalid anti-spam token" }));
            }
          }

          const createOne = (item: CreateReviewPayload) =>
            Effect.gen(function* () {
              const rawProfessorId = item.professorId;
              const professorId =
                rawProfessorId === null || rawProfessorId === undefined
                  ? undefined
                  : typeof rawProfessorId === "number"
                    ? rawProfessorId
                    : Number(rawProfessorId);

              if (
                professorId !== undefined &&
                (!Number.isInteger(professorId) || professorId <= 0)
              ) {
                return yield* Effect.fail(
                  new WriteValidationError({
                    error: "Profesor inválido",
                    path: "professorId",
                  }),
                );
              }

              const professorName = item.professorName?.trim() || undefined;
              if (professorId === undefined && !professorName) {
                return yield* Effect.fail(
                  new WriteValidationError({
                    error: "Debe indicar professorId o professorName",
                  }),
                );
              }

              // Scope resolution: professor id anchor first, then the term
              // anchor, then the caller's default (main) affiliation.
              let scopeUniversityId: number | null = null;
              if (professorId !== undefined) {
                const byId = yield* resolveProfessor(sql, { professorId }).pipe(
                  Effect.mapError((e) => e),
                );
                scopeUniversityId = byId.universityId;
              } else if (item.academicTermId) {
                scopeUniversityId = yield* universityIdForTerm(sql, item.academicTermId);
              } else {
                const currentUser = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));
                if (currentUser) {
                  scopeUniversityId = yield* loadDefaultUniversityId(sql, currentUser.id);
                }
              }

              const professor = yield* resolveProfessor(
                sql,
                { professorId, professorName },
                scopeUniversityId,
              );
              if (!isRealProfessorName(professor.fullName)) {
                return yield* Effect.fail(
                  new WriteValidationError({
                    error: "Professor is not eligible for reviews",
                    path: "professorId",
                  }),
                );
              }

              if (item.courseCodes.length > 50) {
                return yield* Effect.fail(
                  new WriteValidationError({
                    error: "Demasiados cursos en la reseña",
                    path: "courseCodes",
                  }),
                );
              }
              if (item.tags.length > 25) {
                return yield* Effect.fail(
                  new WriteValidationError({
                    error: "Demasiadas etiquetas en la reseña",
                    path: "tags",
                  }),
                );
              }

              const courses = yield* resolveCourseCodes(
                sql,
                item.courseCodes,
                professor.universityId,
              );

              let academicTermId = item.academicTermId ?? null;
              if (item.term) {
                academicTermId = yield* resolveTermId(sql, item.term, professor.universityId);
              } else if (academicTermId !== null) {
                const termUniversityId = yield* universityIdForTerm(sql, academicTermId);
                if (termUniversityId !== professor.universityId) {
                  return yield* Effect.fail(
                    new WriteValidationError({
                      error: "El periodo académico no pertenece a la universidad del profesor",
                      path: "academicTermId",
                    }),
                  );
                }
              }

              if (!apiKey && academicTermId !== null) {
                const termCheckRows = yield* sql.unsafe<{ exists: boolean }>(
                  `SELECT EXISTS (
                     SELECT 1
                     FROM public.course_offering_group_professor cogp
                     JOIN public.course_offering_group cog ON cog.id = cogp.course_offering_group_id
                     JOIN public.course_offering co ON co.id = cog.course_offering_id
                     WHERE cogp.professor_id = $1
                       AND co.academic_term_id = $2
                   ) AS exists`,
                  [professor.id, academicTermId],
                );
                if (!termCheckRows[0]?.exists) {
                  return yield* Effect.fail(
                    new WriteValidationError({
                      error: "Professor has no offering records for that academic term",
                      path: "academicTermId",
                    }),
                  );
                }
              }

              // Canonicalize on every write path so the same instant submitted
              // by a session or an API key (any spelling/offset) hashes once.
              const canonicalCreatedAt = canonicalizeReviewCreatedAt(item.createdAt ?? null);
              if (!canonicalCreatedAt.ok) {
                return yield* Effect.fail(
                  new WriteValidationError({
                    error: canonicalCreatedAt.error,
                    path: "createdAt",
                  }),
                );
              }
              const createdAt = canonicalCreatedAt.value;

              const contentHash = yield* buildContentHash({
                professorId: professor.id,
                createdAt,
                comment: item.comment,
                qualityScore: item.qualityScore,
                easeScore: item.easeScore,
                gradeReceived: item.gradeReceived,
                tags: item.tags,
                courseIds: courses.map((course) => course.id),
              });

              const gradeReceived =
                item.gradeReceived !== null &&
                item.gradeReceived !== undefined &&
                item.gradeReceived !== ""
                  ? Number(item.gradeReceived)
                  : null;

              // Deterministic and versioned: identical text always yields the
              // same score for a given COMMENT_QUALITY_VERSION, so no external
              // service or cache is needed. The score is persisted for the
              // moderation queue; it never rejects the submission by itself.
              const commentQuality = classifyReviewComment(item.comment);

              const params: unknown[] = [
                professor.id,
                academicTermId,
                item.comment,
                item.easeScore,
                item.qualityScore,
                item.clarityScore ?? null,
                item.fairnessScore ?? null,
                item.attendanceRequired ?? null,
                gradeReceived,
                item.engagementLevel ?? null,
                [...item.tags],
                contentHash,
              ];

              params.push(createdAt, commentQuality.score, commentQuality.version);

              let insertRows: InsertedReviewRow[];
              if (apiKey) {
                insertRows = yield* sql.unsafe<InsertedReviewRow>(
                  `INSERT INTO public.professor_review (
                     professor_id, academic_term_id, comment, ease_score, quality_score,
                     clarity_score, fairness_score, attendance_required, grade_received,
                     engagement_level, tags, status, reviewed_at, content_hash, created_at,
                     comment_quality_score, comment_quality_version
                   ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'approved', NOW(), $12, COALESCE($13::timestamptz, NOW()), $14, $15)
                   ON CONFLICT (content_hash) WHERE content_hash IS NOT NULL
                   DO NOTHING
                   RETURNING id, status, created_at, is_active, (xmax = 0) AS inserted`,
                  params,
                );
              } else {
                insertRows = yield* sql.unsafe<InsertedReviewRow>(
                  `INSERT INTO public.professor_review (
                     professor_id, academic_term_id, comment, ease_score, quality_score,
                     clarity_score, fairness_score, attendance_required, grade_received,
                     engagement_level, tags, status, reviewed_at, content_hash, created_at,
                     comment_quality_score, comment_quality_version
                   ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'pending', NULL, $12, COALESCE($13::timestamptz, NOW()), $14, $15)
                   ON CONFLICT (content_hash) WHERE content_hash IS NOT NULL
                   DO NOTHING
                   RETURNING id, status, created_at, is_active, (xmax = 0) AS inserted`,
                  params,
                );
              }

              let reviewRow: ExistingReviewRow | undefined = insertRows[0];
              let created = false;
              const restored = false;

              if (reviewRow) {
                created = reviewRow.inserted === true;
              } else {
                const existingRows = yield* sql.unsafe<ExistingReviewRow>(
                  `SELECT id, status, created_at, is_active
                   FROM public.professor_review
                   WHERE content_hash = $1`,
                  [contentHash],
                );
                reviewRow = existingRows[0];
                if (!reviewRow) {
                  return yield* Effect.fail(
                    new WriteValidationError({
                      error: "No se pudo resolver la reseña existente",
                    }),
                  );
                }
              }

              if (reviewRow.is_active !== false) {
                yield* sql.unsafe(
                  `INSERT INTO public.professor_review_course (review_id, course_id)
                   SELECT $1, unnest($2::bigint[])
                   ON CONFLICT (review_id, course_id) DO NOTHING`,
                  [reviewRow.id, courses.map((course) => course.id)],
                );
              }

              return {
                success: true,
                review: {
                  id: Number(reviewRow.id),
                  status: reviewRow.status,
                  created_at: toIsoString(reviewRow.created_at) ?? "",
                  created,
                  restored,
                },
              } satisfies CreateReviewResponse;
            });

          return yield* runBatch(sql, payload, "/reviews", createOne);
        }),

      getById: ({ params }) =>
        Effect.gen(function* () {
          const rows = yield* sql
            .unsafe<RawReviewDetailRow>(
              `WITH review_courses AS (
                 SELECT
                   prc.review_id,
                   jsonb_agg(
                     jsonb_build_object('id', c.id, 'code', c.code, 'name', c.name)
                     ORDER BY c.code, c.name, c.id
                   ) AS courses
                 FROM public.professor_review_course prc
                 JOIN public.course c ON c.id = prc.course_id
                 WHERE prc.review_id = $1
                 GROUP BY prc.review_id
               )
               SELECT
                 pr.id AS review_id,
                 pr.professor_id,
                 p.full_name AS professor_name,
                 COALESCE(rc.courses, '[]'::jsonb) AS courses,
                 pr.comment,
                 pr.ease_score,
                 pr.quality_score,
                 pr.clarity_score,
                 pr.fairness_score,
                 pr.attendance_required,
                 pr.grade_received,
                 pr.engagement_level,
                 pr.tags,
                 pr.status,
                 pr.created_at,
                 pr.reviewed_at,
                 pr.moderation_note,
                 pr.is_active
               FROM public.professor_review pr
               JOIN public.professor p ON p.id = pr.professor_id
               LEFT JOIN review_courses rc ON rc.review_id = pr.id
               WHERE pr.id = $1`,
              [params.id],
            )
            .pipe(Effect.orDie);

          if (rows.length === 0) {
            return yield* Effect.fail(new ReviewNotFound({ error: "Review not found" }));
          }

          const r = rows[0];

          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          const user = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));
          const isModerator = !apiKey && user !== null && !user.banned && hasModeratorRole(user);

          if (!isModerator && (r.status !== "approved" || r.is_active !== true)) {
            return yield* Effect.fail(new ReviewNotFound({ error: "Review not found" }));
          }
          return {
            review_id: Number(r.review_id),
            professor_id: r.professor_id,
            professor_name: r.professor_name,
            courses: r.courses ?? [],
            comment: r.comment,
            ease_score:
              r.ease_score !== null && r.ease_score !== undefined ? Number(r.ease_score) : null,
            quality_score:
              r.quality_score !== null && r.quality_score !== undefined
                ? Number(r.quality_score)
                : null,
            clarity_score:
              r.clarity_score !== null && r.clarity_score !== undefined
                ? Number(r.clarity_score)
                : null,
            fairness_score:
              r.fairness_score !== null && r.fairness_score !== undefined
                ? Number(r.fairness_score)
                : null,
            attendance_required:
              r.attendance_required !== null && r.attendance_required !== undefined
                ? Boolean(r.attendance_required)
                : null,
            grade_received:
              r.grade_received !== null && r.grade_received !== undefined
                ? String(r.grade_received)
                : null,
            engagement_level:
              r.engagement_level !== null && r.engagement_level !== undefined
                ? Number(r.engagement_level)
                : null,
            tags: r.tags ?? [],
            status: r.status,
            created_at: toIsoString(r.created_at) ?? "",
            reviewed_at: toIsoString(r.reviewed_at),
            moderation_note: isModerator ? (r.moderation_note ?? null) : null,
          } satisfies ReviewDetail;
        }),

      moderate: ({ params, payload }) =>
        Effect.gen(function* () {
          const user = yield* requireModeratorSession();

          const hasStatus = payload.status !== undefined;
          const activate = payload.active === true;

          if (payload.active === false) {
            return yield* Effect.fail(
              new ReviewBadRequest({
                error: "Use DELETE para desactivar una reseña",
              }),
            );
          }
          if (!hasStatus && !activate) {
            return yield* Effect.fail(
              new ReviewBadRequest({
                error: "Debe indicar status o active: true",
              }),
            );
          }

          // Moderating without a reason preserves the existing note; only a
          // non-blank reason replaces it.
          const reason = payload.reason?.trim() ? payload.reason.trim() : null;

          const rows = hasStatus
            ? yield* sql
                .unsafe<{ id: number | string; status: string }>(
                  `UPDATE public.professor_review
                   SET status = $1,
                       moderation_note = COALESCE($2, moderation_note),
                       reviewed_by = $3,
                       reviewed_at = NOW(),
                       is_active = CASE WHEN $5::boolean THEN TRUE ELSE is_active END,
                       deactivated_at = CASE WHEN $5::boolean THEN NULL ELSE deactivated_at END,
                       updated_at = NOW()
                   WHERE id = $4
                   RETURNING id, status`,
                  [payload.status, reason, user.id, params.id, activate],
                )
                .pipe(Effect.orDie)
            : yield* sql
                .unsafe<{ id: number | string; status: string }>(
                  `UPDATE public.professor_review
                   SET is_active = TRUE,
                       deactivated_at = NULL,
                       reviewed_by = $2,
                       reviewed_at = NOW(),
                       updated_at = NOW()
                   WHERE id = $1
                   RETURNING id, status`,
                  [params.id, user.id],
                )
                .pipe(Effect.orDie);

          if (rows.length === 0) {
            return yield* Effect.fail(new ReviewNotFound({ error: "Review not found" }));
          }

          return {
            success: true,
            review: {
              id: Number(rows[0].id),
              status: rows[0].status,
            },
          } satisfies ModerateReviewResponse;
        }),

      remove: ({ params }) =>
        Effect.gen(function* () {
          const moderator = yield* requireModeratorSession();

          const rows = yield* sql
            .unsafe<{ id: number | string }>(
              `UPDATE public.professor_review
               SET is_active = FALSE,
                   deactivated_at = NOW(),
                   reviewed_by = $2,
                   updated_at = NOW()
               WHERE id = $1
                 AND is_active = TRUE
               RETURNING id`,
              [params.id, moderator.id],
            )
            .pipe(Effect.orDie);

          if (rows.length === 0) {
            // DELETE is idempotent: deactivating an already-inactive review
            // still succeeds; 404 is reserved for ids that never existed.
            // (204 is not used because the API contract declares a
            // SuccessResponse body for this endpoint.)
            const existingRows = yield* sql
              .unsafe<{ id: number | string }>(
                "SELECT id FROM public.professor_review WHERE id = $1",
                [params.id],
              )
              .pipe(Effect.orDie);

            if (existingRows.length === 0) {
              return yield* Effect.fail(new ReviewNotFound({ error: "Review not found" }));
            }

            return { success: true } satisfies SuccessResponse;
          }

          yield* sql
            .unsafe(
              `UPDATE public.professor_review_report
               SET status = 'resolved',
                   resolution_note = COALESCE(resolution_note, 'Reseña retirada por moderación'),
                   resolved_at = NOW()
               WHERE review_id = $1
                 AND status = 'pending'`,
              [params.id],
            )
            .pipe(Effect.orDie);

          return { success: true } satisfies SuccessResponse;
        }),

      react: ({ params, payload }) =>
        Effect.gen(function* () {
          // Session-only: API keys must never reach user-owned reactions,
          // even though the index allowlist already blocks them.
          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          if (apiKey) {
            return yield* Effect.fail(
              new ReviewForbidden({
                error: "Las llaves de API no pueden reaccionar a reseñas",
              }),
            );
          }

          const userOpt = yield* Effect.serviceOption(CurrentUser);
          if (userOpt._tag === "None" || !userOpt.value) {
            return yield* Effect.fail(new ReviewUnauthorized({ error: "No autorizado" }));
          }
          const user = userOpt.value;
          if (user.banned) {
            return yield* Effect.fail(
              new ReviewForbidden({
                error: "Cuenta suspendida",
                reason: user.banReason ?? null,
              }),
            );
          }

          return yield* sql
            .withTransaction(
              Effect.gen(function* () {
                const reviewRows = yield* sql.unsafe<{ id: number | string }>(
                  "SELECT id FROM public.professor_review WHERE id = $1 AND status = 'approved' AND is_active = TRUE",
                  [params.id],
                );

                if (reviewRows.length === 0) {
                  return yield* Effect.fail(new ReviewNotFound({ error: "Review not found" }));
                }

                if (payload.reaction === null) {
                  yield* sql.unsafe(
                    "DELETE FROM public.professor_review_reaction WHERE review_id = $1 AND user_id = $2",
                    [params.id, user.id],
                  );
                } else {
                  yield* sql.unsafe(
                    `INSERT INTO public.professor_review_reaction (review_id, user_id, reaction)
                     VALUES ($1, $2, $3)
                     ON CONFLICT (review_id, user_id)
                     DO UPDATE SET reaction = EXCLUDED.reaction`,
                    [params.id, user.id, payload.reaction],
                  );
                }

                const countsRows = yield* sql.unsafe<{
                  like_count: number | string;
                  dislike_count: number | string;
                }>(
                  `SELECT
                     COUNT(*) FILTER (WHERE reaction = 'like')::bigint AS like_count,
                     COUNT(*) FILTER (WHERE reaction = 'dislike')::bigint AS dislike_count
                   FROM public.professor_review_reaction
                   WHERE review_id = $1`,
                  [params.id],
                );

                const likeCount = Number(countsRows[0]?.like_count ?? 0);
                const dislikeCount = Number(countsRows[0]?.dislike_count ?? 0);

                return {
                  success: true,
                  reaction: payload.reaction,
                  likeCount,
                  dislikeCount,
                } satisfies ReviewReactionResponse;
              }),
            )
            .pipe(Effect.orDie);
        }),

      report: ({ params, payload }) =>
        Effect.gen(function* () {
          // Session-only: API keys must never reach user-owned reports,
          // even though the index allowlist already blocks them.
          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          if (apiKey) {
            return yield* Effect.fail(
              new ReviewForbidden({
                error: "Las llaves de API no pueden reportar reseñas",
              }),
            );
          }

          const userOpt = yield* Effect.serviceOption(CurrentUser);
          if (userOpt._tag === "None" || !userOpt.value) {
            return yield* Effect.fail(new ReviewUnauthorized({ error: "No autorizado" }));
          }
          const user = userOpt.value;
          if (user.banned) {
            return yield* Effect.fail(
              new ReviewForbidden({
                error: "Cuenta suspendida",
                reason: user.banReason ?? null,
              }),
            );
          }

          if (
            (payload.reason as string) === "otro" &&
            (!payload.description || payload.description.trim().length === 0)
          ) {
            return yield* Effect.fail(
              new ReviewBadRequest({
                error: "Description is required when reason is 'otro'",
              }),
            );
          }

          const envOpt = yield* Effect.serviceOption(ApiEnv);
          if (envOpt._tag === "None" || !envOpt.value.TURNSTILE_SECRET_KEY) {
            return yield* Effect.fail(
              new ReviewInternalServerError({
                error: "Missing Turnstile secret configuration",
              }),
            );
          }

          const reqOpt = yield* Effect.serviceOption(HttpServerRequest.HttpServerRequest);
          const remoteIp =
            reqOpt._tag === "Some" ? (reqOpt.value.headers["cf-connecting-ip"] ?? null) : null;

          const isHuman = yield* Effect.tryPromise({
            try: () => verifyTurnstileToken(payload.turnstileToken, envOpt.value, remoteIp),
            catch: () => new ReviewBadRequest({ error: "Invalid anti-spam token" }),
          });

          if (!isHuman) {
            return yield* Effect.fail(new ReviewBadRequest({ error: "Invalid anti-spam token" }));
          }

          const reviewRows = yield* sql
            .unsafe<{ id: number | string }>(
              "SELECT id FROM public.professor_review WHERE id = $1 AND status = 'approved' AND is_active = TRUE",
              [params.id],
            )
            .pipe(Effect.orDie);

          if (reviewRows.length === 0) {
            return yield* Effect.fail(new ReviewNotFound({ error: "Review not found" }));
          }

          const rows = yield* sql
            .unsafe<{
              id: number | string;
              review_id: number | string;
              status: string;
              created_at: unknown;
            }>(
              `INSERT INTO public.professor_review_report (
                 review_id, user_id, reason, description, status
               ) VALUES ($1, $2, $3, $4, 'pending')
               RETURNING id, review_id, status, created_at`,
              [params.id, user.id, payload.reason, payload.description ?? null],
            )
            .pipe(Effect.orDie);

          const createdReport = rows[0];
          return {
            success: true,
            report: {
              id: Number(createdReport.id),
              review_id: Number(createdReport.review_id),
              status: createdReport.status,
              created_at: toIsoString(createdReport.created_at) ?? "",
            },
          } satisfies ReviewReportResponse;
        }),
    });
  }),
);

export const reviewsHandlers = ReviewsApiHandlers;

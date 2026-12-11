import type { SqlClient } from "effect/sql";

import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import { ClaustrumApi } from "../api/index";
import { ProfessorNotFound } from "../domain/Professors";
import { BadRequestError } from "../domain/Users";
import { toIsoString } from "../lib/date";
import { Database } from "../services/Database";

interface RawProfessorSearchRow {
  professor_id: string;
  professor_name: string;
  approved_review_count: number | string;
  average_overall_score: number | string | null;
  average_ease_score: number | string | null;
  average_quality_score: number | string | null;
  average_clarity_score: number | string | null;
  courses_reviewed_count: number | string;
  last_approved_review_at: string | null;
  search_rank: number | string | null;
  academic_unit: string | null;
  total_count: number | string;
  university_id?: number | string;
  university_slug?: string | null;
}

interface RawProfessorDetailRow {
  id: number | string;
  university_id: number | string;
  university_slug: string;
  university_name: string;
  university_short_name: string;
  university_domain: string | null;
  full_name: string;
  academic_unit?: string | null;
  has_teaching_history?: boolean;
}

const professorUniversityId = (
  sql: SqlClient.SqlClient,
  professorIdParam: string,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    const profId = Number(professorIdParam);
    if (!Number.isInteger(profId) || profId <= 0) return null;
    const rows = yield* sql.unsafe<{ university_id: number | string }>(
      "SELECT university_id FROM public.professor WHERE id = $1",
      [profId],
    );
    return rows[0] ? Number(rows[0].university_id) : null;
  });

interface RawProfessorSummaryRow {
  professor_id?: string;
  approved_review_count?: number | string | null;
  average_overall_score?: number | string | null;
  average_ease_score?: number | string | null;
  average_quality_score?: number | string | null;
  average_clarity_score?: number | string | null;
  average_fairness_score?: number | string | null;
  would_take_again_percentage?: number | string | null;
  tag_counts?: unknown;
}

interface RawProfessorCourseRow {
  id: number | string;
  code: string;
  name: string;
}

interface RawProfessorTermRow {
  id: number | string;
  year: number | string;
  modality: string;
  modality_name: string;
  periods_per_year: number | string;
  period: number | string;
  is_active: boolean;
}

interface RawProfessorHistoryRow {
  term_id: number | string;
  year: number | string;
  modality: string;
  modality_name: string;
  periods_per_year: number | string;
  period_number: number | string;
  course_id: number | string;
  course_code: string;
  course_name: string;
  group_id: number | string;
  group_number: number | string | null;
  university_id?: number | string | null;
}

function parseProfessorIds(raw: unknown): number[] {
  const values = Array.isArray(raw) ? raw : typeof raw === "string" ? [raw] : [];
  const ids = values
    .flatMap((value) => String(value).split(","))
    .map((value) => value.trim())
    .filter((value) => /^\d+$/.test(value))
    .map(Number)
    .filter((value) => Number.isSafeInteger(value) && value > 0);
  return [...new Set(ids)].slice(0, 500);
}

function mapProfessorSearchRow(row: RawProfessorSearchRow) {
  return {
    professor_id: String(row.professor_id),
    professor_name: row.professor_name,
    approved_review_count: Number(row.approved_review_count),
    average_overall_score:
      row.average_overall_score !== null ? Number(row.average_overall_score) : null,
    average_ease_score: row.average_ease_score !== null ? Number(row.average_ease_score) : null,
    average_quality_score:
      row.average_quality_score !== null ? Number(row.average_quality_score) : null,
    average_clarity_score:
      row.average_clarity_score !== null ? Number(row.average_clarity_score) : null,
    courses_reviewed_count: Number(row.courses_reviewed_count),
    last_approved_review_at: toIsoString(row.last_approved_review_at),
    search_rank: row.search_rank !== null ? Number(row.search_rank) : null,
    academic_unit: row.academic_unit ?? null,
    total_count: Number(row.total_count),
  };
}

export const ProfessorsApiHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "professors",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient.SqlClient;

    return handlers.handleAll({
      search: ({ query }) =>
        Effect.gen(function* () {
          if (query.ids !== undefined) {
            const professorIds = parseProfessorIds(query.ids);
            if (professorIds.length === 0) return [];

            const rows = yield* sql
              .unsafe<RawProfessorSearchRow>(
                `SELECT p.id::text AS professor_id,
                        p.university_id,
                        u.slug AS university_slug,
                        p.full_name AS professor_name,
                        COALESCE(ps.approved_review_count, 0) AS approved_review_count,
                        ps.average_overall_score,
                        ps.average_ease_score,
                        ps.average_quality_score,
                        ps.average_clarity_score,
                        COALESCE(ps.courses_reviewed_count, 0) AS courses_reviewed_count,
                        ps.last_approved_review_at,
                        ps.academic_unit
                 FROM public.professor p
                 JOIN public.university u ON u.id = p.university_id
                 LEFT JOIN public.professor_stats ps ON ps.professor_id = p.id
                 WHERE p.is_active = TRUE
                   AND ($2::bigint IS NULL OR p.university_id = $2)
                   AND p.id = ANY($1::bigint[])
                 ORDER BY array_position($1::bigint[], p.id)`,
                [professorIds, query.universityId ?? null],
              )
              .pipe(Effect.orDie);

            return rows.map((row) => ({
              ...mapProfessorSearchRow({
                ...row,
                search_rank: null,
                total_count: rows.length,
              }),
              universityId: Number(row.university_id),
              universitySlug: row.university_slug ?? "",
              university_id: Number(row.university_id),
              university_slug: row.university_slug ?? "",
            }));
          }

          const universityId = query.universityId;
          if (universityId === undefined) {
            return yield* new BadRequestError({
              error: "universityId es requerido para buscar profesores",
            });
          }

          const searchQuery = (query.query ?? query.search)?.trim() || null;
          const slugRows = yield* sql
            .unsafe<{ slug: string }>("SELECT slug FROM public.university WHERE id = $1", [
              universityId,
            ])
            .pipe(Effect.orDie);
          const universitySlug = slugRows[0]?.slug ?? "";
          const rows = yield* sql
            .unsafe<RawProfessorSearchRow>(
              `SELECT * FROM public.search_professor_review_stats(
               $1, $2, $3, $4, $5, $6, $7, $8, $9, $10
             )`,
              [
                searchQuery,
                query.minAverageScore ?? null,
                query.minReviewCount ?? 0,
                query.academicUnitId ?? null,
                query.onlyWithApprovedReviews === "true" || query.onlyWithApprovedReviews === true,
                query.sortBy ?? "reviews",
                query.sortDesc === "true" ||
                  query.sortDesc === true ||
                  query.sortDesc === undefined,
                query.limit ?? 25,
                query.offset ?? 0,
                universityId,
              ],
            )
            .pipe(Effect.orDie);

          return rows.map((r) => ({
            ...mapProfessorSearchRow(r),
            universityId,
            universitySlug,
            university_id: universityId,
            university_slug: universitySlug,
          }));
        }),

      getById: ({ params }) =>
        Effect.gen(function* () {
          const profId = Number(params.id);
          if (!Number.isInteger(profId) || profId <= 0) {
            return yield* Effect.fail(new ProfessorNotFound({ error: "Professor not found" }));
          }

          const rows = yield* sql
            .unsafe<RawProfessorDetailRow>(
              `SELECT p.id, p.university_id, u.slug AS university_slug, u.name AS university_name,
                      u.short_name AS university_short_name,
                      (
                        SELECT d.domain
                        FROM public.university_email_domain d
                        WHERE d.university_id = p.university_id AND d.is_active = TRUE
                        ORDER BY (d.domain LIKE '%' || u.slug || '%') DESC, length(d.domain) ASC
                        LIMIT 1
                      ) AS university_domain,
                      p.full_name, ps.academic_unit,
                      EXISTS (
                        SELECT 1
                        FROM public.course_offering_group_professor cogp
                        WHERE cogp.professor_id = p.id
                      ) AS has_teaching_history
               FROM public.professor p
               JOIN public.university u ON u.id = p.university_id
               LEFT JOIN public.professor_stats ps ON ps.professor_id = p.id
               WHERE p.id = $1
                 AND p.is_active = TRUE`,
              [profId],
            )
            .pipe(Effect.orDie);

          if (rows.length === 0) {
            return yield* Effect.fail(new ProfessorNotFound({ error: "Professor not found" }));
          }

          const row = rows[0];
          // university has no website column; build the URL from the active
          // institutional domain (slug-preferring), or null when none exists.
          const universityUrl = row.university_domain ? `https://${row.university_domain}` : null;
          return {
            id: Number(row.id),
            universityId: Number(row.university_id),
            universitySlug: row.university_slug,
            universityName: row.university_name,
            universityShortName: row.university_short_name,
            universityUrl,
            university_id: Number(row.university_id),
            university_slug: row.university_slug,
            university_name: row.university_name,
            university_short_name: row.university_short_name,
            university_url: universityUrl,
            full_name: row.full_name,
            academic_unit: row.academic_unit ?? null,
            has_teaching_history: row.has_teaching_history === true,
            hasTeachingHistory: row.has_teaching_history === true,
          };
        }),

      getSummary: ({ params }) =>
        Effect.gen(function* () {
          const universityId = yield* professorUniversityId(sql, params.id).pipe(Effect.orDie);
          const [rows, communitySummaryRows] = yield* Effect.all(
            [
              sql
                .unsafe<RawProfessorSummaryRow>(
                  "SELECT * FROM public.get_professor_review_summary($1, $2)",
                  [params.id, universityId],
                )
                .pipe(Effect.orDie),
              sql
                .unsafe<{
                  summary: string;
                  reviews_analyzed_count: number | string;
                  updated_at: string;
                }>(
                  `SELECT summary, reviews_analyzed_count, updated_at
                   FROM public.professor_review_summary
                   WHERE professor_id = CASE WHEN $1 ~ '^[0-9]+$' THEN $1::BIGINT ELSE NULL END`,
                  [params.id],
                )
                .pipe(Effect.orDie),
            ],
            { concurrency: 2 },
          );

          const communitySummary =
            communitySummaryRows.length > 0
              ? {
                  summary: communitySummaryRows[0].summary,
                  reviews_analyzed_count: Number(communitySummaryRows[0].reviews_analyzed_count),
                  updated_at:
                    toIsoString(communitySummaryRows[0].updated_at) ??
                    String(communitySummaryRows[0].updated_at),
                }
              : null;

          if (rows.length === 0) {
            return {
              professor_id: params.id,
              universityId: universityId ?? undefined,
              university_id: universityId ?? undefined,
              approved_review_count: 0,
              average_overall_score: null,
              average_ease_score: null,
              average_quality_score: null,
              average_clarity_score: null,
              average_fairness_score: null,
              would_take_again_percentage: null,
              tag_counts: [],
              community_summary: communitySummary,
            };
          }

          const r = rows[0];
          return {
            professor_id: r.professor_id ?? params.id,
            universityId: universityId ?? undefined,
            university_id: universityId ?? undefined,
            approved_review_count: Number(r.approved_review_count ?? 0),
            average_overall_score:
              r.average_overall_score !== null ? Number(r.average_overall_score) : null,
            average_ease_score: r.average_ease_score !== null ? Number(r.average_ease_score) : null,
            average_quality_score:
              r.average_quality_score !== null ? Number(r.average_quality_score) : null,
            average_clarity_score:
              r.average_clarity_score !== null ? Number(r.average_clarity_score) : null,
            average_fairness_score:
              r.average_fairness_score !== null ? Number(r.average_fairness_score) : null,
            would_take_again_percentage:
              r.would_take_again_percentage !== null ? Number(r.would_take_again_percentage) : null,
            tag_counts: r.tag_counts ?? [],
            community_summary: communitySummary,
          };
        }),

      getCourses: ({ params }) =>
        Effect.gen(function* () {
          const universityId = yield* professorUniversityId(sql, params.id).pipe(Effect.orDie);
          const rows = yield* sql
            .unsafe<RawProfessorCourseRow>(
              "SELECT * FROM public.get_professor_review_courses($1, $2, $3)",
              [params.id, 200, universityId],
            )
            .pipe(Effect.orDie);

          return rows.map((r) => ({
            id: Number(r.id),
            code: r.code,
            name: r.name,
          }));
        }),

      getTerms: ({ params }) =>
        Effect.gen(function* () {
          const universityId = yield* professorUniversityId(sql, params.id).pipe(Effect.orDie);
          const rows = yield* sql
            .unsafe<RawProfessorTermRow & { university_id?: string | number | null }>(
              `SELECT t.id, am.university_id, t.year, am.code AS modality, am.name AS modality_name,
                      am.periods_per_year, t.period_number AS period, base.is_active
               FROM public.get_professor_offering_terms($1, $2, $3) t
               JOIN public.academic_modality am ON am.id = t.academic_modality_id
               JOIN public.academic_term base ON base.id = t.id
               ORDER BY t.year DESC, t.period_number DESC, t.id DESC`,
              [params.id, 200, universityId],
            )
            .pipe(Effect.orDie);

          return rows.map((r) => ({
            id: Number(r.id),
            universityId: Number(r.university_id ?? universityId ?? 0),
            year: Number(r.year),
            modality: r.modality,
            modalityName: r.modality_name,
            periodsPerYear: Number(r.periods_per_year),
            period: Number(r.period),
            active: Boolean(r.is_active),
          }));
        }),

      getHistory: ({ params }) =>
        Effect.gen(function* () {
          const profId = Number(params.id);
          if (!Number.isInteger(profId) || profId <= 0) {
            return [];
          }

          const universityId = yield* professorUniversityId(sql, params.id).pipe(Effect.orDie);

          const rows = yield* sql
            .unsafe<RawProfessorHistoryRow>(
              `SELECT
               at.id AS term_id,
               am.university_id,
               at.year,
               am.code AS modality,
               am.name AS modality_name,
               am.periods_per_year,
               at.period_number,
               c.id AS course_id,
               c.code AS course_code,
               c.name AS course_name,
               cog.id AS group_id,
               cog.group_number
             FROM public.course_offering_group_professor cogp
             JOIN public.course_offering_group cog ON cog.id = cogp.course_offering_group_id
             JOIN public.course_offering co ON co.id = cog.course_offering_id
             JOIN public.course c ON c.id = co.course_id
             JOIN public.academic_term at ON at.id = co.academic_term_id
             JOIN public.academic_modality am ON am.id = at.academic_modality_id
             WHERE cogp.professor_id = $1
               AND am.university_id = $2
               AND co.is_active = TRUE
               AND (cog.is_active IS NULL OR cog.is_active = TRUE)
             ORDER BY at.year DESC, at.period_number DESC, at.id DESC, c.code ASC, cog.group_number ASC`,
              [profId, universityId],
            )
            .pipe(Effect.orDie);

          const termMap = new Map<
            number,
            {
              term: {
                id: number;
                universityId: number;
                year: number;
                modality: string;
                modalityName: string;
                periodsPerYear: number;
                period: number;
              };
              courses: Map<
                number,
                {
                  id: number;
                  code: string;
                  name: string;
                  groups: number[];
                }
              >;
            }
          >();

          for (const r of rows) {
            const termId = Number(r.term_id);
            let termEntry = termMap.get(termId);
            if (!termEntry) {
              termEntry = {
                term: {
                  id: termId,
                  universityId: Number(r.university_id ?? 0),
                  year: Number(r.year),
                  modality: r.modality,
                  modalityName: r.modality_name,
                  periodsPerYear: Number(r.periods_per_year),
                  period: Number(r.period_number),
                },
                courses: new Map(),
              };
              termMap.set(termId, termEntry);
            }

            const courseId = Number(r.course_id);
            let courseEntry = termEntry.courses.get(courseId);
            if (!courseEntry) {
              courseEntry = {
                id: courseId,
                code: r.course_code,
                name: r.course_name,
                groups: [],
              };
              termEntry.courses.set(courseId, courseEntry);
            }

            if (r.group_number !== null && r.group_number !== undefined) {
              const groupNumber = Number(r.group_number);
              if (!courseEntry.groups.includes(groupNumber)) {
                courseEntry.groups.push(groupNumber);
              }
            }
          }

          return Array.from(termMap.values()).map((term) => ({
            term: term.term,
            courses: Array.from(term.courses.values()),
          }));
        }),
    });
  }),
);

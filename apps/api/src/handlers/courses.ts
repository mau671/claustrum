import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import { ClaustrumApi } from "../api/index";
import { requireReadInactive } from "../domain/Auth";
import { CourseNotFound } from "../domain/Courses";
import { BadRequestError } from "../domain/Users";
import { Database } from "../services/Database";
import { universityIdForCourse, universityIdForStudyPlan } from "./referenceSupport";
import { loadTermSummaries } from "./termSupport";

export const coursesHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "courses",
  Effect.fn(function* (handlers) {
    const sql = yield* Database;

    return handlers.handleAll({
      list: ({ query }) =>
        Effect.gen(function* () {
          const search = query.search?.trim() ?? "";
          const withOfferings = query.withOfferings === "true" || query.withOfferings === "1";
          const includeInactive = query.includeInactive === "true";
          if (includeInactive) {
            yield* requireReadInactive();
          }

          if (query.ids) {
            const parsedIds = query.ids
              .split(",")
              .map((s) => Number(s.trim()))
              .filter((n) => Number.isFinite(n) && n > 0);

            if (parsedIds.length === 0) {
              return [];
            }

            const res = yield* sql
              .unsafe<{
                id: string | number;
                university_id: string | number;
                university_slug: string;
                code: string;
                name: string;
                is_active: boolean;
              }>(
                `SELECT c.id, c.university_id, u.slug AS university_slug, c.code, c.name, c.is_active
                 FROM public.course c
                 JOIN public.university u ON u.id = c.university_id
                 WHERE c.id = ANY($1::bigint[])
                   AND ($2::boolean IS TRUE OR c.is_active = TRUE)
                 ORDER BY c.code ASC`,
                [parsedIds, includeInactive],
              )
              .pipe(Effect.orDie);

            return res.map((row) => ({
              id: Number(row.id),
              universityId: Number(row.university_id),
              universitySlug: row.university_slug,
              code: row.code,
              name: row.name,
              active: Boolean(row.is_active),
            }));
          }

          if (query.universityId === undefined) {
            return yield* new BadRequestError({
              error: "universityId es requerido para listar cursos",
            });
          }
          const universityId = query.universityId;

          if (search !== "") {
            const res = yield* sql
              .unsafe<{
                id: string | number;
                university_id: string | number;
                university_slug: string;
                code: string;
                name: string;
                is_active: boolean;
              }>(
                `SELECT c.id, c.university_id, u.slug AS university_slug, c.code, c.name, c.is_active
                 FROM public.course c
                 JOIN public.university u ON u.id = c.university_id
                 WHERE c.university_id = $4
                   AND (
                   c.code ILIKE '%' || $1 || '%'
                   OR extensions.unaccent(c.name) ILIKE '%' || extensions.unaccent($1) || '%'
                 )
                 AND ($3::boolean IS TRUE OR c.is_active = TRUE)
                 AND (
                   $2::boolean = FALSE
                   OR EXISTS (
                     SELECT 1
                     FROM public.course_offering co
                     WHERE co.course_id = c.id
                       AND co.is_active = TRUE
                       AND EXISTS (
                         SELECT 1
                         FROM public.course_offering_group cog
                         WHERE cog.course_offering_id = co.id
                       )
                   )
                 )
                 ORDER BY
                   CASE
                     WHEN upper(c.code) = upper($1) THEN 0
                     WHEN c.code ILIKE $1 || '%' THEN 1
                     WHEN extensions.unaccent(c.name) ILIKE extensions.unaccent($1) || '%' THEN 2
                     ELSE 3
                   END,
                   c.code ASC
                 LIMIT 50`,
                [search, withOfferings, includeInactive, universityId],
              )
              .pipe(Effect.orDie);

            return res.map((row) => ({
              id: Number(row.id),
              universityId: Number(row.university_id),
              universitySlug: row.university_slug,
              code: row.code,
              name: row.name,
              active: Boolean(row.is_active),
            }));
          }

          const res = yield* sql
            .unsafe<{
              id: string | number;
              university_id: string | number;
              university_slug: string;
              code: string;
              name: string;
              is_active: boolean;
            }>(
              `SELECT c.id, c.university_id, u.slug AS university_slug, c.code, c.name, c.is_active
               FROM public.course c
               JOIN public.university u ON u.id = c.university_id
               WHERE c.university_id = $3
                 AND ($2::boolean IS TRUE OR c.is_active = TRUE)
                 AND (
                 $1::boolean = FALSE
                 OR EXISTS (
                   SELECT 1
                   FROM public.course_offering co
                   WHERE co.course_id = c.id
                     AND co.is_active = TRUE
                     AND EXISTS (
                       SELECT 1
                       FROM public.course_offering_group cog
                       WHERE cog.course_offering_id = co.id
                     )
                 )
               )
               ORDER BY c.code ASC
               LIMIT CASE WHEN $2::boolean IS TRUE THEN NULL ELSE 50 END`,
              [withOfferings, includeInactive, universityId],
            )
            .pipe(Effect.orDie);

          return res.map((row) => ({
            id: Number(row.id),
            universityId: Number(row.university_id),
            universitySlug: row.university_slug,
            code: row.code,
            name: row.name,
            active: Boolean(row.is_active),
          }));
        }),

      getById: ({ params }) =>
        Effect.gen(function* () {
          const res = yield* sql
            .unsafe<{
              id: string | number;
              university_id: string | number;
              university_slug: string;
              code: string;
              name: string;
              credits?: string | number | null;
              weekly_hours?: string | number | null;
              created_at: string;
              updated_at: string;
            }>(
              `SELECT c.*, u.slug AS university_slug
               FROM public.course c
               JOIN public.university u ON u.id = c.university_id
               WHERE c.id = $1`,
              [params.id],
            )
            .pipe(Effect.orDie);

          if (res.length === 0) {
            return yield* new CourseNotFound({ error: "Course not found" });
          }

          const row = res[0];
          return {
            id: Number(row.id),
            universityId: Number(row.university_id),
            universitySlug: row.university_slug,
            university_id: Number(row.university_id),
            code: row.code,
            name: row.name,
            credits: row.credits !== null && row.credits !== undefined ? Number(row.credits) : null,
            weekly_hours:
              row.weekly_hours !== null && row.weekly_hours !== undefined
                ? Number(row.weekly_hours)
                : null,
            created_at: String(row.created_at),
            updated_at: String(row.updated_at),
          };
        }),

      getTerms: ({ params, query }) =>
        Effect.gen(function* () {
          const universityId = yield* universityIdForCourse(sql, params.id).pipe(Effect.orDie);
          const res = yield* sql
            .unsafe<{
              id: string | number;
              university_id?: string | number | null;
              year: string | number;
              modality: string;
              modality_name: string;
              periods_per_year: string | number;
              period: string | number;
              is_active?: boolean | null;
            }>(
              `SELECT t.id, am.university_id, t.year, am.code AS modality, am.name AS modality_name,
                      am.periods_per_year, t.period_number AS period, base.is_active
               FROM public.get_course_offering_terms($1, $2, $3, $4, $5) t
               JOIN public.academic_modality am ON am.id = t.academic_modality_id
               JOIN public.academic_term base ON base.id = t.id
               ORDER BY t.year DESC, t.period_number DESC, t.id DESC`,
              [
                params.id,
                query.campusId ?? null,
                query.academicUnitId ?? null,
                query.studyPlanId ?? null,
                universityId,
              ],
            )
            .pipe(Effect.orDie);

          return res.map((r) => ({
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

      getGroups: ({ params, query }) =>
        Effect.gen(function* () {
          const universityId = yield* universityIdForCourse(sql, params.id).pipe(Effect.orDie);
          const res = yield* sql
            .unsafe<{
              academic_term_id: string | number;
              source_course_id: string | number;
              source_course_code: string;
              source_course_name: string;
              group_id: string | number;
              group_number: string | number;
              group_type: string;
              capacity: string | number;
              campus_id?: string | number | null;
              campus_name?: string | null;
              professors?: ReadonlyArray<unknown>;
              meetings?: ReadonlyArray<unknown>;
            }>("SELECT * FROM public.get_course_latest_term_groups($1, $2, $3, $4, $5, $6)", [
              params.id,
              query.campusId ?? null,
              query.academicUnitId ?? null,
              query.academicTermId ?? null,
              query.studyPlanId ?? null,
              universityId,
            ])
            .pipe(Effect.orDie);

          const termMap = yield* loadTermSummaries(
            sql,
            res.map((r) => Number(r.academic_term_id)),
          ).pipe(Effect.orDie);

          return res.map((r) => {
            const term = termMap.get(Number(r.academic_term_id));
            if (!term) {
              throw new Error(`Academic term ${r.academic_term_id} not found`);
            }
            return {
              academicTermId: Number(r.academic_term_id),
              term,
              sourceCourseId: Number(r.source_course_id),
              sourceCourseCode: r.source_course_code,
              sourceCourseName: r.source_course_name,
              groupId: Number(r.group_id),
              groupNumber: Number(r.group_number),
              groupType: r.group_type,
              capacity: Number(r.capacity),
              campusId:
                r.campus_id !== null && r.campus_id !== undefined ? Number(r.campus_id) : null,
              campusName: r.campus_name ?? null,
              professors: (r.professors ?? []) as ReadonlyArray<unknown>,
              meetings: (r.meetings ?? []) as ReadonlyArray<unknown>,
              academic_term_id: Number(r.academic_term_id),
              source_course_id: Number(r.source_course_id),
              source_course_code: r.source_course_code,
              source_course_name: r.source_course_name,
              group_id: Number(r.group_id),
              group_number: Number(r.group_number),
              group_type: r.group_type,
              campus_id:
                r.campus_id !== null && r.campus_id !== undefined ? Number(r.campus_id) : null,
              campus_name: r.campus_name ?? null,
            };
          });
        }),

      getProfessors: ({ params, query }) =>
        Effect.gen(function* () {
          const yearWindow = query.yearWindow ?? 2;
          const res = yield* sql
            .unsafe<{
              professor_id: string | number;
              professor_name: string;
              last_taught_term_id: string | number;
              groups_in_last_term_count: string | number;
              terms_taught_count: string | number;
            }>("SELECT * FROM public.get_course_recent_professors($1, $2, $3, $4, $5)", [
              params.id,
              query.campusId ?? null,
              query.academicUnitId ?? null,
              yearWindow,
              query.academicTermId ?? null,
            ])
            .pipe(Effect.orDie);

          const termMap = yield* loadTermSummaries(
            sql,
            res.map((r) => Number(r.last_taught_term_id)),
          ).pipe(Effect.orDie);

          return res.map((r) => {
            const lastTaughtTerm = termMap.get(Number(r.last_taught_term_id)) ?? null;
            return {
              professorId: Number(r.professor_id),
              professorName: r.professor_name,
              lastTaughtTermId: Number(r.last_taught_term_id),
              lastTaughtTerm,
              groupsInLastTermCount: Number(r.groups_in_last_term_count),
              termsTaughtCount: Number(r.terms_taught_count),
              professor_id: Number(r.professor_id),
              professor_name: r.professor_name,
              last_taught_term_id: Number(r.last_taught_term_id),
              last_taught_term: lastTaughtTerm,
              groups_in_last_term_count: Number(r.groups_in_last_term_count),
              terms_taught_count: Number(r.terms_taught_count),
            };
          });
        }),

      getEquivalents: ({ params, query }) =>
        Effect.gen(function* () {
          const limit = query.limit ?? 100;
          const offset = query.offset ?? 0;
          const universityId =
            (yield* universityIdForStudyPlan(sql, query.studyPlanId).pipe(Effect.orDie)) ??
            (yield* universityIdForCourse(sql, params.id).pipe(Effect.orDie));
          const res = yield* sql
            .unsafe<{
              course_id: string | number;
              course_code: string;
              course_name: string;
              course_credits?: string | number | null;
              course_weekly_hours?: string | number | null;
              relation_kind: string;
              is_placeholder?: boolean | null;
              has_offerings?: boolean | null;
              total_equivalents: string | number;
            }>("SELECT * FROM public.get_course_detail_related_courses($1, $2, $3, $4, $5)", [
              query.studyPlanId,
              params.id,
              limit,
              offset,
              universityId,
            ])
            .pipe(Effect.orDie);

          return res.map((r) => ({
            id: Number(r.course_id),
            code: r.course_code,
            name: r.course_name,
            credits:
              r.course_credits !== null && r.course_credits !== undefined
                ? Number(r.course_credits)
                : null,
            weeklyHours:
              r.course_weekly_hours !== null && r.course_weekly_hours !== undefined
                ? Number(r.course_weekly_hours)
                : null,
            relationKind: r.relation_kind,
            isPlaceholder: Boolean(r.is_placeholder),
            hasOfferings: Boolean(r.has_offerings),
            totalEquivalents: Number(r.total_equivalents),
            course_id: Number(r.course_id),
            course_code: r.course_code,
            course_name: r.course_name,
            course_credits:
              r.course_credits !== null && r.course_credits !== undefined
                ? Number(r.course_credits)
                : null,
            course_weekly_hours:
              r.course_weekly_hours !== null && r.course_weekly_hours !== undefined
                ? Number(r.course_weekly_hours)
                : null,
            relation_kind: r.relation_kind,
            is_placeholder: Boolean(r.is_placeholder),
            has_offerings: Boolean(r.has_offerings),
            total_equivalents: Number(r.total_equivalents),
          }));
        }),
    });
  }),
);

import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import type { AcademicTerm, SuggestedTermQuery, TermsQuery } from "../domain/Terms";

import { ClaustrumApi } from "../api/index";
import { requireReadInactive } from "../domain/Auth";
import { Database, type SqlClient } from "../services/Database";
import { universityIdForStudyPlan } from "./referenceSupport";

interface TermRow {
  id: string | number;
  university_id?: string | number | null;
  year: string | number;
  modality: string;
  modality_name: string;
  periods_per_year: string | number;
  period: string | number;
  is_active?: boolean | string | null;
}

const TERM_COLUMNS = `
  t.id,
  am.university_id,
  t.year,
  am.code AS modality,
  am.name AS modality_name,
  am.periods_per_year,
  t.period_number AS period,
  base.is_active
`;

const toTerm = (row: TermRow): AcademicTerm => ({
  id: Number(row.id),
  universityId: Number(row.university_id ?? 0),
  year: Number(row.year),
  modality: row.modality,
  modalityName: row.modality_name,
  periodsPerYear: Number(row.periods_per_year),
  period: Number(row.period),
  active: row.is_active === undefined || row.is_active === null ? true : Boolean(row.is_active),
});

export const termsHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "terms",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    return handlers.handleAll({
      active: ({ query }) =>
        Effect.gen(function* () {
          const res = yield* sql
            .unsafe<TermRow>(
              `SELECT ${TERM_COLUMNS}
               FROM public.get_active_academic_terms($1) t
               JOIN public.academic_modality am ON am.id = t.academic_modality_id
               JOIN public.academic_term base ON base.id = t.id
               ORDER BY t.year DESC, t.period_number DESC`,
              [query.universityId],
            )
            .pipe(Effect.orDie);

          return res.map(toTerm);
        }),

      suggested: ({ query }: { query: SuggestedTermQuery }) =>
        Effect.gen(function* () {
          if (query.studyPlanId && query.universityId) {
            const planUniversityId = yield* universityIdForStudyPlan(sql, query.studyPlanId).pipe(
              Effect.orDie,
            );
            if (planUniversityId !== query.universityId) return null;
          }
          const res = yield* sql
            .unsafe<{
              suggested_term_id?: string | number | null;
            }>("SELECT public.get_suggested_academic_term($1) AS suggested_term_id", [
              query.studyPlanId ?? null,
            ])
            .pipe(Effect.orDie);

          return res[0]?.suggested_term_id ? Number(res[0].suggested_term_id) : null;
        }),

      list: ({ query }: { query: TermsQuery }) =>
        Effect.gen(function* () {
          const includeInactive = query.includeInactive === "true";
          if (includeInactive) {
            yield* requireReadInactive();
          }

          if (query.studyPlanId) {
            const planUniversityId = yield* universityIdForStudyPlan(sql, query.studyPlanId).pipe(
              Effect.orDie,
            );
            if (planUniversityId !== query.universityId) return [];

            const res = yield* sql
              .unsafe<TermRow>(
                `SELECT ${TERM_COLUMNS}
                 FROM public.get_academic_terms_by_plan($1, $2) t
                 JOIN public.academic_modality am ON am.id = t.academic_modality_id
                 JOIN public.academic_term base ON base.id = t.id
                 ORDER BY t.year DESC, t.period_number DESC`,
                [query.studyPlanId, query.campusId ?? null],
              )
              .pipe(Effect.orDie);

            return res.map(toTerm);
          }

          const res = yield* sql
            .unsafe<TermRow>(
              `SELECT
                 t.id,
                 am.university_id,
                 t.year,
                 am.code AS modality,
                 am.name AS modality_name,
                 am.periods_per_year,
                 t.period_number AS period,
                 t.is_active
               FROM public.academic_term t
               JOIN public.academic_modality am ON am.id = t.academic_modality_id
               WHERE am.university_id = $2
                 AND ($1::boolean IS TRUE OR t.is_active = TRUE)
                 AND (
                   $3::bigint IS NULL
                   OR EXISTS (
                     SELECT 1 FROM public.course_offering co
                     WHERE co.academic_term_id = t.id AND co.campus_id = $3
                   )
                 )
               ORDER BY t.year DESC, t.period_number DESC`,
              [includeInactive, query.universityId, query.campusId ?? null],
            )
            .pipe(Effect.orDie);

          return res.map(toTerm);
        }),
    });
  }),
);

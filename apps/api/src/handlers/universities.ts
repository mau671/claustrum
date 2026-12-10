import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import { ClaustrumApi } from "../api/index";
import { Database, type SqlClient } from "../services/Database";
import { mapReadErrors, resolveUniversityBySlug } from "./writeSupport";

export const universitiesHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "universities",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    return handlers.handleAll({
      list: () =>
        Effect.gen(function* () {
          const res = yield* sql
            .unsafe<{
              id: string | number;
              name: string;
              short_name: string;
              slug: string;
              is_active: boolean;
            }>(
              "SELECT id, name, short_name, slug, is_active FROM public.university ORDER BY name ASC",
            )
            .pipe(Effect.orDie);

          return res.map((row) => ({
            id: Number(row.id),
            name: row.name,
            short_name: row.short_name,
            slug: row.slug,
            isActive: Boolean(row.is_active),
          }));
        }),

      identityConfig: ({ params }) =>
        mapReadErrors(
          Effect.gen(function* () {
            const university = yield* resolveUniversityBySlug(sql, params.shortName);
            const rows = yield* sql
              .unsafe<{
                student_id_label: string | null;
                student_id_pattern: string | null;
                student_id_example: string | null;
                student_id_confirmed: boolean;
                entry_year_mode: string;
                require_institutional_email: boolean;
              }>(
                `SELECT student_id_label, student_id_pattern, student_id_example,
                      student_id_confirmed, entry_year_mode, require_institutional_email
               FROM public.university_identity_config
               WHERE university_id = $1`,
                [university.id],
              )
              .pipe(Effect.orDie);

            const row = rows[0];
            return {
              studentIdLabel: row?.student_id_label ?? null,
              studentIdPattern: row?.student_id_pattern ?? null,
              studentIdExample: row?.student_id_example ?? null,
              studentIdConfirmed: Boolean(row?.student_id_confirmed ?? false),
              entryYearMode: row?.entry_year_mode ?? "explicit_only",
              requireInstitutionalEmail: Boolean(row?.require_institutional_email ?? false),
            };
          }),
        ),
    });
  }),
);

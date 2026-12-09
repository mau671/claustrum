import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import type { Campus, CampusesQuery } from "../domain/Campuses";

import { ClaustrumApi } from "../api/index";
import { requireReadInactive } from "../domain/Auth";
import { Database, type SqlClient } from "../services/Database";

export const campusesHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "campuses",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    return handlers.handleAll({
      list: ({ query }: { query: CampusesQuery }) =>
        Effect.gen(function* () {
          const includeAll = query.all === "true";
          const includeInactive = query.includeInactive === "true";
          if (includeInactive) {
            yield* requireReadInactive();
          }

          if (!includeAll && query.universityId) {
            const res = yield* sql
              .unsafe<{
                id: string | number;
                university_id: string | number;
                code: string;
                name: string;
              }>(
                "SELECT id, university_id, code, name FROM public.get_campuses_for_university($1) ORDER BY name ASC",
                [query.universityId],
              )
              .pipe(Effect.orDie);

            return res.map((row): Campus => ({
              id: Number(row.id),
              university_id: Number(row.university_id),
              code: row.code,
              name: row.name,
            }));
          }

          const res = yield* sql
            .unsafe<{
              id: string | number;
              university_id: string | number;
              code: string;
              name: string;
              is_active: boolean;
            }>(
              `SELECT id, university_id, code, name, is_active
               FROM public.campus
               WHERE ($3::boolean IS TRUE OR is_active = true)
                 AND ($1::bigint IS NULL OR university_id = $1)
                 AND (
                   $3::boolean IS TRUE
                   OR $2::boolean IS TRUE
                   OR code = ANY(ARRAY['AL', 'CA', 'LM', 'SC', 'SJ']::TEXT[])
                 )
               ORDER BY name ASC`,
              [query.universityId ?? null, includeAll, includeInactive],
            )
            .pipe(Effect.orDie);

          return res.map((row): Campus => ({
            id: Number(row.id),
            university_id: Number(row.university_id),
            code: row.code,
            name: row.name,
            active: Boolean(row.is_active),
          }));
        }),
    });
  }),
);

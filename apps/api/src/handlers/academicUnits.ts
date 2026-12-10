import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import type { AcademicUnit, AcademicUnitCampus, AcademicUnitsQuery } from "../domain/AcademicUnits";

import { ClaustrumApi } from "../api/index";
import { requireReadInactive } from "../domain/Auth";
import { Database, type SqlClient } from "../services/Database";
import { mapReadErrors } from "./writeSupport";

export const academicUnitsHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "academicUnits",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    return handlers.handleAll({
      list: ({ query }: { query: AcademicUnitsQuery }) =>
        mapReadErrors(
          Effect.gen(function* () {
            const includeInactive = query.includeInactive === "true";
            if (includeInactive) {
              yield* requireReadInactive();
            }

            let units: AcademicUnit[];

            if (query.withProfessors === "true") {
              const res = yield* sql.unsafe<{
                id: string | number;
                code: string;
                name: string;
                university_id: string | number;
                is_active: boolean;
              }>(
                `SELECT au.id, au.code, au.name, au.university_id, au.is_active
                 FROM public.academic_unit au
                 WHERE ($1::boolean IS TRUE OR au.is_active = TRUE)
                   AND ($2::bigint IS NULL OR au.university_id = $2)
                   AND EXISTS (
                   SELECT 1
                   FROM public.course_offering co
                   JOIN public.course_offering_group cog ON cog.course_offering_id = co.id
                   JOIN public.course_offering_group_professor cogp ON cogp.course_offering_group_id = cog.id
                   WHERE co.academic_unit_id = au.id
                 )
                 ORDER BY au.name ASC`,
                [includeInactive, query.universityId ?? null],
              );

              units = res.map((row): AcademicUnit => ({
                id: Number(row.id),
                code: row.code,
                name: row.name,
                university_id: Number(row.university_id),
                active: Boolean(row.is_active),
              }));
            } else if (query.campusId) {
              const res = yield* sql.unsafe<{
                id: string | number;
                code: string;
                name: string;
                university_id?: string | number | null;
              }>("SELECT * FROM public.get_academic_units_for_campus($1)", [query.campusId]);

              units = res.map((row): AcademicUnit => ({
                id: Number(row.id),
                code: row.code,
                name: row.name,
                university_id: row.university_id ? Number(row.university_id) : undefined,
              }));
            } else {
              const res = yield* sql.unsafe<{
                id: string | number;
                code: string;
                name: string;
                university_id: string | number;
                is_active: boolean;
              }>(
                `SELECT au.id, au.university_id, au.code, au.name, au.is_active
                 FROM public.academic_unit au
                 WHERE ($1::boolean IS TRUE OR au.is_active = TRUE)
                   AND ($2::bigint IS NULL OR au.university_id = $2)
                   AND (
                     $1::boolean IS TRUE
                     OR EXISTS (
                       SELECT 1
                       FROM public.study_plan sp
                       WHERE sp.academic_unit_id = au.id
                         AND sp.is_active = TRUE
                     )
                   )
                 ORDER BY au.name ASC`,
                [includeInactive, query.universityId ?? null],
              );

              units = res.map((row): AcademicUnit => ({
                id: Number(row.id),
                code: row.code,
                name: row.name,
                university_id: Number(row.university_id),
                active: Boolean(row.is_active),
              }));
            }

            // include=campuses applies to every branch above, not only the
            // default one.
            if (query.include !== "campuses" || units.length === 0) {
              return units;
            }

            const campusRows = yield* sql.unsafe<{
              academic_unit_id: string | number;
              id: string | number;
              code: string;
              name: string;
              is_active: boolean;
            }>(
              `SELECT auc.academic_unit_id, c.id, c.code, c.name, auc.is_active AS is_active
               FROM public.academic_unit_campus auc
               JOIN public.campus c ON c.id = auc.campus_id
               WHERE auc.academic_unit_id = ANY($1::bigint[])
                 AND ($2::boolean IS TRUE OR auc.is_active = TRUE)
                 AND ($2::boolean IS TRUE OR c.is_active = TRUE)
               ORDER BY c.name ASC`,
              [units.map((unit) => unit.id), includeInactive],
            );

            const campusesByUnit = new Map<number, AcademicUnitCampus[]>();
            for (const row of campusRows) {
              const unitId = Number(row.academic_unit_id);
              const campus = {
                id: Number(row.id),
                code: row.code,
                name: row.name,
                active: Boolean(row.is_active),
              };
              const list = campusesByUnit.get(unitId);
              if (list) list.push(campus);
              else campusesByUnit.set(unitId, [campus]);
            }

            return units.map((unit) => ({
              ...unit,
              campuses: campusesByUnit.get(unit.id) ?? [],
            }));
          }),
        ),
    });
  }),
);

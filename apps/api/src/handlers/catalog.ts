import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import type {
  AcademicTerm,
  AcademicTermEvent,
  TermEventPatch,
  TermEventPathParams,
  TermPathParams,
  TermPatch,
  TermPayload,
} from "../domain/Terms";
import type {
  AcademicUnitCreate,
  AcademicUnitPatch,
  AcademicUnitResponse,
  CampusCreate,
  CampusPatch,
  CampusResponse,
  CodeParams,
  CourseCreate,
  CoursePatch,
  CourseResponse,
  IncludeInactiveQuery,
  LevelCourseInput,
  LevelCourseResponse,
  LevelCreate,
  LevelPatch,
  LevelResponse,
  ModalityCodeParams,
  ModalityCreateItem,
  ModalityPatch,
  ModalityResponse,
  ProfessorCreate,
  ProfessorParams,
  ProfessorPatch,
  ProfessorResponse,
  RelationInput,
  RelationResponse,
  RoomCreate,
  SlugAcademicUnitsQuery,
  SlugCampusesQuery,
  SlugProfessorsQuery,
  UniversitySlugParams,
  RoomParams,
  RoomPatch,
  RoomResponse,
  StudyPlanCreate,
  StudyPlanPatch,
  StudyPlanResponse,
  StudyPlansListQuery,
  StudyPlanWithChildrenResponse,
  UnitPlanLevelParams,
  UnitPlanParams,
} from "../domain/Writes";

import { ClaustrumApi } from "../api/index";
import { WriteConflictError, WriteNotFoundError, WriteValidationError } from "../domain/Writes";
import { Database, type SqlClient } from "../services/Database";
import {
  assertInactiveAccess,
  mapReadErrors,
  mapTransaction,
  requireScopedUniversityWrite,
  resolveUniversityBySlug,
  runBatch,
  toBoolean,
} from "./writeSupport";

const ensureAcademicDegree = (sql: SqlClient, code: string | null | undefined) =>
  sql.unsafe(
    `INSERT INTO public.academic_degree (code, name)
     VALUES ($1, $1)
     ON CONFLICT (code)
     DO UPDATE SET is_active = TRUE, deactivated_at = NULL
     WHERE public.academic_degree.is_active IS DISTINCT FROM TRUE
        OR public.academic_degree.deactivated_at IS NOT NULL`,
    [code ?? "NO OTORGA"],
  );

// ---------------------------------------------------------------------------
// Row mapping
// ---------------------------------------------------------------------------

interface CampusRow {
  id: number | string;
  university_id: number | string;
  code: string;
  name: string;
  main?: boolean;
  is_active: boolean;
}
const mapCampus = (r: CampusRow): CampusResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  code: r.code,
  name: r.name,
  main: Boolean(r.main),
  active: Boolean(r.is_active),
});

interface RoomRow {
  id: number | string;
  campus_id: number | string;
  campus_code: string;
  building: string;
  number: number | string;
  code: string;
  is_active: boolean;
}
const mapRoom = (r: RoomRow): RoomResponse => ({
  id: Number(r.id),
  campusId: Number(r.campus_id),
  campusCode: r.campus_code,
  building: r.building,
  number: Number(r.number),
  code: r.code,
  active: Boolean(r.is_active),
});

interface UnitRow {
  id: number | string;
  university_id: number | string;
  code: string;
  name: string;
  is_active: boolean;
}
const mapUnit = (r: UnitRow): AcademicUnitResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  code: r.code,
  name: r.name,
  active: Boolean(r.is_active),
});

interface PlanRow {
  id: number | string;
  university_id: number | string;
  academic_unit_id: number | string;
  academic_unit_code: string;
  external_plan_id: number | string;
  name: string;
  academic_degree: string | null;
  modality: string | null;
  is_active: boolean;
}
const mapPlan = (r: PlanRow): StudyPlanResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  academicUnitId: Number(r.academic_unit_id),
  academicUnitCode: r.academic_unit_code,
  externalPlanId: String(r.external_plan_id),
  name: r.name,
  academicDegree: r.academic_degree ?? null,
  modality: r.modality ?? null,
  active: Boolean(r.is_active),
});

interface LevelRow {
  id: number | string;
  study_plan_id: number | string;
  level_number: number | string;
  level_label: string;
  is_active: boolean;
}
const mapLevel = (r: LevelRow): LevelResponse => ({
  id: Number(r.id),
  studyPlanId: Number(r.study_plan_id),
  levelNumber: Number(r.level_number),
  levelLabel: r.level_label,
  active: Boolean(r.is_active),
});

interface LevelCourseRow {
  id: number | string;
  course_id: number | string;
  course_code: string;
  course_name: string;
  credits: number | string;
  weekly_hours: number | string;
  sort_order: number | string;
  is_active?: boolean;
}
const mapLevelCourse = (r: LevelCourseRow): LevelCourseResponse => ({
  id: Number(r.id),
  courseId: Number(r.course_id),
  courseCode: r.course_code,
  courseName: r.course_name,
  credits: Number(r.credits),
  weeklyHours: Number(r.weekly_hours),
  sortOrder: Number(r.sort_order),
  ...(typeof r.is_active === "boolean" ? { active: r.is_active } : {}),
});

interface CourseRow {
  id: number | string;
  university_id: number | string;
  university_slug?: string;
  code: string;
  name: string;
  default_credits: number | string;
  default_weekly_hours: number | string;
  is_active: boolean;
}
const mapCourse = (r: CourseRow): CourseResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  universitySlug: r.university_slug ?? "",
  code: r.code,
  name: r.name,
  defaultCredits: Number(r.default_credits),
  defaultWeeklyHours: Number(r.default_weekly_hours),
  active: Boolean(r.is_active),
});

interface ProfessorRow {
  id: number | string;
  university_id: number | string;
  university_slug?: string;
  full_name: string;
  is_active: boolean;
}
const mapProfessor = (r: ProfessorRow): ProfessorResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  universitySlug: r.university_slug ?? "",
  fullName: r.full_name,
  active: Boolean(r.is_active),
});

interface ModalityRow {
  id: number | string;
  university_id: number | string;
  code: string;
  name: string;
  periods_per_year: number | string;
  is_active: boolean;
}
const mapModality = (r: ModalityRow): ModalityResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  code: r.code,
  name: r.name,
  periodsPerYear: Number(r.periods_per_year),
  active: Boolean(r.is_active),
});

interface RelationRow {
  id: number | string;
  study_plan_id: number | string;
  from_course_id: number | string;
  from_course_code: string;
  to_course_id: number | string;
  to_course_code: string;
  relation_type: string;
  is_active: boolean;
}
const mapRelation = (r: RelationRow): RelationResponse => ({
  id: Number(r.id),
  studyPlanId: Number(r.study_plan_id),
  fromCourseId: Number(r.from_course_id),
  fromCourseCode: r.from_course_code,
  toCourseId: Number(r.to_course_id),
  toCourseCode: r.to_course_code,
  relationType: r.relation_type,
  active: Boolean(r.is_active),
});

interface TermRow {
  id: number | string;
  university_id: number | string;
  year: number | string;
  modality: string;
  modality_name: string;
  periods_per_year: number | string;
  period: number | string;
  is_active: boolean;
}
const mapTerm = (r: TermRow): AcademicTerm => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  year: Number(r.year),
  modality: r.modality,
  modalityName: r.modality_name,
  periodsPerYear: Number(r.periods_per_year),
  period: Number(r.period),
  active: Boolean(r.is_active),
});

interface EventRow {
  id: number | string;
  academic_term_id: number | string;
  type: string;
  name: string;
  starts_on: string;
  ends_on: string;
  is_active: boolean;
}
const toDateOnly = (value: unknown): string => {
  if (value instanceof Date) return value.toISOString().slice(0, 10);
  return String(value).slice(0, 10);
};

const mapEvent = (r: EventRow): AcademicTermEvent => ({
  id: Number(r.id),
  termId: Number(r.academic_term_id),
  type: r.type,
  name: r.name,
  startsOn: toDateOnly(r.starts_on),
  endsOn: toDateOnly(r.ends_on),
  active: Boolean(r.is_active),
});

// ---------------------------------------------------------------------------
// Resolution helpers
// ---------------------------------------------------------------------------

/**
 * The university always comes from the path slug. Payloads that carry a
 * different `universityId` are rejected with 400 instead of silently moving
 * the row to another tenant.
 */
const assertPayloadUniversity = (
  payloadUniversityId: number | undefined,
  universityId: number,
): Effect.Effect<void, WriteValidationError> =>
  payloadUniversityId !== undefined && payloadUniversityId !== universityId
    ? Effect.fail(
        new WriteValidationError({
          error: "La universidad indicada no corresponde a la ruta",
          path: "universityId",
        }),
      )
    : Effect.void;

const resolveCampusId = (
  sql: SqlClient,
  code: string,
  universityId: number,
): Effect.Effect<number, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string }>(
      "SELECT id FROM public.campus WHERE university_id = $2 AND code = $1",
      [code, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: `Campus ${code} no encontrado` });
    }
    return Number(rows[0].id);
  });

const resolveCampusIdsByCode = (
  sql: SqlClient,
  codes: readonly string[],
  universityId: number,
): Effect.Effect<Map<string, { id: number; is_active: boolean }>, Error> =>
  Effect.gen(function* () {
    const unique = [...new Set(codes.filter((code) => code.length > 0))];
    if (unique.length === 0) return new Map();
    const rows = yield* sql.unsafe<{ id: number | string; code: string; is_active: boolean }>(
      "SELECT id, code, is_active FROM public.campus WHERE university_id = $2 AND code = ANY($1::text[])",
      [unique, universityId],
    );
    return new Map(
      rows.map((row) => [row.code, { id: Number(row.id), is_active: Boolean(row.is_active) }]),
    );
  });

const resolveUnitId = (
  sql: SqlClient,
  code: string,
  universityId: number,
): Effect.Effect<number, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string }>(
      "SELECT id FROM public.academic_unit WHERE university_id = $2 AND code = $1",
      [code, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: `Unidad académica ${code} no encontrada` });
    }
    return Number(rows[0].id);
  });

const resolvePlanId = (
  sql: SqlClient,
  unitCode: string,
  externalPlanId: string,
  universityId: number,
): Effect.Effect<number, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string }>(
      `SELECT sp.id
       FROM public.study_plan sp
       JOIN public.academic_unit au ON au.id = sp.academic_unit_id
       WHERE au.university_id = $3 AND au.code = $1 AND sp.external_plan_id = $2`,
      [unitCode, externalPlanId, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({
        error: `Plan ${unitCode}/${externalPlanId} no encontrado`,
      });
    }
    return Number(rows[0].id);
  });

const resolveLevelId = (
  sql: SqlClient,
  planId: number,
  levelNumber: number,
): Effect.Effect<number, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string }>(
      "SELECT id FROM public.study_plan_level WHERE study_plan_id = $1 AND level_number = $2",
      [planId, levelNumber],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({
        error: `Nivel ${levelNumber} no encontrado`,
      });
    }
    return Number(rows[0].id);
  });

// Locking parent resolvers for create/replace paths: take FOR UPDATE on the
// parent row (callers run inside a transaction) so concurrent replacements
// serialize instead of interleaving. Callers reject inactive parents so an
// active child is never created under an inactive parent; the plain
// resolvers above stay unchanged for reads and publisher restores, which
// reactivate parents through their own create endpoints first.
interface ParentRow {
  id: number | string;
  is_active: boolean;
}

const lockParentRow = (
  sql: SqlClient,
  query: string,
  params: readonly unknown[],
  notFoundMessage: string,
): Effect.Effect<{ id: number; is_active: boolean }, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<ParentRow>(query, [...params]);
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: notFoundMessage });
    }
    return { id: Number(rows[0].id), is_active: Boolean(rows[0].is_active) };
  });

const lockCampusByCode = (sql: SqlClient, code: string, universityId: number) =>
  lockParentRow(
    sql,
    "SELECT id, is_active FROM public.campus WHERE university_id = $2 AND code = $1 FOR UPDATE",
    [code, universityId],
    `Campus ${code} no encontrado`,
  );

const lockUnitByCode = (sql: SqlClient, code: string, universityId: number) =>
  lockParentRow(
    sql,
    "SELECT id, is_active FROM public.academic_unit WHERE university_id = $2 AND code = $1 FOR UPDATE",
    [code, universityId],
    `Unidad académica ${code} no encontrada`,
  );

const lockPlan = (sql: SqlClient, unitCode: string, externalPlanId: string, universityId: number) =>
  lockParentRow(
    sql,
    `SELECT sp.id, sp.is_active
     FROM public.study_plan sp
     JOIN public.academic_unit au ON au.id = sp.academic_unit_id
     WHERE au.university_id = $3 AND au.code = $1 AND sp.external_plan_id = $2
     FOR UPDATE OF sp`,
    [unitCode, externalPlanId, universityId],
    `Plan ${unitCode}/${externalPlanId} no encontrado`,
  );

const lockLevelByPlan = (sql: SqlClient, planId: number, levelNumber: number) =>
  lockParentRow(
    sql,
    `SELECT id, is_active FROM public.study_plan_level
     WHERE study_plan_id = $1 AND level_number = $2 FOR UPDATE`,
    [planId, levelNumber],
    `Nivel ${levelNumber} no encontrado`,
  );

const resolveCourseIdsByCode = (
  sql: SqlClient,
  codes: readonly string[],
  universityId: number,
): Effect.Effect<Map<string, { id: number; is_active: boolean }>, Error> =>
  Effect.gen(function* () {
    const unique = [...new Set(codes.filter((code) => code.length > 0))];
    if (unique.length === 0) return new Map();
    const rows = yield* sql.unsafe<{ id: number | string; code: string; is_active: boolean }>(
      "SELECT id, code, is_active FROM public.course WHERE university_id = $2 AND code = ANY($1::text[])",
      [unique, universityId],
    );
    return new Map(
      rows.map((row) => [row.code, { id: Number(row.id), is_active: Boolean(row.is_active) }]),
    );
  });

const resolveModality = (
  sql: SqlClient,
  code: string,
  universityId: number,
): Effect.Effect<{ id: number; code: string; name: string }, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string; code: string; name: string }>(
      "SELECT id, code, name FROM public.academic_modality WHERE university_id = $2 AND code = $1",
      [code, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteValidationError({ error: `Modalidad ${code} no encontrada` });
    }
    return { id: Number(rows[0].id), code: rows[0].code, name: rows[0].name };
  });

const resolveTermByPath = (
  sql: SqlClient,
  params: TermPathParams,
  universityId: number,
): Effect.Effect<TermRow, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<TermRow>(
      `SELECT at.id, am.university_id, at.year, am.code AS modality, am.name AS modality_name,
              am.periods_per_year, at.period_number AS period, at.is_active
       FROM public.academic_term at
       JOIN public.academic_modality am ON am.id = at.academic_modality_id
       WHERE am.university_id = $4 AND at.year = $1 AND am.code = $2 AND at.period_number = $3`,
      [params.year, params.modality, params.period, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: "Periodo académico no encontrado" });
    }
    return rows[0];
  });

// ---------------------------------------------------------------------------
// Offering cascade helper
// ---------------------------------------------------------------------------

const deactivateOfferingsWhere = (
  sql: SqlClient,
  whereSql: string,
  params: ReadonlyArray<unknown>,
): Effect.Effect<void, Error> =>
  Effect.gen(function* () {
    yield* sql.unsafe(
      `UPDATE public.course_offering_group_professor
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_group_id IN (
         SELECT g.id FROM public.course_offering_group g
         JOIN public.course_offering co ON co.id = g.course_offering_id
         WHERE ${whereSql}
       )
         AND is_active = TRUE`,
      params,
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_meeting
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_group_id IN (
         SELECT g.id FROM public.course_offering_group g
         JOIN public.course_offering co ON co.id = g.course_offering_id
         WHERE ${whereSql}
       )
         AND is_active = TRUE`,
      params,
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_group
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_id IN (
         SELECT co.id FROM public.course_offering co WHERE ${whereSql}
       )
         AND is_active = TRUE`,
      params,
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering co
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE ${whereSql}
         AND co.is_active = TRUE`,
      params,
    );
  });

// ---------------------------------------------------------------------------
// Handler
// ---------------------------------------------------------------------------

export const catalogHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "catalog",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    // -------------------------------------------------------------------
    // Campuses
    // -------------------------------------------------------------------
    const createCampus = (shortName: string, payload: CampusCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, shortName);
        const universityId = university.id;
        yield* assertPayloadUniversity(payload.universityId, universityId);
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          "SELECT id, is_active FROM public.campus WHERE university_id = $2 AND code = $1 FOR UPDATE",
          [payload.code, universityId],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `El campus ${payload.code} ya existe`,
            });
          }
          const rows = yield* sql.unsafe<CampusRow>(
            `UPDATE public.campus
             SET name = $2, main = $3, is_active = TRUE, deactivated_at = NULL
             WHERE id = $1
             RETURNING id, university_id, code, name, main, is_active`,
            [existing[0].id, payload.name, payload.main ?? false],
          );
          return mapCampus(rows[0]);
        }

        const rows = yield* sql.unsafe<CampusRow>(
          `INSERT INTO public.campus (university_id, code, name, main)
           VALUES ($1, $2, $3, $4)
           RETURNING id, university_id, code, name, main, is_active`,
          [universityId, payload.code, payload.name, payload.main ?? false],
        );
        return mapCampus(rows[0]);
      });

    const patchCampus = (params: CodeParams, payload: CampusPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        yield* assertPayloadUniversity(payload.universityId, university.id);
        const paramsSql: unknown[] = [params.code, university.id];
        const assignments: string[] = [];
        if (payload.name !== undefined) {
          paramsSql.push(payload.name);
          assignments.push(`name = $${paramsSql.length}`);
        }
        if (payload.main !== undefined) {
          paramsSql.push(payload.main);
          assignments.push(`main = $${paramsSql.length}`);
        }
        if (payload.active !== undefined) {
          paramsSql.push(payload.active);
          assignments.push(`is_active = $${paramsSql.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<CampusRow>(
          `UPDATE public.campus SET ${assignments.join(", ")}
           WHERE code = $1 AND university_id = $2
           RETURNING id, university_id, code, name, main, is_active`,
          paramsSql,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: `Campus ${params.code} no encontrado` });
        }
        return mapCampus(rows[0]);
      });

    const deleteCampus = (params: CodeParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<{ id: number | string }>(
          "SELECT id FROM public.campus WHERE university_id = $2 AND code = $1",
          [params.code, university.id],
        );
        if (!rows[0]) return;

        yield* sql.unsafe(
          `UPDATE public.campus SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.room SET is_active = FALSE, deactivated_at = NOW()
           WHERE campus_id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.academic_unit_campus SET is_active = FALSE, deactivated_at = NOW()
           WHERE campus_id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_campus SET is_active = FALSE, deactivated_at = NOW()
           WHERE campus_id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* deactivateOfferingsWhere(sql, "co.campus_id = $1", [rows[0].id]);
      });

    // -------------------------------------------------------------------
    // Rooms
    // -------------------------------------------------------------------
    const listRooms = (params: CodeParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        if (includeInactive) {
          yield* assertInactiveAccess(true);
        }
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const campusId = yield* resolveCampusId(sql, params.code, university.id);

        const rows = yield* sql.unsafe<RoomRow>(
          `SELECT r.id, r.campus_id, c.code AS campus_code, r.building, r.number, r.code,
                  r.is_active
           FROM public.room r
           JOIN public.campus c ON c.id = r.campus_id
           WHERE r.campus_id = $1
             AND ($2::boolean IS TRUE OR r.is_active = TRUE)
           ORDER BY r.building, r.number`,
          [campusId, includeInactive],
        );
        return rows.map(mapRoom);
      });

    const createRoom = (params: CodeParams, payload: RoomCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const campus = yield* lockCampusByCode(sql, params.code, university.id);
        if (!campus.is_active) {
          return yield* new WriteValidationError({
            error: `El campus ${params.code} está inactivo`,
          });
        }
        const campusId = campus.id;
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          `SELECT id, is_active FROM public.room
           WHERE campus_id = $1 AND building = $2 AND number = $3 FOR UPDATE`,
          [campusId, payload.building, payload.number],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `El aula ${params.code}/${payload.building}-${payload.number} ya existe`,
            });
          }
          const restored = yield* sql.unsafe<RoomRow>(
            `UPDATE public.room r
             SET is_active = TRUE, deactivated_at = NULL
             WHERE r.id = $1
             RETURNING r.id, r.campus_id,
                       (SELECT code FROM public.campus WHERE id = r.campus_id) AS campus_code,
                       r.building, r.number, r.code, r.is_active`,
            [existing[0].id],
          );
          return mapRoom(restored[0]);
        }

        const rows = yield* sql.unsafe<RoomRow>(
          `INSERT INTO public.room (campus_id, building, number)
           VALUES ($1, $2, $3)
           RETURNING id, campus_id,
                     (SELECT code FROM public.campus WHERE id = $1) AS campus_code,
                     building, number, code, is_active`,
          [campusId, payload.building, payload.number],
        );
        return mapRoom(rows[0]);
      });

    const patchRoom = (params: RoomParams, payload: RoomPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const campusId = yield* resolveCampusId(sql, params.code, university.id);
        const rows = yield* sql.unsafe<RoomRow>(
          `SELECT r.id, r.campus_id, c.code AS campus_code, r.building, r.number, r.code,
                  r.is_active
           FROM public.room r
           JOIN public.campus c ON c.id = r.campus_id
           WHERE r.campus_id = $1 AND r.building = $2 AND r.number = $3
           FOR UPDATE`,
          [campusId, params.building, params.number],
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: "Aula no encontrada" });
        }
        if (payload.active !== undefined) {
          const updated = yield* sql.unsafe<RoomRow>(
            `UPDATE public.room r
             SET is_active = $1,
                 deactivated_at = CASE WHEN $1 THEN NULL ELSE NOW() END
             WHERE r.id = $2
             RETURNING r.id, r.campus_id, $3::text AS campus_code,
                       r.building, r.number, r.code, r.is_active`,
            [payload.active, rows[0].id, rows[0].campus_code],
          );
          return mapRoom(updated[0]);
        }
        return mapRoom(rows[0]);
      });

    const deleteRoom = (params: RoomParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        yield* sql.unsafe(
          `UPDATE public.room r
           SET is_active = FALSE, deactivated_at = NOW()
           FROM public.campus c
           WHERE r.campus_id = c.id AND c.university_id = $4 AND c.code = $1
             AND r.building = $2 AND r.number = $3
             AND r.is_active = TRUE`,
          [params.code, params.building, params.number, university.id],
        );
      });

    // -------------------------------------------------------------------
    // Academic units
    // -------------------------------------------------------------------
    const createUnit = (shortName: string, payload: AcademicUnitCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, shortName);
        const universityId = university.id;
        yield* assertPayloadUniversity(payload.universityId, universityId);
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          "SELECT id, is_active FROM public.academic_unit WHERE university_id = $2 AND code = $1 FOR UPDATE",
          [payload.code, universityId],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `La unidad académica ${payload.code} ya existe`,
            });
          }
          const rows = yield* sql.unsafe<UnitRow>(
            `UPDATE public.academic_unit
             SET name = $2, is_active = TRUE, deactivated_at = NULL
             WHERE id = $1
             RETURNING id, university_id, code, name, is_active`,
            [existing[0].id, payload.name],
          );
          return mapUnit(rows[0]);
        }

        const rows = yield* sql.unsafe<UnitRow>(
          `INSERT INTO public.academic_unit (university_id, code, name)
           VALUES ($1, $2, $3)
           RETURNING id, university_id, code, name, is_active`,
          [universityId, payload.code, payload.name],
        );
        return mapUnit(rows[0]);
      });

    const patchUnit = (params: CodeParams, payload: AcademicUnitPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        yield* assertPayloadUniversity(payload.universityId, university.id);
        const values: unknown[] = [params.code, university.id];
        const assignments: string[] = [];
        if (payload.name !== undefined) {
          values.push(payload.name);
          assignments.push(`name = $${values.length}`);
        }
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<UnitRow>(
          `UPDATE public.academic_unit SET ${assignments.join(", ")}
           WHERE code = $1 AND university_id = $2
           RETURNING id, university_id, code, name, is_active`,
          values,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({
            error: `Unidad académica ${params.code} no encontrada`,
          });
        }
        return mapUnit(rows[0]);
      });

    const deleteUnit = (params: CodeParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<{ id: number | string }>(
          "SELECT id FROM public.academic_unit WHERE university_id = $2 AND code = $1",
          [params.code, university.id],
        );
        if (!rows[0]) return;

        yield* sql.unsafe(
          `UPDATE public.academic_unit SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan SET is_active = FALSE, deactivated_at = NOW()
           WHERE academic_unit_id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_level SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id IN (SELECT id FROM public.study_plan WHERE academic_unit_id = $1)
             AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_level_course SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_level_id IN (
             SELECT id FROM public.study_plan_level
             WHERE study_plan_id IN (SELECT id FROM public.study_plan WHERE academic_unit_id = $1)
           )
             AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.course_relation SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id IN (SELECT id FROM public.study_plan WHERE academic_unit_id = $1)
             AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_campus SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id IN (SELECT id FROM public.study_plan WHERE academic_unit_id = $1)
             AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.academic_unit_campus SET is_active = FALSE, deactivated_at = NOW()
           WHERE academic_unit_id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* deactivateOfferingsWhere(sql, "co.academic_unit_id = $1", [rows[0].id]);
      });

    // -------------------------------------------------------------------
    // Unit campuses
    // -------------------------------------------------------------------
    const listUnitCampuses = (params: CodeParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const unitId = yield* resolveUnitId(sql, params.code, university.id);

        const rows = yield* sql.unsafe<CampusRow>(
          `SELECT c.id, c.university_id, c.code, c.name, c.main, auc.is_active AS is_active
           FROM public.academic_unit_campus auc
           JOIN public.campus c ON c.id = auc.campus_id
           WHERE auc.academic_unit_id = $1
             AND ($2::boolean IS TRUE OR c.is_active = TRUE)
             AND ($2::boolean IS TRUE OR auc.is_active = TRUE)
           ORDER BY c.name`,
          [unitId, includeInactive],
        );
        return rows.map(mapCampus);
      });

    const replaceUnitCampuses = (params: CodeParams, campusCodes: readonly string[]) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const unit = yield* lockUnitByCode(sql, params.code, university.id);
        if (!unit.is_active) {
          return yield* new WriteValidationError({
            error: `La unidad académica ${params.code} está inactiva`,
          });
        }
        const unitId = unit.id;
        const uniqueCodes = [...new Set(campusCodes)];
        const byCode = yield* resolveCampusIdsByCode(sql, uniqueCodes, university.id);
        const campusIds: number[] = [];
        for (const code of uniqueCodes) {
          const campus = byCode.get(code);
          if (campus === undefined) {
            return yield* new WriteNotFoundError({ error: `Campus ${code} no encontrado` });
          }
          if (!campus.is_active) {
            return yield* new WriteValidationError({ error: `El campus ${code} está inactivo` });
          }
          campusIds.push(campus.id);
        }
        if (campusIds.length > 0) {
          yield* sql.unsafe(
            `INSERT INTO public.academic_unit_campus (academic_unit_id, campus_id)
             SELECT $1, d.campus_id
             FROM unnest($2::bigint[]) AS d(campus_id)
             ON CONFLICT (academic_unit_id, campus_id)
             DO UPDATE SET is_active = TRUE, deactivated_at = NULL
             WHERE public.academic_unit_campus.is_active IS DISTINCT FROM TRUE
                OR public.academic_unit_campus.deactivated_at IS NOT NULL`,
            [unitId, campusIds],
          );
        }
        yield* sql.unsafe(
          `UPDATE public.academic_unit_campus
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE academic_unit_id = $1 AND is_active = TRUE
             AND NOT (campus_id = ANY($2::bigint[]))`,
          [unitId, campusIds],
        );

        const rows = yield* sql.unsafe<CampusRow>(
          `SELECT c.id, c.university_id, c.code, c.name, c.main, auc.is_active AS is_active
           FROM public.academic_unit_campus auc
           JOIN public.campus c ON c.id = auc.campus_id
           WHERE auc.academic_unit_id = $1
             AND auc.is_active = TRUE
           ORDER BY c.name`,
          [unitId],
        );
        return rows.map(mapCampus);
      });

    // -------------------------------------------------------------------
    // Study plans
    // -------------------------------------------------------------------
    const planSelect = `
      SELECT sp.id, au.university_id, sp.academic_unit_id, au.code AS academic_unit_code,
             sp.external_plan_id, sp.name, sp.academic_degree,
             am.code AS modality, sp.is_active
      FROM public.study_plan sp
      JOIN public.academic_unit au ON au.id = sp.academic_unit_id
      LEFT JOIN public.academic_modality am ON am.id = sp.academic_modality_id`;

    const listStudyPlans = (params: CodeParams, query: StudyPlansListQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const unitId = yield* resolveUnitId(sql, params.code, university.id);

        const rows = yield* sql.unsafe<PlanRow>(
          `${planSelect}
           WHERE sp.academic_unit_id = $1
             AND ($2::boolean IS TRUE OR sp.is_active = TRUE)
           ORDER BY sp.external_plan_id DESC`,
          [unitId, includeInactive],
        );
        const plans = rows.map(mapPlan);
        if (query.include !== "children" || plans.length === 0) return plans;

        const planIds = plans.map((plan) => plan.id);

        const campusRows = yield* sql.unsafe<CampusRow & { study_plan_id: number | string }>(
          `SELECT spc.study_plan_id, c.id, c.university_id, c.code, c.name, c.main, spc.is_active AS is_active
           FROM public.study_plan_campus spc
           JOIN public.campus c ON c.id = spc.campus_id
           WHERE spc.study_plan_id = ANY($1::bigint[])
             AND ($2::boolean IS TRUE OR spc.is_active = TRUE)
             AND ($2::boolean IS TRUE OR c.is_active = TRUE)
           ORDER BY c.name ASC`,
          [planIds, includeInactive],
        );

        const campusesByPlan = new Map<number, CampusResponse[]>();
        for (const row of campusRows) {
          const planId = Number(row.study_plan_id);
          const campus = mapCampus(row);
          const list = campusesByPlan.get(planId);
          if (list) list.push(campus);
          else campusesByPlan.set(planId, [campus]);
        }

        const levelRows = yield* sql.unsafe<LevelRow>(
          `SELECT id, study_plan_id, level_number, level_label, is_active
           FROM public.study_plan_level
           WHERE study_plan_id = ANY($1::bigint[])
             AND ($2::boolean IS TRUE OR is_active = TRUE)
           ORDER BY level_number ASC`,
          [planIds, includeInactive],
        );

        const levelsByPlan = new Map<number, LevelResponse[]>();
        const levelIds: number[] = [];
        for (const row of levelRows) {
          const planId = Number(row.study_plan_id);
          const level = mapLevel(row);
          levelIds.push(level.id);
          const list = levelsByPlan.get(planId);
          if (list) list.push(level);
          else levelsByPlan.set(planId, [level]);
        }

        const levelCourseRows =
          levelIds.length === 0
            ? []
            : yield* sql.unsafe<LevelCourseRow & { study_plan_level_id: number | string }>(
                `SELECT splc.study_plan_level_id, splc.id, splc.course_id,
                          c.code AS course_code, c.name AS course_name,
                          splc.credits, splc.weekly_hours, splc.sort_order, splc.is_active
                   FROM public.study_plan_level_course splc
                   JOIN public.course c ON c.id = splc.course_id
                   WHERE splc.study_plan_level_id = ANY($1::bigint[])
                     AND ($2::boolean IS TRUE OR splc.is_active = TRUE)
                   ORDER BY splc.sort_order, c.code ASC`,
                [levelIds, includeInactive],
              );

        const coursesByLevel = new Map<number, LevelCourseResponse[]>();
        for (const row of levelCourseRows) {
          const levelId = Number(row.study_plan_level_id);
          const course = mapLevelCourse(row);
          const list = coursesByLevel.get(levelId);
          if (list) list.push(course);
          else coursesByLevel.set(levelId, [course]);
        }

        const relationRows = yield* sql.unsafe<
          RelationRow & { from_course_code: string; to_course_code: string }
        >(
          `SELECT cr.id, cr.study_plan_id, cr.from_course_id, fc.code AS from_course_code,
                  cr.to_course_id, tc.code AS to_course_code, cr.relation_type, cr.is_active
           FROM public.course_relation cr
           JOIN public.course fc ON fc.id = cr.from_course_id
           JOIN public.course tc ON tc.id = cr.to_course_id
           WHERE cr.study_plan_id = ANY($1::bigint[])
             AND ($2::boolean IS TRUE OR cr.is_active = TRUE)
           ORDER BY cr.id ASC`,
          [planIds, includeInactive],
        );

        const relationsByPlan = new Map<number, RelationResponse[]>();
        for (const row of relationRows) {
          const planId = Number(row.study_plan_id);
          const relation = mapRelation(row);
          const list = relationsByPlan.get(planId);
          if (list) list.push(relation);
          else relationsByPlan.set(planId, [relation]);
        }

        return plans.map((plan): StudyPlanWithChildrenResponse => ({
          ...plan,
          campuses: campusesByPlan.get(plan.id) ?? [],
          levels: (levelsByPlan.get(plan.id) ?? []).map((level) => ({
            ...level,
            courses: coursesByLevel.get(level.id) ?? [],
          })),
          relations: relationsByPlan.get(plan.id) ?? [],
        }));
      });

    const createStudyPlan = (params: CodeParams, payload: StudyPlanCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const unitCode = params.code;
        const unit = yield* lockUnitByCode(sql, unitCode, university.id);
        if (!unit.is_active) {
          return yield* new WriteValidationError({
            error: `La unidad académica ${unitCode} está inactiva`,
          });
        }
        const unitId = unit.id;
        const modalityId = (yield* resolveModality(sql, payload.modality, university.id)).id;
        const academicDegree = payload.academicDegree ?? "NO OTORGA";
        yield* ensureAcademicDegree(sql, academicDegree);

        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          `SELECT id, is_active FROM public.study_plan
           WHERE academic_unit_id = $1 AND external_plan_id = $2 FOR UPDATE`,
          [unitId, payload.externalPlanId],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `El plan ${unitCode}/${payload.externalPlanId} ya existe`,
            });
          }
          yield* sql.unsafe(
            `UPDATE public.study_plan
             SET name = $2, academic_degree = $3, academic_modality_id = COALESCE($4, academic_modality_id),
                 first_level_number = COALESCE($5, first_level_number),
                 is_active = TRUE, deactivated_at = NULL
             WHERE id = $1`,
            [
              existing[0].id,
              payload.name,
              academicDegree,
              modalityId,
              payload.firstLevelNumber ?? null,
            ],
          );
          const rows = yield* sql.unsafe<PlanRow>(`${planSelect} WHERE sp.id = $1`, [
            existing[0].id,
          ]);
          return mapPlan(rows[0]);
        }

        const inserted = yield* sql.unsafe<{ id: number | string }>(
          `INSERT INTO public.study_plan
             (academic_unit_id, academic_modality_id, external_plan_id, name, academic_degree, first_level_number)
           VALUES ($1, $2, $3, $4, $5, $6)
           RETURNING id`,
          [
            unitId,
            modalityId,
            payload.externalPlanId,
            payload.name,
            academicDegree,
            payload.firstLevelNumber ?? 0,
          ],
        );
        const rows = yield* sql.unsafe<PlanRow>(`${planSelect} WHERE sp.id = $1`, [inserted[0].id]);
        return mapPlan(rows[0]);
      });

    const patchStudyPlan = (params: UnitPlanParams, payload: StudyPlanPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const planId = yield* resolvePlanId(sql, params.code, params.externalPlanId, university.id);
        const values: unknown[] = [planId];
        const assignments: string[] = [];
        if (payload.name !== undefined) {
          values.push(payload.name);
          assignments.push(`name = $${values.length}`);
        }
        if (payload.academicDegree !== undefined) {
          const academicDegree = payload.academicDegree ?? "NO OTORGA";
          yield* ensureAcademicDegree(sql, academicDegree);
          values.push(academicDegree);
          assignments.push(`academic_degree = $${values.length}`);
        }
        if (payload.modality !== undefined) {
          const modality = yield* resolveModality(sql, payload.modality, university.id);
          values.push(modality.id);
          assignments.push(`academic_modality_id = $${values.length}`);
        }
        if (payload.firstLevelNumber !== undefined) {
          values.push(payload.firstLevelNumber);
          assignments.push(`first_level_number = $${values.length}`);
        }
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<PlanRow>(
          `UPDATE public.study_plan SET ${assignments.join(", ")}
           WHERE id = $1
           RETURNING id`,
          values,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: "Plan de estudios no encontrado" });
        }
        const refreshed = yield* sql.unsafe<PlanRow>(`${planSelect} WHERE sp.id = $1`, [planId]);
        return mapPlan(refreshed[0]);
      });

    const deleteStudyPlan = (params: UnitPlanParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const planRows = yield* sql.unsafe<{ id: number | string }>(
          `SELECT sp.id
           FROM public.study_plan sp
           JOIN public.academic_unit au ON au.id = sp.academic_unit_id
           WHERE au.university_id = $3 AND au.code = $1 AND sp.external_plan_id = $2`,
          [params.code, params.externalPlanId, university.id],
        );
        if (!planRows[0]) return;
        const planId = Number(planRows[0].id);
        yield* sql.unsafe(
          `UPDATE public.study_plan SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [planId],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_level SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id = $1 AND is_active = TRUE`,
          [planId],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_campus SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id = $1 AND is_active = TRUE`,
          [planId],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_level_course SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_level_id IN (
             SELECT id FROM public.study_plan_level WHERE study_plan_id = $1
           )
             AND is_active = TRUE`,
          [planId],
        );
        yield* sql.unsafe(
          `UPDATE public.course_relation SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id = $1 AND is_active = TRUE`,
          [planId],
        );
      });

    // -------------------------------------------------------------------
    // Plan campuses
    // -------------------------------------------------------------------
    const listPlanCampuses = (params: UnitPlanParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const planId = yield* resolvePlanId(sql, params.code, params.externalPlanId, university.id);

        const rows = yield* sql.unsafe<CampusRow>(
          `SELECT c.id, c.university_id, c.code, c.name, c.main, spc.is_active AS is_active
           FROM public.study_plan_campus spc
           JOIN public.campus c ON c.id = spc.campus_id
           WHERE spc.study_plan_id = $1
             AND ($2::boolean IS TRUE OR c.is_active = TRUE)
             AND ($2::boolean IS TRUE OR spc.is_active = TRUE)
           ORDER BY c.name`,
          [planId, includeInactive],
        );
        return rows.map(mapCampus);
      });

    const replacePlanCampuses = (params: UnitPlanParams, campusCodes: readonly string[]) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const plan = yield* lockPlan(sql, params.code, params.externalPlanId, university.id);
        if (!plan.is_active) {
          return yield* new WriteValidationError({ error: "El plan de estudios está inactivo" });
        }
        const planId = plan.id;
        const uniqueCodes = [...new Set(campusCodes)];
        const byCode = yield* resolveCampusIdsByCode(sql, uniqueCodes, university.id);
        const campusIds: number[] = [];
        for (const code of uniqueCodes) {
          const campus = byCode.get(code);
          if (campus === undefined) {
            return yield* new WriteNotFoundError({ error: `Campus ${code} no encontrado` });
          }
          if (!campus.is_active) {
            return yield* new WriteValidationError({ error: `El campus ${code} está inactivo` });
          }
          campusIds.push(campus.id);
        }
        if (campusIds.length > 0) {
          yield* sql.unsafe(
            `INSERT INTO public.study_plan_campus (study_plan_id, campus_id)
             SELECT $1, d.campus_id
             FROM unnest($2::bigint[]) AS d(campus_id)
             ON CONFLICT (study_plan_id, campus_id)
             DO UPDATE SET is_active = TRUE, deactivated_at = NULL
             WHERE public.study_plan_campus.is_active IS DISTINCT FROM TRUE
                OR public.study_plan_campus.deactivated_at IS NOT NULL`,
            [planId, campusIds],
          );
        }
        yield* sql.unsafe(
          `UPDATE public.study_plan_campus
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_id = $1 AND is_active = TRUE
             AND NOT (campus_id = ANY($2::bigint[]))`,
          [planId, campusIds],
        );

        const rows = yield* sql.unsafe<CampusRow>(
          `SELECT c.id, c.university_id, c.code, c.name, c.main, spc.is_active AS is_active
           FROM public.study_plan_campus spc
           JOIN public.campus c ON c.id = spc.campus_id
           WHERE spc.study_plan_id = $1
             AND spc.is_active = TRUE
           ORDER BY c.name`,
          [planId],
        );
        return rows.map(mapCampus);
      });

    // -------------------------------------------------------------------
    // Levels
    // -------------------------------------------------------------------
    const levelSelect = `
      SELECT spl.id, spl.study_plan_id, spl.level_number, spl.level_label, spl.is_active
      FROM public.study_plan_level spl`;

    const listLevels = (params: UnitPlanParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const planId = yield* resolvePlanId(sql, params.code, params.externalPlanId, university.id);

        const rows = yield* sql.unsafe<LevelRow>(
          `${levelSelect}
           WHERE spl.study_plan_id = $1
             AND ($2::boolean IS TRUE OR spl.is_active = TRUE)
           ORDER BY spl.level_number`,
          [planId, includeInactive],
        );
        return rows.map(mapLevel);
      });

    const createLevel = (params: UnitPlanParams, payload: LevelCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const plan = yield* lockPlan(sql, params.code, params.externalPlanId, university.id);
        if (!plan.is_active) {
          return yield* new WriteValidationError({ error: "El plan de estudios está inactivo" });
        }
        const planId = plan.id;
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          `SELECT id, is_active FROM public.study_plan_level
           WHERE study_plan_id = $1 AND level_number = $2 FOR UPDATE`,
          [planId, payload.levelNumber],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `El nivel ${payload.levelNumber} ya existe en el plan`,
            });
          }
          const rows = yield* sql.unsafe<LevelRow>(
            `UPDATE public.study_plan_level
             SET level_label = $2, is_active = TRUE, deactivated_at = NULL
             WHERE id = $1
             RETURNING id, study_plan_id, level_number, level_label, is_active`,
            [existing[0].id, payload.levelLabel],
          );
          return mapLevel(rows[0]);
        }

        const rows = yield* sql.unsafe<LevelRow>(
          `INSERT INTO public.study_plan_level (study_plan_id, level_number, level_label)
           VALUES ($1, $2, $3)
           RETURNING id, study_plan_id, level_number, level_label, is_active`,
          [planId, payload.levelNumber, payload.levelLabel],
        );
        return mapLevel(rows[0]);
      });

    const patchLevel = (params: UnitPlanLevelParams, payload: LevelPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const planId = yield* resolvePlanId(sql, params.code, params.externalPlanId, university.id);
        const levelId = yield* resolveLevelId(sql, planId, params.levelNumber);
        const values: unknown[] = [levelId];
        const assignments: string[] = [];
        if (payload.levelLabel !== undefined) {
          values.push(payload.levelLabel);
          assignments.push(`level_label = $${values.length}`);
        }
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<LevelRow>(
          `UPDATE public.study_plan_level SET ${assignments.join(", ")}
           WHERE id = $1
           RETURNING id, study_plan_id, level_number, level_label, is_active`,
          values,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: "Nivel no encontrado" });
        }
        return mapLevel(rows[0]);
      });

    const deleteLevel = (params: UnitPlanLevelParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const levelRows = yield* sql.unsafe<{ id: number | string }>(
          `SELECT spl.id
           FROM public.study_plan_level spl
           JOIN public.study_plan sp ON sp.id = spl.study_plan_id
           JOIN public.academic_unit au ON au.id = sp.academic_unit_id
           WHERE au.university_id = $4 AND au.code = $1 AND sp.external_plan_id = $2 AND spl.level_number = $3`,
          [params.code, params.externalPlanId, params.levelNumber, university.id],
        );
        if (!levelRows[0]) return;
        const levelId = Number(levelRows[0].id);
        yield* sql.unsafe(
          `UPDATE public.study_plan_level SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [levelId],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_level_course
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_level_id = $1 AND is_active = TRUE`,
          [levelId],
        );
      });

    // -------------------------------------------------------------------
    // Level courses
    // -------------------------------------------------------------------
    const listLevelCourses = (params: UnitPlanLevelParams, query: IncludeInactiveQuery = {}) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const levelRows = yield* sql.unsafe<{
          id: number | string;
          level_is_active: boolean;
          plan_is_active: boolean;
        }>(
          `SELECT spl.id, spl.is_active AS level_is_active, sp.is_active AS plan_is_active
           FROM public.study_plan_level spl
           JOIN public.study_plan sp ON sp.id = spl.study_plan_id
           JOIN public.academic_unit au ON au.id = sp.academic_unit_id
           WHERE au.university_id = $4 AND au.code = $1 AND sp.external_plan_id = $2 AND spl.level_number = $3`,
          [params.code, params.externalPlanId, params.levelNumber, university.id],
        );
        if (!levelRows[0]) return [];
        if (!includeInactive && (!levelRows[0].level_is_active || !levelRows[0].plan_is_active)) {
          return [];
        }
        const levelId = Number(levelRows[0].id);
        const rows = yield* sql.unsafe<LevelCourseRow>(
          `SELECT splc.id, splc.course_id, c.code AS course_code, c.name AS course_name,
                  splc.credits, splc.weekly_hours, splc.sort_order, splc.is_active
           FROM public.study_plan_level_course splc
           JOIN public.course c ON c.id = splc.course_id
           WHERE splc.study_plan_level_id = $1
             AND ($2::boolean IS TRUE OR splc.is_active = TRUE)
           ORDER BY splc.sort_order, c.code`,
          [levelId, includeInactive],
        );
        return rows.map(mapLevelCourse);
      });

    const replaceLevelCourses = (
      params: UnitPlanLevelParams,
      courses: readonly LevelCourseInput[],
    ) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const plan = yield* lockPlan(sql, params.code, params.externalPlanId, university.id);
        if (!plan.is_active) {
          return yield* new WriteValidationError({ error: "El plan de estudios está inactivo" });
        }
        const level = yield* lockLevelByPlan(sql, plan.id, params.levelNumber);
        if (!level.is_active) {
          return yield* new WriteValidationError({ error: "El nivel está inactivo" });
        }
        const levelId = level.id;

        const codeById = yield* resolveCourseIdsByCode(
          sql,
          courses
            .filter((item) => item.courseId === undefined)
            .map((item) => item.courseCode ?? ""),
          university.id,
        );

        const unique = new Map<
          number,
          { credits?: number; weeklyHours?: number; sortOrder: number }
        >();
        for (const item of courses) {
          const byCode = item.courseCode ? codeById.get(item.courseCode) : undefined;
          if (byCode !== undefined && !byCode.is_active) {
            return yield* new WriteValidationError({
              error: `El curso ${item.courseCode ?? ""} está inactivo`,
            });
          }
          const courseId = item.courseId ?? byCode?.id;
          if (courseId === undefined) {
            return yield* new WriteValidationError({
              error: `Curso ${item.courseCode ?? ""} no encontrado`,
            });
          }
          unique.set(courseId, {
            credits: item.credits,
            weeklyHours: item.weeklyHours,
            sortOrder: item.sortOrder ?? 0,
          });
        }

        const courseIds = [...unique.keys()];
        const defaults =
          courseIds.length === 0
            ? []
            : yield* sql.unsafe<{
                id: number | string;
                code: string;
                is_active: boolean;
                default_credits: number | string;
                default_weekly_hours: number | string;
              }>(
                `SELECT id, code, is_active, default_credits, default_weekly_hours
                 FROM public.course
                 WHERE university_id = $2 AND id = ANY($1::bigint[])`,
                [courseIds, university.id],
              );
        const defaultsById = new Map(defaults.map((row) => [Number(row.id), row]));
        for (const courseId of courseIds) {
          const row = defaultsById.get(courseId);
          if (!row) {
            return yield* new WriteValidationError({ error: "Curso no encontrado" });
          }
          if (!row.is_active) {
            return yield* new WriteValidationError({
              error: `El curso ${row.code} está inactivo`,
            });
          }
        }

        const credits: number[] = [];
        const weeklyHours: number[] = [];
        const sortOrders: number[] = [];
        for (const courseId of courseIds) {
          const row = defaultsById.get(courseId);
          const item = unique.get(courseId);
          if (!row || !item) continue;
          credits.push(item.credits ?? Number(row.default_credits));
          weeklyHours.push(item.weeklyHours ?? Number(row.default_weekly_hours));
          sortOrders.push(item.sortOrder);
        }

        if (courseIds.length > 0) {
          yield* sql.unsafe(
            `INSERT INTO public.study_plan_level_course
               (study_plan_level_id, course_id, credits, weekly_hours, sort_order)
             SELECT $1, d.course_id, d.credits, d.weekly_hours, d.sort_order
             FROM unnest($2::bigint[], $3::integer[], $4::integer[], $5::integer[])
               AS d(course_id, credits, weekly_hours, sort_order)
             ON CONFLICT (study_plan_level_id, course_id)
             DO UPDATE SET
               credits = EXCLUDED.credits,
               weekly_hours = EXCLUDED.weekly_hours,
               sort_order = EXCLUDED.sort_order,
               is_active = TRUE,
               deactivated_at = NULL
             WHERE public.study_plan_level_course.is_active IS DISTINCT FROM TRUE
                OR public.study_plan_level_course.deactivated_at IS NOT NULL
                OR public.study_plan_level_course.credits IS DISTINCT FROM EXCLUDED.credits
                OR public.study_plan_level_course.weekly_hours IS DISTINCT FROM EXCLUDED.weekly_hours
                OR public.study_plan_level_course.sort_order IS DISTINCT FROM EXCLUDED.sort_order`,
            [levelId, courseIds, credits, weeklyHours, sortOrders],
          );
        }

        yield* sql.unsafe(
          `UPDATE public.study_plan_level_course
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE study_plan_level_id = $1 AND is_active = TRUE
             AND NOT (course_id = ANY($2::bigint[]))`,
          [levelId, courseIds],
        );

        return [];
      });

    // -------------------------------------------------------------------
    // Relations
    // -------------------------------------------------------------------
    const relationSelect = `
      SELECT cr.id, cr.study_plan_id,
             cr.from_course_id, fc.code AS from_course_code,
             cr.to_course_id, tc.code AS to_course_code,
             cr.relation_type, cr.is_active
      FROM public.course_relation cr
      JOIN public.course fc ON fc.id = cr.from_course_id
      JOIN public.course tc ON tc.id = cr.to_course_id`;

    const listPlanRelations = (params: UnitPlanParams, query: IncludeInactiveQuery = {}) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const planId = yield* resolvePlanId(sql, params.code, params.externalPlanId, university.id);
        const rows = yield* sql.unsafe<RelationRow>(
          `${relationSelect} WHERE cr.study_plan_id = $1
             AND ($2::boolean IS TRUE OR cr.is_active = TRUE) ORDER BY cr.id`,
          [planId, includeInactive],
        );
        return rows.map(mapRelation);
      });

    const replacePlanRelations = (params: UnitPlanParams, relations: readonly RelationInput[]) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const plan = yield* lockPlan(sql, params.code, params.externalPlanId, university.id);
        if (!plan.is_active) {
          return yield* new WriteValidationError({ error: "El plan de estudios está inactivo" });
        }
        const planId = plan.id;

        const codeById = yield* resolveCourseIdsByCode(
          sql,
          relations.flatMap((relation) => [
            relation.fromCourseId === undefined ? (relation.fromCourseCode ?? "") : "",
            relation.toCourseId === undefined ? (relation.toCourseCode ?? "") : "",
          ]),
          university.id,
        );

        const unique = new Map<string, { fromId: number; toId: number; type: string }>();
        for (const relation of relations) {
          const fromByCode = relation.fromCourseCode
            ? codeById.get(relation.fromCourseCode)
            : undefined;
          const toByCode = relation.toCourseCode ? codeById.get(relation.toCourseCode) : undefined;
          if (fromByCode !== undefined && !fromByCode.is_active) {
            return yield* new WriteValidationError({
              error: `El curso ${relation.fromCourseCode ?? ""} está inactivo`,
            });
          }
          if (toByCode !== undefined && !toByCode.is_active) {
            return yield* new WriteValidationError({
              error: `El curso ${relation.toCourseCode ?? ""} está inactivo`,
            });
          }
          const fromId = relation.fromCourseId ?? fromByCode?.id;
          const toId = relation.toCourseId ?? toByCode?.id;
          if (fromId === undefined || toId === undefined) {
            return yield* new WriteValidationError({
              error: `Curso ${relation.fromCourseCode ?? relation.toCourseCode ?? ""} no encontrado`,
            });
          }
          unique.set(`${fromId}:${toId}:${relation.relationType}`, {
            fromId,
            toId,
            type: relation.relationType,
          });
        }

        // Courses referenced by numeric id bypass the code lookup above;
        // verify they exist and are active before writing relations.
        const numericIds = [
          ...new Set(
            relations.flatMap((relation) =>
              [relation.fromCourseId, relation.toCourseId].filter(
                (id): id is number => id !== undefined,
              ),
            ),
          ),
        ];
        if (numericIds.length > 0) {
          const courseRows = yield* sql.unsafe<{
            id: number | string;
            code: string;
            is_active: boolean;
          }>(
            "SELECT id, code, is_active FROM public.course WHERE university_id = $2 AND id = ANY($1::bigint[])",
            [numericIds, university.id],
          );
          const byId = new Map(courseRows.map((row) => [Number(row.id), row]));
          for (const courseId of numericIds) {
            const row = byId.get(courseId);
            if (!row) {
              return yield* new WriteValidationError({ error: "Curso no encontrado" });
            }
            if (!row.is_active) {
              return yield* new WriteValidationError({
                error: `El curso ${row.code} está inactivo`,
              });
            }
          }
        }

        const fromIds: number[] = [];
        const toIds: number[] = [];
        const relationTypes: string[] = [];
        for (const item of unique.values()) {
          fromIds.push(item.fromId);
          toIds.push(item.toId);
          relationTypes.push(item.type);
        }

        if (fromIds.length > 0) {
          yield* sql.unsafe(
            `INSERT INTO public.course_relation
               (study_plan_id, from_course_id, to_course_id, relation_type)
             SELECT $1, d.from_id, d.to_id, d.rel_type::public.course_relation_type
             FROM unnest($2::bigint[], $3::bigint[], $4::text[])
               AS d(from_id, to_id, rel_type)
             ON CONFLICT (study_plan_id, from_course_id, to_course_id, relation_type)
             DO UPDATE SET is_active = TRUE, deactivated_at = NULL
             WHERE public.course_relation.is_active IS DISTINCT FROM TRUE
                OR public.course_relation.deactivated_at IS NOT NULL`,
            [planId, fromIds, toIds, relationTypes],
          );
        }

        yield* sql.unsafe(
          `UPDATE public.course_relation cr
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE cr.study_plan_id = $1 AND cr.is_active = TRUE
             AND NOT EXISTS (
               SELECT 1
               FROM unnest($2::bigint[], $3::bigint[], $4::text[])
                 AS d(from_id, to_id, rel_type)
               WHERE d.from_id = cr.from_course_id
                 AND d.to_id = cr.to_course_id
                 AND d.rel_type = cr.relation_type::text
             )`,
          [planId, fromIds, toIds, relationTypes],
        );

        return [];
      });

    // -------------------------------------------------------------------
    // Courses
    // -------------------------------------------------------------------
    const createCourse = (shortName: string, payload: CourseCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, shortName);
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          "SELECT id, is_active FROM public.course WHERE university_id = $2 AND code = $1 FOR UPDATE",
          [payload.code, university.id],
        );

        if (existing[0]) {
          const rows = yield* sql.unsafe<CourseRow>(
            `UPDATE public.course
             SET name = $2, default_credits = COALESCE($3, default_credits),
                 default_weekly_hours = COALESCE($4, default_weekly_hours),
                 is_active = TRUE, deactivated_at = NULL
             WHERE id = $1
             RETURNING id, university_id, code, name, default_credits, default_weekly_hours, is_active`,
            [
              existing[0].id,
              payload.name,
              payload.defaultCredits ?? null,
              payload.defaultWeeklyHours ?? null,
            ],
          );
          return mapCourse({ ...rows[0], university_slug: university.slug });
        }

        const rows = yield* sql.unsafe<CourseRow>(
          `INSERT INTO public.course (university_id, code, name, default_credits, default_weekly_hours)
           VALUES ($1, $2, $3, $4, $5)
           RETURNING id, university_id, code, name, default_credits, default_weekly_hours, is_active`,
          [
            university.id,
            payload.code,
            payload.name,
            payload.defaultCredits ?? 0,
            payload.defaultWeeklyHours ?? 0,
          ],
        );
        return mapCourse({ ...rows[0], university_slug: university.slug });
      });

    const patchCourse = (params: CodeParams, payload: CoursePatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const values: unknown[] = [params.code, university.id];
        const assignments: string[] = [];
        if (payload.name !== undefined) {
          values.push(payload.name);
          assignments.push(`name = $${values.length}`);
        }
        if (payload.defaultCredits !== undefined) {
          values.push(payload.defaultCredits);
          assignments.push(`default_credits = $${values.length}`);
        }
        if (payload.defaultWeeklyHours !== undefined) {
          values.push(payload.defaultWeeklyHours);
          assignments.push(`default_weekly_hours = $${values.length}`);
        }
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<CourseRow>(
          `UPDATE public.course SET ${assignments.join(", ")}
           WHERE code = $1 AND university_id = $2
           RETURNING id, university_id, code, name, default_credits, default_weekly_hours, is_active`,
          values,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: `Curso ${params.code} no encontrado` });
        }
        return mapCourse({ ...rows[0], university_slug: university.slug });
      });

    const deleteCourse = (params: CodeParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<{ id: number | string }>(
          "SELECT id FROM public.course WHERE university_id = $2 AND code = $1",
          [params.code, university.id],
        );
        if (!rows[0]) return;

        yield* sql.unsafe(
          `UPDATE public.course SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.study_plan_level_course
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE course_id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* sql.unsafe(
          `UPDATE public.course_relation
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE (from_course_id = $1 OR to_course_id = $1) AND is_active = TRUE`,
          [rows[0].id],
        );
        yield* deactivateOfferingsWhere(sql, "co.course_id = $1", [rows[0].id]);
      });

    // -------------------------------------------------------------------
    // Professors
    // -------------------------------------------------------------------
    const createProfessor = (shortName: string, payload: ProfessorCreate) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, shortName);
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          "SELECT id, is_active FROM public.professor WHERE university_id = $2 AND full_name = $1 FOR UPDATE",
          [payload.fullName, university.id],
        );

        if (existing[0]) {
          const rows = yield* sql.unsafe<ProfessorRow>(
            `UPDATE public.professor
             SET is_active = TRUE, deactivated_at = NULL
             WHERE id = $1
             RETURNING id, university_id, full_name, is_active`,
            [existing[0].id],
          );
          return mapProfessor({ ...rows[0], university_slug: university.slug });
        }

        const rows = yield* sql.unsafe<ProfessorRow>(
          `INSERT INTO public.professor (university_id, full_name)
           VALUES ($1, $2)
           RETURNING id, university_id, full_name, is_active`,
          [university.id, payload.fullName],
        );
        return mapProfessor({ ...rows[0], university_slug: university.slug });
      });

    const findProfessorId = (idOrName: string, universityId: number) =>
      Effect.gen(function* () {
        const rows = yield* sql.unsafe<{ id: number | string }>(
          `SELECT id FROM public.professor
           WHERE university_id = $3
             AND (id = CASE WHEN $1 ~ '^[0-9]+$' THEN $1::bigint ELSE NULL END
              OR full_name = $2)`,
          [idOrName, idOrName, universityId],
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: "Profesor no encontrado" });
        }
        return Number(rows[0].id);
      });

    const patchProfessor = (params: ProfessorParams, payload: ProfessorPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const professorId = yield* findProfessorId(params.id, university.id);
        const active = payload.active ?? true;
        const rows = yield* sql.unsafe<ProfessorRow>(
          `UPDATE public.professor
           SET is_active = $2,
               deactivated_at = CASE WHEN $2::boolean THEN NULL ELSE NOW() END
           WHERE id = $1
           RETURNING id, university_id, full_name, is_active`,
          [professorId, active],
        );
        return mapProfessor({ ...rows[0], university_slug: university.slug });
      });

    const deleteProfessor = (params: ProfessorParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<{ id: number | string }>(
          `SELECT id FROM public.professor
           WHERE university_id = $3
             AND (id = CASE WHEN $1 ~ '^[0-9]+$' THEN $1::bigint ELSE NULL END
              OR full_name = $2)`,
          [params.id, params.id, university.id],
        );
        if (!rows[0]) return;
        const professorId = Number(rows[0].id);
        yield* sql.unsafe(
          `UPDATE public.professor SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [professorId],
        );
        yield* sql.unsafe(
          `UPDATE public.course_offering_group_professor
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE professor_id = $1 AND is_active = TRUE`,
          [professorId],
        );
      });

    // -------------------------------------------------------------------
    // Academic modalities
    // -------------------------------------------------------------------
    const createModality = (shortName: string, payload: ModalityCreateItem) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, shortName);
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          "SELECT id, is_active FROM public.academic_modality WHERE university_id = $2 AND code = $1 FOR UPDATE",
          [payload.code, university.id],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `La modalidad ${payload.code} ya existe`,
            });
          }
          const rows = yield* sql.unsafe<ModalityRow>(
            `UPDATE public.academic_modality
             SET name = $2, periods_per_year = $3, is_active = TRUE, deactivated_at = NULL
             WHERE id = $1
             RETURNING id, university_id, code, name, periods_per_year, is_active`,
            [existing[0].id, payload.name, payload.periodsPerYear],
          );
          return mapModality(rows[0]);
        }

        const rows = yield* sql.unsafe<ModalityRow>(
          `INSERT INTO public.academic_modality (university_id, code, name, periods_per_year)
           VALUES ($1, $2, $3, $4)
           RETURNING id, university_id, code, name, periods_per_year, is_active`,
          [university.id, payload.code, payload.name, payload.periodsPerYear],
        );
        return mapModality(rows[0]);
      });

    const patchModality = (params: ModalityCodeParams, payload: ModalityPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const values: unknown[] = [params.code, university.id];
        const assignments: string[] = [];
        if (payload.name !== undefined) {
          values.push(payload.name);
          assignments.push(`name = $${values.length}`);
        }
        if (payload.periodsPerYear !== undefined) {
          values.push(payload.periodsPerYear);
          assignments.push(`periods_per_year = $${values.length}`);
        }
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<ModalityRow>(
          `UPDATE public.academic_modality SET ${assignments.join(", ")}
           WHERE code = $1 AND university_id = $2
           RETURNING id, university_id, code, name, periods_per_year, is_active`,
          values,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({
            error: `Modalidad ${params.code} no encontrada`,
          });
        }
        return mapModality(rows[0]);
      });

    // -------------------------------------------------------------------
    // Terms
    // -------------------------------------------------------------------
    const createTerm = (shortName: string, payload: TermPayload) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, shortName);
        const modality = yield* resolveModality(sql, payload.modality, university.id);

        const existing = yield* sql.unsafe<{
          id: number | string;
          is_active: boolean;
        }>(
          `SELECT id, is_active FROM public.academic_term
           WHERE academic_modality_id = $1 AND year = $2 AND period_number = $3 FOR UPDATE`,
          [modality.id, payload.year, payload.period],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({
              error: `El periodo ${payload.year}/${payload.modality}/${payload.period} ya existe`,
            });
          }
          const rows = yield* sql.unsafe<TermRow>(
            `WITH updated AS (
               UPDATE public.academic_term
               SET is_active = TRUE, deactivated_at = NULL
               WHERE id = $1
               RETURNING id, year, period_number, is_active, academic_modality_id
             )
             SELECT updated.id, am.university_id, updated.year, am.code AS modality,
                    am.name AS modality_name, am.periods_per_year,
                    updated.period_number AS period, updated.is_active
             FROM updated
             JOIN public.academic_modality am ON am.id = updated.academic_modality_id`,
            [existing[0].id],
          );
          return mapTerm(rows[0]);
        }

        const rows = yield* sql.unsafe<TermRow>(
          `WITH inserted AS (
             INSERT INTO public.academic_term
               (academic_modality_id, year, period_number)
             VALUES ($1, $2, $3)
             RETURNING id, year, period_number, is_active, academic_modality_id
           )
           SELECT inserted.id, am.university_id, inserted.year, am.code AS modality,
                  am.name AS modality_name, am.periods_per_year,
                  inserted.period_number AS period, inserted.is_active
           FROM inserted
           JOIN public.academic_modality am ON am.id = inserted.academic_modality_id`,
          [modality.id, payload.year, payload.period],
        );
        return mapTerm(rows[0]);
      });

    const getTerm = (params: TermPathParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const row = yield* resolveTermByPath(sql, params, university.id);
        if (!row.is_active) {
          return yield* new WriteNotFoundError({ error: "Periodo académico no encontrado" });
        }
        return mapTerm(row);
      });

    const patchTerm = (params: TermPathParams, payload: TermPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const existing = yield* resolveTermByPath(sql, params, university.id);
        const values: unknown[] = [existing.id];
        const assignments: string[] = [];
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        yield* sql.unsafe(
          `UPDATE public.academic_term SET ${assignments.join(", ")} WHERE id = $1`,
          values,
        );
        const row = yield* resolveTermByPath(sql, params, university.id);
        return mapTerm(row);
      });

    const deleteTerm = (params: TermPathParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<{ id: number | string }>(
          `SELECT at.id
           FROM public.academic_term at
           JOIN public.academic_modality am ON am.id = at.academic_modality_id
           WHERE am.university_id = $4 AND at.year = $1 AND am.code = $2 AND at.period_number = $3`,
          [params.year, params.modality, params.period, university.id],
        );
        if (!rows[0]) return;
        const termId = Number(rows[0].id);
        yield* sql.unsafe(
          `UPDATE public.academic_term SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [termId],
        );
        yield* sql.unsafe(
          `UPDATE public.academic_term_event
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE academic_term_id = $1 AND is_active = TRUE`,
          [termId],
        );
        yield* deactivateOfferingsWhere(sql, "co.academic_term_id = $1", [termId]);
      });

    // -------------------------------------------------------------------
    // Term events
    // -------------------------------------------------------------------
    const listTermEvents = (params: TermPathParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        if (includeInactive) {
          yield* assertInactiveAccess(true);
        }
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const term = yield* resolveTermByPath(sql, params, university.id);

        const rows = yield* sql.unsafe<EventRow>(
          `SELECT id, academic_term_id, type, name, starts_on, ends_on, is_active
           FROM public.academic_term_event
           WHERE academic_term_id = $1
             AND ($2::boolean IS TRUE OR is_active = TRUE)
           ORDER BY starts_on, ends_on, id`,
          [term.id, includeInactive],
        );
        return rows.map(mapEvent);
      });

    const createTermEvent = (
      params: TermPathParams,
      payload: { type: string; name: string; startsOn: string; endsOn: string },
    ) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const term = yield* resolveTermByPath(sql, params, university.id);
        if (!term.is_active) {
          return yield* new WriteValidationError({
            error: "El periodo académico está inactivo",
          });
        }
        const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
          `SELECT id, is_active FROM public.academic_term_event
           WHERE academic_term_id = $1 AND type = $2 AND name = $3
           FOR UPDATE`,
          [term.id, payload.type, payload.name],
        );

        if (existing[0]) {
          if (existing[0].is_active) {
            return yield* new WriteConflictError({ error: "El evento ya existe" });
          }
          const restored = yield* sql.unsafe<EventRow>(
            `UPDATE public.academic_term_event
             SET is_active = TRUE,
                 deactivated_at = NULL,
                 starts_on = $2::date,
                 ends_on = $3::date
             WHERE id = $1
             RETURNING id, academic_term_id, type, name, starts_on, ends_on, is_active`,
            [existing[0].id, payload.startsOn, payload.endsOn],
          );
          return mapEvent(restored[0]);
        }

        const rows = yield* sql.unsafe<EventRow>(
          `INSERT INTO public.academic_term_event
             (academic_term_id, type, name, starts_on, ends_on)
           VALUES ($1, $2, $3, $4::date, $5::date)
           RETURNING id, academic_term_id, type, name, starts_on, ends_on, is_active`,
          [term.id, payload.type, payload.name, payload.startsOn, payload.endsOn],
        );
        return mapEvent(rows[0]);
      });

    const patchTermEvent = (params: TermEventPathParams, payload: TermEventPatch) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const term = yield* resolveTermByPath(sql, params, university.id);
        const values: unknown[] = [params.eventId, term.id];
        const assignments: string[] = [];
        if (payload.type !== undefined) {
          values.push(payload.type);
          assignments.push(`type = $${values.length}`);
        }
        if (payload.name !== undefined) {
          values.push(payload.name);
          assignments.push(`name = $${values.length}`);
        }
        if (payload.startsOn !== undefined) {
          values.push(payload.startsOn);
          assignments.push(`starts_on = $${values.length}::date`);
        }
        if (payload.endsOn !== undefined) {
          values.push(payload.endsOn);
          assignments.push(`ends_on = $${values.length}::date`);
        }
        if (payload.active !== undefined) {
          values.push(payload.active);
          assignments.push(`is_active = $${values.length}`);
          assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
        }
        if (assignments.length === 0) {
          return yield* new WriteValidationError({ error: "Nada que actualizar" });
        }
        const rows = yield* sql.unsafe<EventRow>(
          `UPDATE public.academic_term_event SET ${assignments.join(", ")}
           WHERE id = $1 AND academic_term_id = $2
           RETURNING id, academic_term_id, type, name, starts_on, ends_on, is_active`,
          values,
        );
        if (!rows[0]) {
          return yield* new WriteNotFoundError({ error: "Evento no encontrado" });
        }
        return mapEvent(rows[0]);
      });

    const deleteTermEvent = (params: TermEventPathParams) =>
      Effect.gen(function* () {
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<{ id: number | string }>(
          `SELECT e.id
           FROM public.academic_term_event e
           JOIN public.academic_term at ON at.id = e.academic_term_id
           JOIN public.academic_modality am ON am.id = at.academic_modality_id
           WHERE e.id = $1 AND am.university_id = $5 AND at.year = $2 AND am.code = $3 AND at.period_number = $4`,
          [params.eventId, params.year, params.modality, params.period, university.id],
        );
        if (!rows[0]) return;
        yield* sql.unsafe(
          `UPDATE public.academic_term_event
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE id = $1 AND is_active = TRUE`,
          [rows[0].id],
        );
      });

    // -------------------------------------------------------------------
    // Slug-scoped listings (publisher diff reads)
    // -------------------------------------------------------------------
    const listCampuses = (params: UniversitySlugParams, query: SlugCampusesQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<CampusRow>(
          `SELECT id, university_id, code, name, main, is_active
           FROM public.campus
           WHERE university_id = $1
             AND ($2::boolean IS TRUE OR is_active = TRUE)
           ORDER BY name ASC`,
          [university.id, includeInactive],
        );
        return rows.map(mapCampus);
      });

    const listModalities = (params: UniversitySlugParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<ModalityRow>(
          `SELECT id, university_id, code, name, periods_per_year, is_active
           FROM public.academic_modality
           WHERE university_id = $1
             AND ($2::boolean IS TRUE OR is_active = TRUE)
           ORDER BY code ASC`,
          [university.id, includeInactive],
        );
        return rows.map(mapModality);
      });

    const listAcademicUnitsByUniversity = (
      params: UniversitySlugParams,
      query: SlugAcademicUnitsQuery,
    ) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);

        const rows = yield* sql.unsafe<UnitRow>(
          `SELECT id, university_id, code, name, is_active
           FROM public.academic_unit au
           WHERE au.university_id = $1
             AND ($2::boolean IS TRUE OR au.is_active = TRUE)
             AND (
               $2::boolean IS TRUE
               OR EXISTS (
                 SELECT 1
                 FROM public.study_plan sp
                 WHERE sp.academic_unit_id = au.id
                   AND sp.is_active = TRUE
               )
             )
           ORDER BY name ASC`,
          [university.id, includeInactive],
        );
        const units = rows.map(mapUnit);
        if (query.include !== "campuses" || units.length === 0) return units;

        const campusRows = yield* sql.unsafe<CampusRow & { academic_unit_id: number | string }>(
          `SELECT auc.academic_unit_id, c.id, c.university_id, c.code, c.name, c.main,
                  auc.is_active AS is_active
           FROM public.academic_unit_campus auc
           JOIN public.campus c ON c.id = auc.campus_id
           WHERE auc.academic_unit_id = ANY($1::bigint[])
             AND ($2::boolean IS TRUE OR auc.is_active = TRUE)
             AND ($2::boolean IS TRUE OR c.is_active = TRUE)
           ORDER BY c.name ASC`,
          [units.map((unit) => unit.id), includeInactive],
        );
        const campusesByUnit = new Map<number, CampusResponse[]>();
        for (const row of campusRows) {
          const unitId = Number(row.academic_unit_id);
          const list = campusesByUnit.get(unitId);
          if (list) list.push(mapCampus(row));
          else campusesByUnit.set(unitId, [mapCampus(row)]);
        }
        return units.map((unit) => ({
          ...unit,
          campuses: campusesByUnit.get(unit.id) ?? [],
        }));
      });

    const listCoursesByUniversity = (params: UniversitySlugParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<CourseRow>(
          `SELECT id, university_id, code, name, default_credits, default_weekly_hours, is_active
           FROM public.course
           WHERE university_id = $1
             AND ($2::boolean IS TRUE OR is_active = TRUE)
           ORDER BY code ASC`,
          [university.id, includeInactive],
        );
        return rows.map((row) => mapCourse({ ...row, university_slug: university.slug }));
      });

    const listTermsByUniversity = (params: UniversitySlugParams, query: IncludeInactiveQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const rows = yield* sql.unsafe<TermRow>(
          `SELECT at.id, am.university_id, at.year, am.code AS modality, am.name AS modality_name,
                  am.periods_per_year, at.period_number AS period, at.is_active
           FROM public.academic_term at
           JOIN public.academic_modality am ON am.id = at.academic_modality_id
           WHERE am.university_id = $1
             AND ($2::boolean IS TRUE OR at.is_active = TRUE)
           ORDER BY at.year DESC, at.period_number DESC, at.id DESC`,
          [university.id, includeInactive],
        );
        return rows.map(mapTerm);
      });

    const listProfessorsByUniversity = (params: UniversitySlugParams, query: SlugProfessorsQuery) =>
      Effect.gen(function* () {
        const includeInactive = toBoolean(query.includeInactive);
        yield* assertInactiveAccess(includeInactive);
        const university = yield* resolveUniversityBySlug(sql, params.shortName);
        const limit = Math.min(Math.max(query.limit ?? 500, 1), 500);
        const offset = Math.max(query.offset ?? 0, 0);
        const rows = yield* sql.unsafe<ProfessorRow>(
          `SELECT p.id, p.university_id, p.full_name, p.is_active
           FROM public.professor p
           WHERE p.university_id = $1
             AND ($2::boolean IS TRUE OR p.is_active = TRUE)
           ORDER BY p.full_name ASC, p.id ASC
           LIMIT $3 OFFSET $4`,
          [university.id, includeInactive, limit, offset],
        );
        return rows.map((row) => mapProfessor({ ...row, university_slug: university.slug }));
      });

    // -------------------------------------------------------------------
    // Endpoint wiring
    // -------------------------------------------------------------------
    return handlers
      .handle("listCampuses", ({ params, query }) => mapReadErrors(listCampuses(params, query)))
      .handle("createCampus", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/campuses", (item) =>
            createCampus(params.shortName, item),
          );
        }),
      )
      .handle("updateCampuses", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/campuses", (item) =>
            patchCampus({ shortName: params.shortName, code: item.code }, item),
          );
        }),
      )
      .handle("updateCampus", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/campuses/${params.code}`, (item) =>
            patchCampus(params, item),
          );
        }),
      )
      .handle("deleteCampus", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteCampus(params)), "/campuses");
        }),
      )
      .handle("listRooms", ({ params, query }) => mapReadErrors(listRooms(params, query)))
      .handle("createRoom", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/campuses/${params.code}/rooms`, (item) =>
            createRoom(params, item),
          );
        }),
      )
      .handle("updateRooms", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/campuses/${params.code}/rooms`, (item) =>
            patchRoom(
              {
                shortName: params.shortName,
                code: params.code,
                building: item.building,
                number: item.number,
              },
              item,
            ),
          );
        }),
      )
      .handle("updateRoom", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/campuses/${params.code}/rooms`, (item) =>
            patchRoom(params, item),
          );
        }),
      )
      .handle("deleteRoom", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteRoom(params)), "/rooms");
        }),
      )
      .handle("listAcademicUnits", ({ params, query }) =>
        mapReadErrors(listAcademicUnitsByUniversity(params, query)),
      )
      .handle("createAcademicUnit", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/academicunits", (item) =>
            createUnit(params.shortName, item),
          );
        }),
      )
      .handle("updateAcademicUnits", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/academicunits", (item) =>
            patchUnit({ shortName: params.shortName, code: item.code }, item),
          );
        }),
      )
      .handle("updateAcademicUnit", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/academicunits/${params.code}`, (item) =>
            patchUnit(params, item),
          );
        }),
      )
      .handle("deleteAcademicUnit", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteUnit(params)), "/academicunits");
        }),
      )
      .handle("listUnitCampuses", ({ params, query }) =>
        mapReadErrors(listUnitCampuses(params, query)),
      )
      .handle("replaceUnitCampuses", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* mapTransaction(
            sql.withTransaction(replaceUnitCampuses(params, payload)),
            "/academicunits/campuses",
          );
        }),
      )
      .handle("listStudyPlans", ({ params, query }) => mapReadErrors(listStudyPlans(params, query)))
      .handle("createStudyPlan", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/academicunits/${params.code}/studyplans`, (item) =>
            createStudyPlan(params, item),
          );
        }),
      )
      .handle("updateStudyPlans", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/academicunits/${params.code}/studyplans`, (item) =>
            patchStudyPlan(
              {
                shortName: params.shortName,
                code: params.code,
                externalPlanId: item.externalPlanId,
              },
              item,
            ),
          );
        }),
      )
      .handle("updateStudyPlan", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(
            sql,
            payload,
            `/academicunits/${params.code}/studyplans/${params.externalPlanId}`,
            (item) => patchStudyPlan(params, item),
          );
        }),
      )
      .handle("deleteStudyPlan", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteStudyPlan(params)), "/studyplans");
        }),
      )
      .handle("listPlanCampuses", ({ params, query }) =>
        mapReadErrors(listPlanCampuses(params, query)),
      )
      .handle("replacePlanCampuses", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* mapTransaction(
            sql.withTransaction(replacePlanCampuses(params, payload)),
            "/studyplans/campuses",
          );
        }),
      )
      .handle("listLevels", ({ params, query }) => mapReadErrors(listLevels(params, query)))
      .handle("createLevel", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/levels", (item) => createLevel(params, item));
        }),
      )
      .handle("updateLevels", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/levels", (item) =>
            patchLevel({ ...params, levelNumber: item.levelNumber }, item),
          );
        }),
      )
      .handle("updateLevel", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/levels", (item) => patchLevel(params, item));
        }),
      )
      .handle("deleteLevel", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteLevel(params)), "/levels");
        }),
      )
      .handle("listLevelCourses", ({ params, query }) =>
        mapReadErrors(listLevelCourses(params, query)),
      )
      .handle("replaceLevelCourses", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* mapTransaction(
            sql.withTransaction(replaceLevelCourses(params, payload)),
            "/levels/courses",
          );
        }),
      )
      .handle("listPlanRelations", ({ params, query }) =>
        mapReadErrors(listPlanRelations(params, query)),
      )
      .handle("replacePlanRelations", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* mapTransaction(
            sql.withTransaction(replacePlanRelations(params, payload)),
            "/relations",
          );
        }),
      )
      .handle("listCourses", ({ params, query }) =>
        mapReadErrors(listCoursesByUniversity(params, query)),
      )
      .handle("createCourse", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/courses", (item) =>
            createCourse(params.shortName, item),
          );
        }),
      )
      .handle("updateCourses", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/courses", (item) =>
            patchCourse({ shortName: params.shortName, code: item.code }, item),
          );
        }),
      )
      .handle("updateCourse", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/courses/${params.code}`, (item) =>
            patchCourse(params, item),
          );
        }),
      )
      .handle("deleteCourse", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteCourse(params)), "/courses");
        }),
      )
      .handle("listProfessors", ({ params, query }) =>
        mapReadErrors(listProfessorsByUniversity(params, query)),
      )
      .handle("createProfessor", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/professors", (item) =>
            createProfessor(params.shortName, item),
          );
        }),
      )
      .handle("updateProfessors", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/professors", (item) => {
            const id = item.id !== undefined ? String(item.id) : item.fullName;
            if (!id) {
              return Effect.fail(
                new WriteValidationError({
                  error: "Debe indicar id o fullName del profesor",
                }),
              );
            }
            return patchProfessor({ shortName: params.shortName, id }, item);
          });
        }),
      )
      .handle("updateProfessor", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/professors/${params.id}`, (item) =>
            patchProfessor(params, item),
          );
        }),
      )
      .handle("deleteProfessor", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteProfessor(params)), "/professors");
        }),
      )
      .handle("listModalities", ({ params, query }) => mapReadErrors(listModalities(params, query)))
      .handle("createModality", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/modalities", (item) =>
            createModality(params.shortName, item),
          );
        }),
      )
      .handle("updateModalities", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/modalities", (item) =>
            patchModality({ shortName: params.shortName, code: item.code }, item),
          );
        }),
      )
      .handle("updateModality", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, `/modalities/${params.code}`, (item) =>
            patchModality(params, item),
          );
        }),
      )
      .handle("createTerm", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/terms", (item) =>
            createTerm(params.shortName, item),
          );
        }),
      )
      .handle("updateTerms", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/terms", (item) =>
            patchTerm(
              {
                shortName: params.shortName,
                year: item.year,
                modality: item.modality,
                period: item.period,
              },
              item,
            ),
          );
        }),
      )
      .handle("listTerms", ({ params, query }) =>
        mapReadErrors(listTermsByUniversity(params, query)),
      )
      .handle("getTerm", ({ params }) => mapReadErrors(getTerm(params)))
      .handle("updateTerm", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* mapTransaction(sql.withTransaction(patchTerm(params, payload)), "/terms");
        }),
      )
      .handle("deleteTerm", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteTerm(params)), "/terms");
        }),
      )
      .handle("listTermEvents", ({ params, query }) => mapReadErrors(listTermEvents(params, query)))
      .handle("createTermEvent", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/terms/events", (item) =>
            createTermEvent(params, item),
          );
        }),
      )
      .handle("updateTermEvents", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* runBatch(sql, payload, "/terms/events", (item) =>
            patchTermEvent({ ...params, eventId: item.eventId }, item),
          );
        }),
      )
      .handle("updateTermEvent", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          return yield* mapTransaction(
            sql.withTransaction(patchTermEvent(params, payload)),
            "/terms/events",
          );
        }),
      )
      .handle("deleteTermEvent", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "catalog", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteTermEvent(params)), "/terms/events");
        }),
      );
  }),
);

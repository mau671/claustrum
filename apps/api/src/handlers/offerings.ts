import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import type {
  GroupCreate,
  GroupPatch,
  GroupProfessorRef,
  GroupResponse,
  MeetingCreate,
  MeetingResponse,
  OfferingCreate,
  OfferingIdParams,
  OfferingPatch,
  OfferingQuery,
  OfferingResponse,
  ProfessorCreate,
  SlugOfferingQuery,
  ProfessorResponse,
} from "../domain/Writes";

import { ClaustrumApi } from "../api/index";
import {
  WriteBatchError,
  WriteConflictError,
  WriteNotFoundError,
  WriteValidationError,
} from "../domain/Writes";
import { Database, type SqlClient } from "../services/Database";
import {
  MAX_BATCH_SIZE,
  assertInactiveAccess,
  mapReadErrors,
  mapTransaction,
  requireScopedUniversityWrite,
  resolveUniversityBySlug,
  runBatch,
  toBoolean,
} from "./writeSupport";

const ensureCourseType = (sql: SqlClient, code: string | null | undefined) =>
  code
    ? sql.unsafe(
        `INSERT INTO public.course_type (code, name)
         VALUES ($1, $1)
         ON CONFLICT (code)
         DO UPDATE SET is_active = TRUE, deactivated_at = NULL
         WHERE public.course_type.is_active IS DISTINCT FROM TRUE
            OR public.course_type.deactivated_at IS NOT NULL`,
        [code],
      )
    : Effect.void;

const ensureGroupType = (sql: SqlClient, code: string | null | undefined) =>
  code
    ? sql.unsafe(
        `INSERT INTO public.group_type (code, name)
         VALUES ($1, $1)
         ON CONFLICT (code)
         DO UPDATE SET is_active = TRUE, deactivated_at = NULL
         WHERE public.group_type.is_active IS DISTINCT FROM TRUE
            OR public.group_type.deactivated_at IS NOT NULL`,
        [code],
      )
    : Effect.void;

// ---------------------------------------------------------------------------
// Rows and mappers
// ---------------------------------------------------------------------------

interface OfferingRow {
  id: number | string;
  university_id: number | string;
  course_id: number | string;
  course_code: string;
  course_name: string;
  campus_id: number | string;
  campus_code: string;
  campus_name: string;
  academic_unit_id: number | string;
  academic_unit_code: string;
  academic_unit_name: string;
  academic_term_id: number | string;
  year: number | string;
  modality: string;
  modality_name: string;
  periods_per_year: number | string;
  period: number | string;
  credits_snapshot: number | string;
  weekly_hours_snapshot: number | string;
  course_type: string | null;
  is_active: boolean;
}

const mapOffering = (r: OfferingRow): OfferingResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  courseId: Number(r.course_id),
  courseCode: r.course_code,
  courseName: r.course_name,
  campusId: Number(r.campus_id),
  campusCode: r.campus_code,
  campusName: r.campus_name,
  academicUnitId: Number(r.academic_unit_id),
  academicUnitCode: r.academic_unit_code,
  academicUnitName: r.academic_unit_name,
  termId: Number(r.academic_term_id),
  term: {
    id: Number(r.academic_term_id),
    universityId: Number(r.university_id),
    year: Number(r.year),
    modality: r.modality,
    modalityName: r.modality_name,
    periodsPerYear: Number(r.periods_per_year),
    period: Number(r.period),
  },
  year: Number(r.year),
  modality: r.modality,
  period: Number(r.period),
  credits: Number(r.credits_snapshot),
  weeklyHours: Number(r.weekly_hours_snapshot),
  courseType: r.course_type ?? null,
  active: Boolean(r.is_active),
});

interface GroupRow {
  id: number | string;
  course_offering_id: number | string;
  group_number: number | string;
  group_type: string;
  capacity: number | string;
  is_active: boolean;
}

interface MeetingRow {
  id: number | string;
  weekday: number | string;
  starts_at: string;
  ends_at: string;
  classroom: string | null;
  room_id: number | string | null;
  is_active?: boolean;
}

const mapMeeting = (r: MeetingRow): MeetingResponse => ({
  id: Number(r.id),
  weekday: Number(r.weekday),
  startsAt: String(r.starts_at),
  endsAt: String(r.ends_at),
  classroom: r.classroom ?? null,
  roomId: r.room_id === null || r.room_id === undefined ? null : Number(r.room_id),
  ...(typeof r.is_active === "boolean" ? { active: r.is_active } : {}),
});

interface ProfessorRow {
  id: number | string;
  university_id: number | string;
  university_slug?: string;
  full_name: string;
  is_active: boolean;
  link_active?: boolean;
}

const mapProfessor = (r: ProfessorRow): ProfessorResponse => ({
  id: Number(r.id),
  universityId: Number(r.university_id),
  universitySlug: r.university_slug ?? "",
  fullName: r.full_name,
  active: Boolean(r.is_active),
  ...(typeof r.link_active === "boolean" ? { linkActive: r.link_active } : {}),
});

const offeringSelect = `
  SELECT co.id, ca.university_id, co.course_id, c.code AS course_code, c.name AS course_name,
         co.campus_id, ca.code AS campus_code, ca.name AS campus_name,
         co.academic_unit_id, au.code AS academic_unit_code, au.name AS academic_unit_name,
         co.academic_term_id, at.year, am.code AS modality, am.name AS modality_name,
         am.periods_per_year, at.period_number AS period,
         co.credits_snapshot, co.weekly_hours_snapshot, co.course_type, co.is_active
  FROM public.course_offering co
  JOIN public.course c ON c.id = co.course_id
  JOIN public.campus ca ON ca.id = co.campus_id
  JOIN public.academic_unit au ON au.id = co.academic_unit_id
  JOIN public.academic_term at ON at.id = co.academic_term_id
  JOIN public.academic_modality am ON am.id = at.academic_modality_id`;

const groupSelect = `
  SELECT g.id, g.course_offering_id, g.group_number,
         g.group_type, g.capacity, g.is_active
  FROM public.course_offering_group g`;

// ---------------------------------------------------------------------------
// Resolution helpers
// ---------------------------------------------------------------------------

const resolveCampusId = (
  sql: SqlClient,
  payload: { campusId?: number; campusCode?: string; campus?: string },
  universityId: number,
): Effect.Effect<number, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const code = payload.campusCode ?? payload.campus;
    if (payload.campusId === undefined && !code) {
      return yield* new WriteValidationError({
        error: "Debe indicar campus o campusId",
        path: "campusId",
      });
    }
    const rows = yield* sql.unsafe<{ id: number | string; code: string; is_active: boolean }>(
      payload.campusId !== undefined
        ? "SELECT id, code, is_active FROM public.campus WHERE university_id = $2 AND id = $1"
        : "SELECT id, code, is_active FROM public.campus WHERE university_id = $2 AND code = $1",
      [payload.campusId ?? code ?? null, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteValidationError({
        error: `Campus ${payload.campusId ?? code ?? ""} no encontrado`,
      });
    }
    if (!rows[0].is_active) {
      return yield* new WriteValidationError({
        error: `El campus ${rows[0].code} está inactivo`,
      });
    }
    return Number(rows[0].id);
  });

const resolveUnitId = (
  sql: SqlClient,
  payload: { academicUnitId?: number; academicUnitCode?: string; unit?: string },
  universityId: number,
): Effect.Effect<number, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const code = payload.academicUnitCode ?? payload.unit;
    if (payload.academicUnitId === undefined && !code) {
      return yield* new WriteValidationError({
        error: "Debe indicar la unidad académica o academicUnitId",
        path: "academicUnitId",
      });
    }
    const rows = yield* sql.unsafe<{ id: number | string; code: string; is_active: boolean }>(
      payload.academicUnitId !== undefined
        ? "SELECT id, code, is_active FROM public.academic_unit WHERE university_id = $2 AND id = $1"
        : "SELECT id, code, is_active FROM public.academic_unit WHERE university_id = $2 AND code = $1",
      [payload.academicUnitId ?? code ?? null, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteValidationError({
        error: `Unidad académica ${payload.academicUnitId ?? code ?? ""} no encontrada`,
      });
    }
    if (!rows[0].is_active) {
      return yield* new WriteValidationError({
        error: `La unidad académica ${rows[0].code} está inactiva`,
      });
    }
    return Number(rows[0].id);
  });

const resolveCourse = (
  sql: SqlClient,
  payload: { courseId?: number; courseCode?: string; course?: string },
  universityId: number,
): Effect.Effect<
  { id: number; defaultCredits: number; defaultWeeklyHours: number },
  WriteValidationError | Error
> =>
  Effect.gen(function* () {
    const code = payload.courseCode ?? payload.course;
    const rows = yield* sql.unsafe<{
      id: number | string;
      code: string;
      is_active: boolean;
      default_credits: number | string;
      default_weekly_hours: number | string;
    }>(
      payload.courseId !== undefined
        ? "SELECT id, code, is_active, default_credits, default_weekly_hours FROM public.course WHERE university_id = $2 AND id = $1"
        : "SELECT id, code, is_active, default_credits, default_weekly_hours FROM public.course WHERE university_id = $2 AND code = $1",
      [payload.courseId ?? code ?? null, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteValidationError({
        error: `Curso ${payload.courseId ?? code ?? ""} no encontrado`,
      });
    }
    if (!rows[0].is_active) {
      return yield* new WriteValidationError({
        error: `El curso ${rows[0].code} está inactivo`,
      });
    }
    return {
      id: Number(rows[0].id),
      defaultCredits: Number(rows[0].default_credits),
      defaultWeeklyHours: Number(rows[0].default_weekly_hours),
    };
  });

const resolveTerm = (
  sql: SqlClient,
  payload: { termId?: number; year?: number; modality?: string; period?: number },
  universityId: number,
): Effect.Effect<number, WriteValidationError | Error> =>
  Effect.gen(function* () {
    if (payload.termId !== undefined) {
      const rows = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
        `SELECT at.id, at.is_active
         FROM public.academic_term at
         JOIN public.academic_modality am ON am.id = at.academic_modality_id
         WHERE am.university_id = $2 AND at.id = $1`,
        [payload.termId, universityId],
      );
      if (!rows[0]) {
        return yield* new WriteValidationError({
          error: "Periodo académico no encontrado",
          path: "termId",
        });
      }
      if (!rows[0].is_active) {
        return yield* new WriteValidationError({ error: "El periodo académico está inactivo" });
      }
      return Number(rows[0].id);
    }

    if (!payload.year || !payload.modality || !payload.period) {
      return yield* new WriteValidationError({
        error: "Debe indicar termId o (year, modality, period)",
        path: "termId",
      });
    }

    const rows = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
      `SELECT at.id, at.is_active
       FROM public.academic_term at
       JOIN public.academic_modality am ON am.id = at.academic_modality_id
       WHERE am.university_id = $4 AND at.year = $1 AND am.code = $2 AND at.period_number = $3`,
      [payload.year, payload.modality, payload.period, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteValidationError({
        error: `Periodo ${payload.year}/${payload.modality}/${payload.period} no encontrado`,
      });
    }
    if (!rows[0].is_active) {
      return yield* new WriteValidationError({ error: "El periodo académico está inactivo" });
    }
    return Number(rows[0].id);
  });

const resolveGroup = (
  sql: SqlClient,
  offeringId: number,
  groupNumber: number,
  universityId: number,
): Effect.Effect<GroupRow, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<GroupRow>(
      `${groupSelect}
       JOIN public.course_offering co ON co.id = g.course_offering_id
       JOIN public.campus ca ON ca.id = co.campus_id
       WHERE ca.university_id = $3 AND g.course_offering_id = $1 AND g.group_number = $2`,
      [offeringId, groupNumber, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({
        error: `Grupo ${groupNumber} no encontrado`,
      });
    }
    return rows[0];
  });

const resolveProfessor = (
  sql: SqlClient,
  ref: GroupProfessorRef,
  createIfMissing: boolean,
  universityId: number,
): Effect.Effect<ProfessorRow, WriteValidationError | Error> =>
  Effect.gen(function* () {
    let id: number | undefined;
    let fullName: string | undefined;

    if (typeof ref === "string") {
      fullName = ref;
    } else {
      id = ref.id;
      fullName = ref.fullName;
    }

    if (id !== undefined) {
      const rows = yield* sql.unsafe<ProfessorRow>(
        "SELECT id, university_id, full_name, is_active FROM public.professor WHERE university_id = $2 AND id = $1",
        [id, universityId],
      );
      if (!rows[0]) {
        return yield* new WriteValidationError({ error: "Profesor no encontrado" });
      }
      // Reactivate on id lookup too, consistent with the by-name path below:
      // the sync only references professors it wants active.
      if (!rows[0].is_active) {
        const restored = yield* sql.unsafe<ProfessorRow>(
          `UPDATE public.professor SET is_active = TRUE, deactivated_at = NULL
           WHERE id = $1 RETURNING id, university_id, full_name, is_active`,
          [rows[0].id],
        );
        return restored[0];
      }
      return rows[0];
    }

    if (!fullName) {
      return yield* new WriteValidationError({ error: "Debe indicar id o fullName del profesor" });
    }

    const rows = yield* sql.unsafe<ProfessorRow>(
      "SELECT id, university_id, full_name, is_active FROM public.professor WHERE university_id = $2 AND full_name = $1",
      [fullName, universityId],
    );
    if (rows[0]) {
      if (!rows[0].is_active) {
        const restored = yield* sql.unsafe<ProfessorRow>(
          `UPDATE public.professor SET is_active = TRUE, deactivated_at = NULL
           WHERE id = $1 RETURNING id, university_id, full_name, is_active`,
          [rows[0].id],
        );
        return restored[0];
      }
      return rows[0];
    }

    if (!createIfMissing) {
      return yield* new WriteValidationError({ error: `Profesor ${fullName} no encontrado` });
    }

    const inserted = yield* sql.unsafe<ProfessorRow>(
      `INSERT INTO public.professor (university_id, full_name) VALUES ($1, $2)
       RETURNING id, university_id, full_name, is_active`,
      [universityId, fullName],
    );
    return inserted[0];
  });

const resolveRoomId = (
  sql: SqlClient,
  campusId: number,
  classroom: string | null | undefined,
): Effect.Effect<number | null, Error> =>
  Effect.gen(function* () {
    if (!classroom) return null;
    const normalized = classroom.trim().toUpperCase();
    const match = /^([A-Z0-9 _./]{1,20})-(\d{1,3})$/.exec(normalized);
    if (!match) {
      const rows = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
        "SELECT id, is_active FROM public.room WHERE campus_id = $1 AND code = $2",
        [campusId, normalized],
      );
      if (!rows[0]) return null;
      if (!rows[0].is_active) {
        yield* sql.unsafe(
          `UPDATE public.room SET is_active = TRUE, deactivated_at = NULL
           WHERE id = $1 AND is_active IS DISTINCT FROM TRUE`,
          [rows[0].id],
        );
      }
      return Number(rows[0].id);
    }

    const building = match[1];
    const number = Number(match[2]);
    const rows = yield* sql.unsafe<{ id: number | string }>(
      `INSERT INTO public.room (campus_id, building, number)
       VALUES ($1, $2, $3)
       ON CONFLICT (campus_id, building, number)
       DO UPDATE SET is_active = TRUE, deactivated_at = NULL
       WHERE public.room.is_active IS DISTINCT FROM TRUE
          OR public.room.deactivated_at IS NOT NULL
       RETURNING id`,
      [campusId, building, number],
    );
    if (rows[0]) return Number(rows[0].id);

    const existing = yield* sql.unsafe<{ id: number | string }>(
      `SELECT id FROM public.room
       WHERE campus_id = $1 AND building = $2 AND number = $3`,
      [campusId, building, number],
    );
    if (!existing[0]) {
      return yield* new WriteValidationError({ error: "No se pudo resolver el aula" });
    }
    return Number(existing[0].id);
  });

// ---------------------------------------------------------------------------
// Loaders
// ---------------------------------------------------------------------------

const loadGroupProfessors = (
  sql: SqlClient,
  groupId: number,
  includeInactive = false,
): Effect.Effect<ProfessorResponse[], Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<ProfessorRow>(
      `SELECT p.id, p.university_id, u.slug AS university_slug, p.full_name, p.is_active,
              cogp.is_active AS link_active
       FROM public.course_offering_group_professor cogp
       JOIN public.professor p ON p.id = cogp.professor_id
       JOIN public.university u ON u.id = p.university_id
       WHERE cogp.course_offering_group_id = $1
         AND ($2::boolean IS TRUE OR cogp.is_active = TRUE)
         AND ($2::boolean IS TRUE OR p.is_active = TRUE)
       ORDER BY p.full_name`,
      [groupId, includeInactive],
    );
    return rows.map(mapProfessor);
  });

const loadGroupMeetings = (
  sql: SqlClient,
  groupId: number,
  includeInactive = false,
): Effect.Effect<MeetingResponse[], Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<MeetingRow>(
      `SELECT id, weekday, starts_at, ends_at, classroom, room_id, is_active
       FROM public.course_offering_meeting
       WHERE course_offering_group_id = $1
         AND ($2::boolean IS TRUE OR is_active = TRUE)
       ORDER BY weekday, starts_at`,
      [groupId, includeInactive],
    );
    return rows.map(mapMeeting);
  });

const loadGroup = (
  sql: SqlClient,
  row: GroupRow,
  includeInactive = false,
): Effect.Effect<GroupResponse, Error> =>
  Effect.gen(function* () {
    const professors = yield* loadGroupProfessors(sql, Number(row.id), includeInactive);
    const meetings = yield* loadGroupMeetings(sql, Number(row.id), includeInactive);
    return {
      id: Number(row.id),
      offeringId: Number(row.course_offering_id),
      groupNumber: Number(row.group_number),
      groupType: row.group_type,
      capacity: Number(row.capacity),
      active: Boolean(row.is_active),
      professors,
      meetings,
    };
  });

interface GroupProfessorRow extends ProfessorRow {
  course_offering_group_id: number | string;
}

interface GroupMeetingRow extends MeetingRow {
  course_offering_group_id: number | string;
}

const loadGroupsForOfferings = (
  sql: SqlClient,
  offeringIds: readonly number[],
  includeInactive = false,
): Effect.Effect<Map<number, GroupResponse[]>, Error> =>
  Effect.gen(function* () {
    const grouped = new Map<number, GroupResponse[]>();
    if (offeringIds.length === 0) return grouped;

    const groupRows = yield* sql.unsafe<GroupRow>(
      `${groupSelect}
       WHERE g.course_offering_id = ANY($1::bigint[])
         AND ($2::boolean IS TRUE OR g.is_active = TRUE)
       ORDER BY g.course_offering_id, g.group_number`,
      [offeringIds, includeInactive],
    );

    const groupIds = groupRows.map((row) => Number(row.id));
    const professorRows =
      groupIds.length === 0
        ? []
        : yield* sql.unsafe<GroupProfessorRow>(
            `SELECT gp.course_offering_group_id, p.id, p.university_id, u.slug AS university_slug,
                    p.full_name, p.is_active, gp.is_active AS link_active
             FROM public.course_offering_group_professor gp
             JOIN public.professor p ON p.id = gp.professor_id
             JOIN public.university u ON u.id = p.university_id
             WHERE gp.course_offering_group_id = ANY($1::bigint[])
               AND ($2::boolean IS TRUE OR gp.is_active = TRUE)
               AND ($2::boolean IS TRUE OR p.is_active = TRUE)
             ORDER BY p.full_name`,
            [groupIds, includeInactive],
          );
    const meetingRows =
      groupIds.length === 0
        ? []
        : yield* sql.unsafe<GroupMeetingRow>(
            `SELECT course_offering_group_id, id, weekday, starts_at, ends_at, classroom, room_id, is_active
             FROM public.course_offering_meeting
             WHERE course_offering_group_id = ANY($1::bigint[])
               AND ($2::boolean IS TRUE OR is_active = TRUE)
             ORDER BY weekday, starts_at`,
            [groupIds, includeInactive],
          );

    const professorsByGroup = new Map<number, ProfessorResponse[]>();
    for (const row of professorRows) {
      const groupId = Number(row.course_offering_group_id);
      const list = professorsByGroup.get(groupId);
      if (list) list.push(mapProfessor(row));
      else professorsByGroup.set(groupId, [mapProfessor(row)]);
    }

    const meetingsByGroup = new Map<number, MeetingResponse[]>();
    for (const row of meetingRows) {
      const groupId = Number(row.course_offering_group_id);
      const list = meetingsByGroup.get(groupId);
      if (list) list.push(mapMeeting(row));
      else meetingsByGroup.set(groupId, [mapMeeting(row)]);
    }

    for (const row of groupRows) {
      const groupId = Number(row.id);
      const offeringId = Number(row.course_offering_id);
      const group: GroupResponse = {
        id: groupId,
        offeringId,
        groupNumber: Number(row.group_number),
        groupType: row.group_type,
        capacity: Number(row.capacity),
        active: Boolean(row.is_active),
        professors: professorsByGroup.get(groupId) ?? [],
        meetings: meetingsByGroup.get(groupId) ?? [],
      };
      const list = grouped.get(offeringId);
      if (list) list.push(group);
      else grouped.set(offeringId, [group]);
    }

    for (const offeringId of offeringIds) {
      if (!grouped.has(offeringId)) grouped.set(offeringId, []);
    }
    return grouped;
  });

const loadGroups = (
  sql: SqlClient,
  offeringId: number,
  includeInactive = false,
): Effect.Effect<GroupResponse[], Error> =>
  loadGroupsForOfferings(sql, [offeringId], includeInactive).pipe(
    Effect.map((groups) => groups.get(offeringId) ?? []),
  );

const loadOffering = (
  sql: SqlClient,
  id: number,
  includeGroups: boolean,
  universityId?: number,
): Effect.Effect<OfferingResponse, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<OfferingRow>(
      universityId === undefined
        ? `${offeringSelect} WHERE co.id = $1`
        : `${offeringSelect} WHERE ca.university_id = $2 AND co.id = $1`,
      universityId === undefined ? [id] : [id, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: "Oferta no encontrada" });
    }
    const offering = mapOffering(rows[0]);
    if (!includeGroups) return offering;
    return { ...offering, groups: yield* loadGroups(sql, id) };
  });

// ---------------------------------------------------------------------------
// Write operations
// ---------------------------------------------------------------------------

// Lock the parent offering/group rows (callers run inside a transaction) so
// concurrent group replacements serialize, and reject inactive parents so
// active groups/professors/meetings are never created underneath them.
const lockOfferingRow = (
  sql: SqlClient,
  offeringId: number,
  universityId: number,
): Effect.Effect<{ id: number; is_active: boolean }, WriteNotFoundError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
      `SELECT co.id, co.is_active
       FROM public.course_offering co
       JOIN public.campus ca ON ca.id = co.campus_id
       WHERE ca.university_id = $2 AND co.id = $1
       FOR UPDATE OF co`,
      [offeringId, universityId],
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: "Oferta no encontrada" });
    }
    return { id: Number(rows[0].id), is_active: Boolean(rows[0].is_active) };
  });

const lockGroupParents = (
  sql: SqlClient,
  groupId: number,
): Effect.Effect<void, WriteValidationError | Error> =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ group_is_active: boolean; offering_is_active: boolean }>(
      `SELECT g.is_active AS group_is_active, co.is_active AS offering_is_active
       FROM public.course_offering_group g
       JOIN public.course_offering co ON co.id = g.course_offering_id
       WHERE g.id = $1
       FOR UPDATE OF g`,
      [groupId],
    );
    if (!rows[0]) {
      return yield* new WriteValidationError({ error: "Grupo no encontrado" });
    }
    if (!rows[0].offering_is_active) {
      return yield* new WriteValidationError({ error: "La oferta está inactiva" });
    }
    if (!rows[0].group_is_active) {
      return yield* new WriteValidationError({ error: "El grupo está inactivo" });
    }
  });

const createGroupForOffering = (
  sql: SqlClient,
  offeringId: number,
  campusId: number,
  payload: GroupCreate,
  universityId: number,
): Effect.Effect<
  GroupResponse,
  WriteConflictError | WriteValidationError | WriteNotFoundError | Error
> =>
  Effect.gen(function* () {
    const offering = yield* lockOfferingRow(sql, offeringId, universityId);
    if (!offering.is_active) {
      return yield* new WriteValidationError({ error: "La oferta está inactiva" });
    }
    yield* ensureGroupType(sql, payload.groupType);
    const existing = yield* sql.unsafe<GroupRow>(
      `${groupSelect}
       WHERE g.course_offering_id = $1 AND g.group_number = $2 FOR UPDATE`,
      [offeringId, payload.groupNumber],
    );

    let group: GroupRow;
    if (existing[0]) {
      if (existing[0].is_active) {
        return yield* new WriteConflictError({
          error: `El grupo ${payload.groupNumber} ya existe en la oferta`,
        });
      }
      const rows = yield* sql.unsafe<GroupRow>(
        `UPDATE public.course_offering_group
         SET group_type = $2, capacity = COALESCE($3, capacity),
             is_active = TRUE, deactivated_at = NULL
         WHERE id = $1
         RETURNING id, course_offering_id, group_number,
                   group_type, capacity, is_active`,
        [existing[0].id, payload.groupType, payload.capacity ?? null],
      );
      group = rows[0];
    } else {
      const rows = yield* sql.unsafe<GroupRow>(
        `INSERT INTO public.course_offering_group
           (course_offering_id, group_number, group_type, capacity)
         VALUES ($1, $2, $3, $4)
         RETURNING id, course_offering_id, group_number,
                   group_type, capacity, is_active`,
        [offeringId, payload.groupNumber, payload.groupType, payload.capacity ?? 0],
      );
      group = rows[0];
    }

    const groupId = Number(group.id);

    for (const ref of payload.professors ?? []) {
      const professor = yield* resolveProfessor(sql, ref, true, universityId);
      yield* sql.unsafe(
        `INSERT INTO public.course_offering_group_professor
           (course_offering_group_id, professor_id, is_active)
         VALUES ($1, $2, TRUE)
         ON CONFLICT (course_offering_group_id, professor_id)
         DO UPDATE SET is_active = TRUE, deactivated_at = NULL
         WHERE public.course_offering_group_professor.is_active IS DISTINCT FROM TRUE
            OR public.course_offering_group_professor.deactivated_at IS NOT NULL`,
        [groupId, professor.id],
      );
    }

    for (const meeting of payload.meetings ?? []) {
      const roomId = meeting.roomId ?? (yield* resolveRoomId(sql, campusId, meeting.classroom));
      yield* sql.unsafe(
        `INSERT INTO public.course_offering_meeting
           (course_offering_group_id, weekday, starts_at, ends_at, classroom, room_id, is_active)
         VALUES ($1, $2, $3::time, $4::time, $5, $6, TRUE)
         ON CONFLICT (course_offering_group_id, weekday, starts_at, ends_at)
         DO UPDATE SET classroom = EXCLUDED.classroom, room_id = EXCLUDED.room_id,
                       is_active = TRUE, deactivated_at = NULL
         WHERE public.course_offering_meeting.is_active IS DISTINCT FROM TRUE
            OR public.course_offering_meeting.deactivated_at IS NOT NULL
            OR public.course_offering_meeting.classroom IS DISTINCT FROM EXCLUDED.classroom
            OR public.course_offering_meeting.room_id IS DISTINCT FROM EXCLUDED.room_id`,
        [
          groupId,
          meeting.weekday,
          meeting.startsAt,
          meeting.endsAt,
          meeting.classroom ?? null,
          roomId,
        ],
      );
    }

    return yield* loadGroup(sql, group);
  });

const createOffering = (
  sql: SqlClient,
  payload: OfferingCreate,
  universityId: number,
): Effect.Effect<
  OfferingResponse,
  WriteConflictError | WriteValidationError | WriteNotFoundError | Error
> =>
  Effect.gen(function* () {
    const course = yield* resolveCourse(sql, payload, universityId);
    const campusId = yield* resolveCampusId(sql, payload, universityId);
    const unitId = yield* resolveUnitId(sql, payload, universityId);
    const termId = yield* resolveTerm(sql, payload, universityId);
    yield* ensureCourseType(sql, payload.courseType);

    const existing = yield* sql.unsafe<{ id: number | string; is_active: boolean }>(
      `SELECT id, is_active FROM public.course_offering
       WHERE course_id = $1 AND campus_id = $2 AND academic_unit_id = $3
         AND academic_term_id = $4
       FOR UPDATE`,
      [course.id, campusId, unitId, termId],
    );

    let offeringId: number;
    if (existing[0]) {
      if (existing[0].is_active) {
        return yield* new WriteConflictError({
          error: "La oferta ya existe para ese curso, campus, unidad y periodo",
        });
      }
      yield* sql.unsafe(
        `UPDATE public.course_offering
         SET credits_snapshot = $2, weekly_hours_snapshot = $3, course_type = $4,
             is_active = TRUE, deactivated_at = NULL
         WHERE id = $1`,
        [
          existing[0].id,
          payload.credits ?? course.defaultCredits,
          payload.weeklyHours ?? course.defaultWeeklyHours,
          payload.courseType ?? null,
        ],
      );
      offeringId = Number(existing[0].id);
    } else {
      const inserted = yield* sql.unsafe<{ id: number | string }>(
        `INSERT INTO public.course_offering
           (course_id, campus_id, academic_unit_id, academic_term_id,
            credits_snapshot, weekly_hours_snapshot, course_type, is_active)
         VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE)
         RETURNING id`,
        [
          course.id,
          campusId,
          unitId,
          termId,
          payload.credits ?? course.defaultCredits,
          payload.weeklyHours ?? course.defaultWeeklyHours,
          payload.courseType ?? null,
        ],
      );
      offeringId = Number(inserted[0].id);
    }

    for (const group of payload.groups ?? []) {
      yield* createGroupForOffering(sql, offeringId, campusId, group, universityId);
    }

    return yield* loadOffering(sql, offeringId, true, universityId);
  });

const patchOffering = (sql: SqlClient, params: OfferingIdParams, payload: OfferingPatch) =>
  Effect.gen(function* () {
    const university = yield* resolveUniversityBySlug(sql, params.shortName);
    if (payload.courseType !== undefined) {
      yield* ensureCourseType(sql, payload.courseType);
    }
    const values: unknown[] = [params.id, university.id];
    const assignments: string[] = [];
    if (payload.credits !== undefined) {
      values.push(payload.credits);
      assignments.push(`credits_snapshot = $${values.length}`);
    }
    if (payload.weeklyHours !== undefined) {
      values.push(payload.weeklyHours);
      assignments.push(`weekly_hours_snapshot = $${values.length}`);
    }
    if (payload.courseType !== undefined) {
      values.push(payload.courseType);
      assignments.push(`course_type = $${values.length}`);
    }
    if (payload.active !== undefined) {
      values.push(payload.active);
      assignments.push(`is_active = $${values.length}`);
      assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
    }
    if (assignments.length === 0) {
      return yield* new WriteValidationError({ error: "Nada que actualizar" });
    }
    const rows = yield* sql.unsafe<{ id: number | string }>(
      `UPDATE public.course_offering SET ${assignments.join(", ")}
       WHERE id = $1
         AND campus_id IN (SELECT id FROM public.campus WHERE university_id = $2)
       RETURNING id`,
      values,
    );
    if (!rows[0]) {
      return yield* new WriteNotFoundError({ error: "Oferta no encontrada" });
    }
    return yield* patchOfferingLoad(sql, Number(rows[0].id), university.id);
  });

const patchOfferingLoad = (sql: SqlClient, id: number, universityId: number) =>
  loadOffering(sql, id, true, universityId);

const deleteOffering = (sql: SqlClient, params: OfferingIdParams) =>
  Effect.gen(function* () {
    const university = yield* resolveUniversityBySlug(sql, params.shortName);
    yield* sql.unsafe(
      `UPDATE public.course_offering SET is_active = FALSE, deactivated_at = NOW()
       WHERE id = $1 AND is_active = TRUE
         AND campus_id IN (SELECT id FROM public.campus WHERE university_id = $2)`,
      [params.id, university.id],
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_group_professor
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_group_id IN (
         SELECT id FROM public.course_offering_group WHERE course_offering_id = $1
       )
         AND is_active = TRUE`,
      [params.id],
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_meeting
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_group_id IN (
         SELECT id FROM public.course_offering_group WHERE course_offering_id = $1
       )
         AND is_active = TRUE`,
      [params.id],
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_group
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_id = $1 AND is_active = TRUE`,
      [params.id],
    );
  });

const patchGroup = (
  sql: SqlClient,
  offeringId: number,
  groupNumber: number,
  payload: GroupPatch,
  universityId: number,
) =>
  Effect.gen(function* () {
    const group = yield* resolveGroup(sql, offeringId, groupNumber, universityId);
    if (payload.groupType !== undefined) {
      yield* ensureGroupType(sql, payload.groupType);
    }
    const values: unknown[] = [group.id];
    const assignments: string[] = [];
    if (payload.groupType !== undefined) {
      values.push(payload.groupType);
      assignments.push(`group_type = $${values.length}`);
    }
    if (payload.capacity !== undefined) {
      values.push(payload.capacity);
      assignments.push(`capacity = $${values.length}`);
    }
    if (payload.active !== undefined) {
      values.push(payload.active);
      assignments.push(`is_active = $${values.length}`);
      assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
    }
    if (assignments.length === 0) {
      return yield* new WriteValidationError({ error: "Nada que actualizar" });
    }
    const rows = yield* sql.unsafe<GroupRow>(
      `UPDATE public.course_offering_group SET ${assignments.join(", ")}
       WHERE id = $1
       RETURNING id, course_offering_id, group_number,
                 group_type, capacity, is_active`,
      values,
    );
    return yield* loadGroup(sql, rows[0]);
  });

const deleteGroup = (
  sql: SqlClient,
  offeringId: number,
  groupNumber: number,
  universityId: number,
) =>
  Effect.gen(function* () {
    const rows = yield* sql.unsafe<{ id: number | string }>(
      `SELECT g.id
       FROM public.course_offering_group g
       JOIN public.course_offering co ON co.id = g.course_offering_id
       JOIN public.campus ca ON ca.id = co.campus_id
       WHERE ca.university_id = $3 AND g.course_offering_id = $1 AND g.group_number = $2`,
      [offeringId, groupNumber, universityId],
    );
    if (!rows[0]) return;
    const groupId = Number(rows[0].id);
    yield* sql.unsafe(
      `UPDATE public.course_offering_group SET is_active = FALSE, deactivated_at = NOW()
       WHERE id = $1 AND is_active = TRUE`,
      [groupId],
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_group_professor
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_group_id = $1 AND is_active = TRUE`,
      [groupId],
    );
    yield* sql.unsafe(
      `UPDATE public.course_offering_meeting
       SET is_active = FALSE, deactivated_at = NOW()
       WHERE course_offering_group_id = $1 AND is_active = TRUE`,
      [groupId],
    );
  });

const addGroupProfessors = (
  sql: SqlClient,
  groupId: number,
  payload: ProfessorCreate | readonly ProfessorCreate[],
  replace: boolean,
  universityId: number,
) =>
  Effect.gen(function* () {
    const items = Array.isArray(payload) ? payload : [payload];
    if (items.length > MAX_BATCH_SIZE) {
      return yield* new WriteBatchError({
        index: MAX_BATCH_SIZE,
        path: "/professors",
        message: `Máximo ${MAX_BATCH_SIZE} elementos por solicitud`,
      });
    }

    yield* lockGroupParents(sql, groupId);

    const professorIds: number[] = [];
    for (const item of items) {
      const professor = yield* resolveProfessor(sql, item.fullName, true, universityId);
      professorIds.push(Number(professor.id));
      yield* sql.unsafe(
        `INSERT INTO public.course_offering_group_professor
           (course_offering_group_id, professor_id, is_active)
         VALUES ($1, $2, TRUE)
         ON CONFLICT (course_offering_group_id, professor_id)
         DO UPDATE SET is_active = TRUE, deactivated_at = NULL
         WHERE public.course_offering_group_professor.is_active IS DISTINCT FROM TRUE
            OR public.course_offering_group_professor.deactivated_at IS NOT NULL`,
        [groupId, professor.id],
      );
    }

    if (replace) {
      // Deactivate only after upserting, and only rows absent from the new
      // set: re-submitting the same professors is then a true no-op.
      yield* sql.unsafe(
        `UPDATE public.course_offering_group_professor
         SET is_active = FALSE, deactivated_at = NOW()
         WHERE course_offering_group_id = $1 AND is_active = TRUE
           AND NOT (professor_id = ANY($2::bigint[]))`,
        [groupId, professorIds],
      );
    }

    return yield* loadGroupProfessors(sql, groupId);
  });

const removeGroupProfessors = (
  sql: SqlClient,
  groupId: number,
  payload: ProfessorCreate | readonly ProfessorCreate[],
  universityId: number,
) =>
  Effect.gen(function* () {
    const items = Array.isArray(payload) ? payload : [payload];
    if (items.length > MAX_BATCH_SIZE) {
      return yield* new WriteBatchError({
        index: MAX_BATCH_SIZE,
        path: "/professors",
        message: `Máximo ${MAX_BATCH_SIZE} elementos por solicitud`,
      });
    }
    for (const item of items) {
      const rows = yield* sql.unsafe<{ id: number | string }>(
        "SELECT id FROM public.professor WHERE university_id = $2 AND full_name = $1",
        [item.fullName, universityId],
      );
      if (rows[0]) {
        yield* sql.unsafe(
          `UPDATE public.course_offering_group_professor
           SET is_active = FALSE, deactivated_at = NOW()
           WHERE course_offering_group_id = $1 AND professor_id = $2 AND is_active = TRUE`,
          [groupId, rows[0].id],
        );
      }
    }
    return yield* loadGroupProfessors(sql, groupId);
  });

const addGroupMeetings = (
  sql: SqlClient,
  groupId: number,
  campusId: number,
  payload: MeetingCreate | readonly MeetingCreate[],
  replace: boolean,
) =>
  Effect.gen(function* () {
    const items = Array.isArray(payload) ? payload : [payload];
    if (items.length > MAX_BATCH_SIZE) {
      return yield* new WriteBatchError({
        index: MAX_BATCH_SIZE,
        path: "/meetings",
        message: `Máximo ${MAX_BATCH_SIZE} elementos por solicitud`,
      });
    }

    yield* lockGroupParents(sql, groupId);

    for (const item of items) {
      const roomId = item.roomId ?? (yield* resolveRoomId(sql, campusId, item.classroom));
      yield* sql.unsafe(
        `INSERT INTO public.course_offering_meeting
           (course_offering_group_id, weekday, starts_at, ends_at, classroom, room_id, is_active)
         VALUES ($1, $2, $3::time, $4::time, $5, $6, TRUE)
         ON CONFLICT (course_offering_group_id, weekday, starts_at, ends_at)
         DO UPDATE SET classroom = EXCLUDED.classroom, room_id = EXCLUDED.room_id,
                       is_active = TRUE, deactivated_at = NULL
         WHERE public.course_offering_meeting.is_active IS DISTINCT FROM TRUE
            OR public.course_offering_meeting.deactivated_at IS NOT NULL
            OR public.course_offering_meeting.classroom IS DISTINCT FROM EXCLUDED.classroom
            OR public.course_offering_meeting.room_id IS DISTINCT FROM EXCLUDED.room_id`,
        [groupId, item.weekday, item.startsAt, item.endsAt, item.classroom ?? null, roomId],
      );
    }

    if (replace) {
      // Deactivate only rows absent from the new set (see professors above).
      yield* sql.unsafe(
        `UPDATE public.course_offering_meeting m
         SET is_active = FALSE, deactivated_at = NOW()
         WHERE m.course_offering_group_id = $1 AND m.is_active = TRUE
           AND NOT EXISTS (
             SELECT 1
             FROM unnest($2::integer[], $3::time[], $4::time[])
               AS d(weekday, starts_at, ends_at)
             WHERE d.weekday = m.weekday
               AND d.starts_at = m.starts_at
               AND d.ends_at = m.ends_at
           )`,
        [
          groupId,
          items.map((item) => item.weekday),
          items.map((item) => item.startsAt),
          items.map((item) => item.endsAt),
        ],
      );
    }

    return yield* loadGroupMeetings(sql, groupId);
  });

const removeGroupMeetings = (
  sql: SqlClient,
  groupId: number,
  payload: MeetingCreate | readonly MeetingCreate[],
) =>
  Effect.gen(function* () {
    const items = Array.isArray(payload) ? payload : [payload];
    if (items.length > MAX_BATCH_SIZE) {
      return yield* new WriteBatchError({
        index: MAX_BATCH_SIZE,
        path: "/meetings",
        message: `Máximo ${MAX_BATCH_SIZE} elementos por solicitud`,
      });
    }
    for (const item of items) {
      yield* sql.unsafe(
        `UPDATE public.course_offering_meeting
         SET is_active = FALSE, deactivated_at = NOW()
         WHERE course_offering_group_id = $1 AND weekday = $2
           AND starts_at = $3::time AND ends_at = $4::time AND is_active = TRUE`,
        [groupId, item.weekday, item.startsAt, item.endsAt],
      );
    }
    return yield* loadGroupMeetings(sql, groupId);
  });

const listOfferings = (
  sql: SqlClient,
  query: OfferingQuery | SlugOfferingQuery,
  universityId: number,
) =>
  Effect.gen(function* () {
    const includeInactive = toBoolean(query.includeInactive);
    yield* assertInactiveAccess(includeInactive);

    const where: string[] = [];
    const values: unknown[] = [universityId];
    where.push("ca.university_id = $1");

    if (!includeInactive) {
      where.push("co.is_active = TRUE");
      where.push("at.is_active = TRUE");
    }
    if (query.course) {
      values.push(query.course);
      where.push(`c.code = $${values.length}`);
    }
    if (query.campus) {
      values.push(query.campus);
      where.push(`ca.code = $${values.length}`);
    }
    if (query.unit) {
      values.push(query.unit);
      where.push(`au.code = $${values.length}`);
    }
    if (query.year) {
      values.push(query.year);
      where.push(`at.year = $${values.length}`);
    }
    if (query.modality) {
      values.push(query.modality);
      where.push(`am.code = $${values.length}`);
    }
    if (query.period) {
      values.push(query.period);
      where.push(`at.period_number = $${values.length}`);
    }

    const limit = Math.min(Math.max(query.limit ?? 100, 1), 500);
    const offset = Math.max(query.offset ?? 0, 0);
    values.push(limit);
    const limitParam = `$${values.length}`;
    values.push(offset);
    const offsetParam = `$${values.length}`;

    const rows = yield* sql.unsafe<OfferingRow>(
      `${offeringSelect}
       ${where.length > 0 ? `WHERE ${where.join(" AND ")}` : ""}
       ORDER BY at.year DESC, at.period_number DESC, c.code ASC, co.id ASC
       LIMIT ${limitParam} OFFSET ${offsetParam}`,
      values,
    );

    if (query.include === "groups") {
      const offerings = rows.map(mapOffering);
      const grouped = yield* loadGroupsForOfferings(
        sql,
        offerings.map((offering) => offering.id),
        includeInactive,
      );
      return offerings.map((offering) => ({
        ...offering,
        groups: grouped.get(offering.id) ?? [],
      }));
    }

    return rows.map(mapOffering);
  });

// ---------------------------------------------------------------------------
// Handler
// ---------------------------------------------------------------------------

export const offeringsHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "offerings",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;

    return handlers
      .handle("list", ({ query }) => mapReadErrors(listOfferings(sql, query, query.universityId)))
      .handle("listByUniversity", ({ params, query }) =>
        mapReadErrors(
          Effect.gen(function* () {
            const university = yield* resolveUniversityBySlug(sql, params.shortName);
            return yield* listOfferings(sql, query, university.id);
          }),
        ),
      )
      .handle("create", ({ params, payload }) =>
        Effect.gen(function* () {
          const universityId = yield* requireScopedUniversityWrite(
            sql,
            "offering",
            params.shortName,
          );
          return yield* runBatch(sql, payload, "/offerings", (item) =>
            createOffering(sql, item, universityId),
          );
        }),
      )
      .handle("updateOfferings", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "offering", params.shortName);
          return yield* runBatch(sql, payload, "/offerings", (item) =>
            patchOffering(sql, { shortName: params.shortName, id: item.id }, item),
          );
        }),
      )
      .handle("update", ({ params, payload }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "offering", params.shortName);
          return yield* runBatch(sql, payload, `/offerings/${params.id}`, (item) =>
            patchOffering(sql, params, item),
          );
        }),
      )
      .handle("remove", ({ params }) =>
        Effect.gen(function* () {
          yield* requireScopedUniversityWrite(sql, "offering", params.shortName);
          yield* mapTransaction(sql.withTransaction(deleteOffering(sql, params)), "/offerings");
        }),
      )
      .handle("listGroups", ({ params, query }) =>
        mapReadErrors(
          Effect.gen(function* () {
            const includeInactive = toBoolean(query.includeInactive);
            yield* assertInactiveAccess(includeInactive);
            const university = yield* resolveUniversityBySlug(sql, params.shortName);
            const offering = yield* loadOffering(sql, params.id, false, university.id);
            if (!includeInactive && !offering.active) return [];
            return yield* loadGroups(sql, params.id, includeInactive);
          }),
        ),
      )
      .handle("createGroup", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const offering = yield* loadOffering(sql, params.id, false, universityId);
            return yield* runBatch(sql, payload, `/offerings/${params.id}/groups`, (item) =>
              createGroupForOffering(sql, offering.id, offering.campusId, item, universityId),
            );
          }),
          `/offerings/${params.id}/groups`,
        ),
      )
      .handle("updateGroups", ({ params, payload }) =>
        Effect.gen(function* () {
          const universityId = yield* requireScopedUniversityWrite(
            sql,
            "offering",
            params.shortName,
          );
          return yield* runBatch(sql, payload, `/offerings/${params.id}/groups`, (item) =>
            patchGroup(sql, params.id, item.groupNumber, item, universityId),
          );
        }),
      )
      .handle("updateGroup", ({ params, payload }) =>
        Effect.gen(function* () {
          const universityId = yield* requireScopedUniversityWrite(
            sql,
            "offering",
            params.shortName,
          );
          return yield* runBatch(
            sql,
            payload,
            `/offerings/${params.id}/groups/${params.groupNumber}`,
            (item) => patchGroup(sql, params.id, params.groupNumber, item, universityId),
          );
        }),
      )
      .handle("deleteGroup", ({ params }) =>
        Effect.gen(function* () {
          const universityId = yield* requireScopedUniversityWrite(
            sql,
            "offering",
            params.shortName,
          );
          yield* mapTransaction(
            sql.withTransaction(deleteGroup(sql, params.id, params.groupNumber, universityId)),
            "/groups",
          );
        }),
      )
      .handle("listGroupProfessors", ({ params, query }) =>
        mapReadErrors(
          Effect.gen(function* () {
            const includeInactive = toBoolean(query.includeInactive);
            yield* assertInactiveAccess(includeInactive);
            const university = yield* resolveUniversityBySlug(sql, params.shortName);
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, university.id);
            return yield* loadGroupProfessors(sql, Number(group.id), includeInactive);
          }),
        ),
      )
      .handle("addGroupProfessors", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, universityId);
            return yield* sql.withTransaction(
              addGroupProfessors(sql, Number(group.id), payload, false, universityId),
            );
          }),
          "/professors",
        ),
      )
      .handle("replaceGroupProfessors", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, universityId);
            return yield* sql.withTransaction(
              addGroupProfessors(sql, Number(group.id), payload, true, universityId),
            );
          }),
          "/professors",
        ),
      )
      .handle("removeGroupProfessors", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, universityId);
            return yield* sql.withTransaction(
              removeGroupProfessors(sql, Number(group.id), payload, universityId),
            );
          }),
          "/professors",
        ),
      )
      .handle("listGroupMeetings", ({ params, query }) =>
        mapReadErrors(
          Effect.gen(function* () {
            const includeInactive = toBoolean(query.includeInactive);
            yield* assertInactiveAccess(includeInactive);
            const university = yield* resolveUniversityBySlug(sql, params.shortName);
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, university.id);
            return yield* loadGroupMeetings(sql, Number(group.id), includeInactive);
          }),
        ),
      )
      .handle("addGroupMeetings", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, universityId);
            const offering = yield* loadOffering(sql, params.id, false, universityId);
            return yield* sql.withTransaction(
              addGroupMeetings(sql, Number(group.id), offering.campusId, payload, false),
            );
          }),
          "/meetings",
        ),
      )
      .handle("replaceGroupMeetings", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, universityId);
            const offering = yield* loadOffering(sql, params.id, false, universityId);
            return yield* sql.withTransaction(
              addGroupMeetings(sql, Number(group.id), offering.campusId, payload, true),
            );
          }),
          "/meetings",
        ),
      )
      .handle("removeGroupMeetings", ({ params, payload }) =>
        mapTransaction(
          Effect.gen(function* () {
            const universityId = yield* requireScopedUniversityWrite(
              sql,
              "offering",
              params.shortName,
            );
            const group = yield* resolveGroup(sql, params.id, params.groupNumber, universityId);
            return yield* sql.withTransaction(removeGroupMeetings(sql, Number(group.id), payload));
          }),
          "/meetings",
        ),
      );
  }),
);

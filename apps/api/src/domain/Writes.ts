import { Schema } from "effect";

import { TermSummary } from "./Terms";

// ---------------------------------------------------------------------------
// Shared errors
// ---------------------------------------------------------------------------

export class WriteNotFoundError extends Schema.TaggedError<WriteNotFoundError>()(
  "WriteNotFoundError",
  { error: Schema.String },
  { httpApiStatus: 404 },
) {}

export class WriteConflictError extends Schema.TaggedError<WriteConflictError>()(
  "WriteConflictError",
  { error: Schema.String },
  { httpApiStatus: 409 },
) {}

export class WriteValidationError extends Schema.TaggedError<WriteValidationError>()(
  "WriteValidationError",
  { error: Schema.String, path: Schema.optional(Schema.String) },
  { httpApiStatus: 400 },
) {}

export const ProfessorCandidate = Schema.Struct({
  id: Schema.Number,
  fullName: Schema.String,
});
export type ProfessorCandidate = typeof ProfessorCandidate.Type;

export class ProfessorAmbiguousError extends Schema.TaggedError<ProfessorAmbiguousError>()(
  "ProfessorAmbiguousError",
  {
    error: Schema.String,
    candidates: Schema.Array(ProfessorCandidate),
  },
  { httpApiStatus: 409 },
) {}

export class WriteBatchError extends Schema.TaggedError<WriteBatchError>()(
  "WriteBatchError",
  {
    index: Schema.Number,
    path: Schema.String,
    message: Schema.String,
  },
  { httpApiStatus: 400 },
) {}

export class WriteServerError extends Schema.TaggedError<WriteServerError>()(
  "WriteServerError",
  { error: Schema.String },
  { httpApiStatus: 500 },
) {}

export const WriteErrors = [
  WriteNotFoundError,
  WriteConflictError,
  WriteValidationError,
  WriteBatchError,
  WriteServerError,
  ProfessorAmbiguousError,
] as const;

// ---------------------------------------------------------------------------
// Shared query/params
// ---------------------------------------------------------------------------

export class IncludeInactiveQuery extends Schema.Class<IncludeInactiveQuery>(
  "IncludeInactiveQuery",
)({
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
}) {}

export class StudyPlansListQuery extends Schema.Class<StudyPlansListQuery>("StudyPlansListQuery")({
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
  include: Schema.optional(Schema.Literals(["children"])),
}) {}

export class SlugCampusesQuery extends Schema.Class<SlugCampusesQuery>("SlugCampusesQuery")({
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
  all: Schema.optional(Schema.Literals(["true", "false"])),
}) {}

export class SlugAcademicUnitsQuery extends Schema.Class<SlugAcademicUnitsQuery>(
  "SlugAcademicUnitsQuery",
)({
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
  include: Schema.optional(Schema.Literals(["campuses"])),
}) {}

export class SlugProfessorsQuery extends Schema.Class<SlugProfessorsQuery>("SlugProfessorsQuery")({
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
  limit: Schema.optional(Schema.NumberFromString),
  offset: Schema.optional(Schema.NumberFromString),
}) {}

export class UniversitySlugParams extends Schema.Class<UniversitySlugParams>(
  "UniversitySlugParams",
)({
  shortName: Schema.String,
}) {}

export class CodeParams extends Schema.Class<CodeParams>("CodeParams")({
  shortName: Schema.String,
  code: Schema.String,
}) {}

export class CodeAndValueParams extends Schema.Class<CodeAndValueParams>("CodeAndValueParams")({
  shortName: Schema.String,
  code: Schema.String,
  value: Schema.String,
}) {}

export class UnitPlanParams extends Schema.Class<UnitPlanParams>("UnitPlanParams")({
  shortName: Schema.String,
  code: Schema.String,
  externalPlanId: Schema.String,
}) {}

export class UnitPlanLevelParams extends Schema.Class<UnitPlanLevelParams>("UnitPlanLevelParams")({
  shortName: Schema.String,
  code: Schema.String,
  externalPlanId: Schema.String,
  levelNumber: Schema.NumberFromString,
}) {}

export class RoomParams extends Schema.Class<RoomParams>("RoomParams")({
  shortName: Schema.String,
  code: Schema.String,
  building: Schema.String,
  number: Schema.NumberFromString,
}) {}

export class ProfessorParams extends Schema.Class<ProfessorParams>("ProfessorParams")({
  shortName: Schema.String,
  id: Schema.String,
}) {}

export class ModalityCodeParams extends Schema.Class<ModalityCodeParams>("ModalityCodeParams")({
  shortName: Schema.String,
  code: Schema.String,
}) {}

// ---------------------------------------------------------------------------
// Batch helper schema pairs
// ---------------------------------------------------------------------------

const batch = <S extends Schema.Top>(schema: S) => Schema.Union([schema, Schema.Array(schema)]);

// ---------------------------------------------------------------------------
// Campuses
// ---------------------------------------------------------------------------

export const CampusResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  main: Schema.Boolean,
  active: Schema.Boolean,
});
export type CampusResponse = typeof CampusResponse.Type;

// The university comes from the path slug (`/universities/:shortName/...`).
// `universityId` is accepted only so a payload naming a DIFFERENT university
// can be rejected with 400; it is never used as the source of truth.
export const CampusCreate = Schema.Struct({
  code: Schema.String,
  name: Schema.String,
  universityId: Schema.optional(Schema.Number),
  main: Schema.optional(Schema.Boolean),
});
export type CampusCreate = typeof CampusCreate.Type;

export const CampusCreateBatch = batch(CampusCreate);
export type CampusCreateBatch = typeof CampusCreateBatch.Type;

export const CampusPatch = Schema.Struct({
  name: Schema.optional(Schema.String),
  universityId: Schema.optional(Schema.Number),
  main: Schema.optional(Schema.Boolean),
  active: Schema.optional(Schema.Boolean),
});
export type CampusPatch = typeof CampusPatch.Type;

export const CampusPatchBatch = batch(CampusPatch);
export type CampusPatchBatch = typeof CampusPatchBatch.Type;

export const CampusUpdate = Schema.Struct({
  code: Schema.String,
  name: Schema.optional(Schema.String),
  universityId: Schema.optional(Schema.Number),
  main: Schema.optional(Schema.Boolean),
  active: Schema.optional(Schema.Boolean),
});
export type CampusUpdate = typeof CampusUpdate.Type;
export const CampusUpdateBatch = batch(CampusUpdate);
export type CampusUpdateBatch = typeof CampusUpdateBatch.Type;

// ---------------------------------------------------------------------------
// Rooms
// ---------------------------------------------------------------------------

export const RoomResponse = Schema.Struct({
  id: Schema.Number,
  campusId: Schema.Number,
  campusCode: Schema.String,
  building: Schema.String,
  number: Schema.Number,
  code: Schema.String,
  active: Schema.Boolean,
});
export type RoomResponse = typeof RoomResponse.Type;

export const RoomCreate = Schema.Struct({
  building: Schema.String.check(Schema.isPattern(/^[A-Z0-9 _./-]{1,20}$/)),
  number: Schema.Number,
});
export type RoomCreate = typeof RoomCreate.Type;

export const RoomCreateBatch = batch(RoomCreate);
export type RoomCreateBatch = typeof RoomCreateBatch.Type;

export const RoomPatch = Schema.Struct({
  active: Schema.optional(Schema.Boolean),
});
export type RoomPatch = typeof RoomPatch.Type;

export const RoomPatchBatch = batch(RoomPatch);
export type RoomPatchBatch = typeof RoomPatchBatch.Type;

export const RoomUpdate = Schema.Struct({
  building: Schema.String.check(Schema.isPattern(/^[A-Z0-9 _./-]{1,20}$/)),
  number: Schema.Number,
  active: Schema.optional(Schema.Boolean),
});
export type RoomUpdate = typeof RoomUpdate.Type;
export const RoomUpdateBatch = batch(RoomUpdate);
export type RoomUpdateBatch = typeof RoomUpdateBatch.Type;

// ---------------------------------------------------------------------------
// Academic units
// ---------------------------------------------------------------------------

export const AcademicUnitResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  active: Schema.Boolean,
});
export type AcademicUnitResponse = typeof AcademicUnitResponse.Type;

export const AcademicUnitWithCampusesResponse = Schema.Struct({
  ...AcademicUnitResponse.fields,
  campuses: Schema.optional(Schema.Array(CampusResponse)),
});
export type AcademicUnitWithCampusesResponse = typeof AcademicUnitWithCampusesResponse.Type;

export const AcademicUnitCreate = Schema.Struct({
  code: Schema.String,
  name: Schema.String,
  // Path slug is the source of truth; a mismatched universityId is rejected (400).
  universityId: Schema.optional(Schema.Number),
});
export type AcademicUnitCreate = typeof AcademicUnitCreate.Type;

export const AcademicUnitCreateBatch = batch(AcademicUnitCreate);
export type AcademicUnitCreateBatch = typeof AcademicUnitCreateBatch.Type;

export const AcademicUnitPatch = Schema.Struct({
  name: Schema.optional(Schema.String),
  universityId: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type AcademicUnitPatch = typeof AcademicUnitPatch.Type;

export const AcademicUnitPatchBatch = batch(AcademicUnitPatch);
export type AcademicUnitPatchBatch = typeof AcademicUnitPatchBatch.Type;

export const AcademicUnitUpdate = Schema.Struct({
  code: Schema.String,
  name: Schema.optional(Schema.String),
  universityId: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type AcademicUnitUpdate = typeof AcademicUnitUpdate.Type;
export const AcademicUnitUpdateBatch = batch(AcademicUnitUpdate);
export type AcademicUnitUpdateBatch = typeof AcademicUnitUpdateBatch.Type;

// ---------------------------------------------------------------------------
// Study plans
// ---------------------------------------------------------------------------

export const StudyPlanResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  academicUnitId: Schema.Number,
  academicUnitCode: Schema.String,
  externalPlanId: Schema.String,
  name: Schema.String,
  academicDegree: Schema.NullOr(Schema.String),
  modality: Schema.NullOr(Schema.String),
  active: Schema.Boolean,
});
export type StudyPlanResponse = typeof StudyPlanResponse.Type;

export const StudyPlanCreate = Schema.Struct({
  externalPlanId: Schema.String,
  name: Schema.String,
  academicDegree: Schema.optional(Schema.NullOr(Schema.String)),
  modality: Schema.String,
  firstLevelNumber: Schema.optional(Schema.Number),
});
export type StudyPlanCreate = typeof StudyPlanCreate.Type;

export const StudyPlanCreateBatch = batch(StudyPlanCreate);
export type StudyPlanCreateBatch = typeof StudyPlanCreateBatch.Type;

export const StudyPlanPatch = Schema.Struct({
  name: Schema.optional(Schema.String),
  academicDegree: Schema.optional(Schema.NullOr(Schema.String)),
  modality: Schema.optional(Schema.String),
  firstLevelNumber: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type StudyPlanPatch = typeof StudyPlanPatch.Type;

export const StudyPlanPatchBatch = batch(StudyPlanPatch);
export type StudyPlanPatchBatch = typeof StudyPlanPatchBatch.Type;

export const StudyPlanUpdate = Schema.Struct({
  externalPlanId: Schema.String,
  name: Schema.optional(Schema.String),
  academicDegree: Schema.optional(Schema.NullOr(Schema.String)),
  modality: Schema.optional(Schema.String),
  firstLevelNumber: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type StudyPlanUpdate = typeof StudyPlanUpdate.Type;
export const StudyPlanUpdateBatch = batch(StudyPlanUpdate);
export type StudyPlanUpdateBatch = typeof StudyPlanUpdateBatch.Type;

// ---------------------------------------------------------------------------
// Study plan levels and their courses
// ---------------------------------------------------------------------------

export const LevelResponse = Schema.Struct({
  id: Schema.Number,
  studyPlanId: Schema.Number,
  levelNumber: Schema.Number,
  levelLabel: Schema.String,
  active: Schema.Boolean,
});
export type LevelResponse = typeof LevelResponse.Type;

export const LevelCreate = Schema.Struct({
  levelNumber: Schema.Number,
  levelLabel: Schema.String,
});
export type LevelCreate = typeof LevelCreate.Type;

export const LevelCreateBatch = batch(LevelCreate);
export type LevelCreateBatch = typeof LevelCreateBatch.Type;

export const LevelPatch = Schema.Struct({
  levelLabel: Schema.optional(Schema.String),
  active: Schema.optional(Schema.Boolean),
});
export type LevelPatch = typeof LevelPatch.Type;

export const LevelPatchBatch = batch(LevelPatch);
export type LevelPatchBatch = typeof LevelPatchBatch.Type;

export const LevelUpdate = Schema.Struct({
  levelNumber: Schema.Number,
  levelLabel: Schema.optional(Schema.String),
  active: Schema.optional(Schema.Boolean),
});
export type LevelUpdate = typeof LevelUpdate.Type;
export const LevelUpdateBatch = batch(LevelUpdate);
export type LevelUpdateBatch = typeof LevelUpdateBatch.Type;

export const LevelCourseInput = Schema.Struct({
  courseId: Schema.optional(Schema.Int),
  courseCode: Schema.optional(Schema.String),
  credits: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(0))),
  weeklyHours: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(0))),
  sortOrder: Schema.optional(Schema.Int),
});
export type LevelCourseInput = typeof LevelCourseInput.Type;

export const LevelCoursesPut = Schema.Array(LevelCourseInput).check(Schema.isMaxLength(2000));
export type LevelCoursesPut = typeof LevelCoursesPut.Type;

export const LevelCourseResponse = Schema.Struct({
  id: Schema.Number,
  courseId: Schema.Number,
  courseCode: Schema.String,
  courseName: Schema.String,
  credits: Schema.Number,
  weeklyHours: Schema.Number,
  sortOrder: Schema.Number,
  active: Schema.optional(Schema.Boolean),
});
export type LevelCourseResponse = typeof LevelCourseResponse.Type;

// ---------------------------------------------------------------------------
// Courses
// ---------------------------------------------------------------------------

export const CourseResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  universitySlug: Schema.String,
  code: Schema.String,
  name: Schema.String,
  defaultCredits: Schema.Number,
  defaultWeeklyHours: Schema.Number,
  active: Schema.Boolean,
});
export type CourseResponse = typeof CourseResponse.Type;

export const CourseCreate = Schema.Struct({
  code: Schema.String,
  name: Schema.String,
  defaultCredits: Schema.optional(Schema.Number),
  defaultWeeklyHours: Schema.optional(Schema.Number),
});
export type CourseCreate = typeof CourseCreate.Type;

export const CourseCreateBatch = batch(CourseCreate);
export type CourseCreateBatch = typeof CourseCreateBatch.Type;

export const CoursePatch = Schema.Struct({
  name: Schema.optional(Schema.String),
  defaultCredits: Schema.optional(Schema.Number),
  defaultWeeklyHours: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type CoursePatch = typeof CoursePatch.Type;

export const CoursePatchBatch = batch(CoursePatch);
export type CoursePatchBatch = typeof CoursePatchBatch.Type;

export const CourseUpdate = Schema.Struct({
  code: Schema.String,
  name: Schema.optional(Schema.String),
  defaultCredits: Schema.optional(Schema.Number),
  defaultWeeklyHours: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type CourseUpdate = typeof CourseUpdate.Type;
export const CourseUpdateBatch = batch(CourseUpdate);
export type CourseUpdateBatch = typeof CourseUpdateBatch.Type;

// ---------------------------------------------------------------------------
// Professors
// ---------------------------------------------------------------------------

export const ProfessorResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  universitySlug: Schema.String,
  fullName: Schema.String,
  active: Schema.Boolean,
  linkActive: Schema.optional(Schema.Boolean),
});
export type ProfessorResponse = typeof ProfessorResponse.Type;

export const ProfessorCreate = Schema.Struct({
  fullName: Schema.String,
});
export type ProfessorCreate = typeof ProfessorCreate.Type;

export const ProfessorCreateBatch = batch(ProfessorCreate);
export type ProfessorCreateBatch = typeof ProfessorCreateBatch.Type;

export const ProfessorPatch = Schema.Struct({
  active: Schema.optional(Schema.Boolean),
});
export type ProfessorPatch = typeof ProfessorPatch.Type;

export const ProfessorPatchBatch = batch(ProfessorPatch);
export type ProfessorPatchBatch = typeof ProfessorPatchBatch.Type;

export const ProfessorUpdate = Schema.Struct({
  id: Schema.optional(Schema.Number),
  fullName: Schema.optional(Schema.String),
  active: Schema.optional(Schema.Boolean),
});
export type ProfessorUpdate = typeof ProfessorUpdate.Type;
export const ProfessorUpdateBatch = batch(ProfessorUpdate);
export type ProfessorUpdateBatch = typeof ProfessorUpdateBatch.Type;

// ---------------------------------------------------------------------------
// Course relations
// ---------------------------------------------------------------------------

export const RelationInput = Schema.Struct({
  fromCourseId: Schema.optional(Schema.Int),
  fromCourseCode: Schema.optional(Schema.String),
  toCourseId: Schema.optional(Schema.Int),
  toCourseCode: Schema.optional(Schema.String),
  relationType: Schema.Literals(["PREREQUISITE", "COREQUISITE", "EQUIVALENT"]),
});
export type RelationInput = typeof RelationInput.Type;

export const RelationsPut = Schema.Array(RelationInput).check(Schema.isMaxLength(2000));
export type RelationsPut = typeof RelationsPut.Type;

export const CodesPut = Schema.Array(Schema.String).check(Schema.isMaxLength(200));
export type CodesPut = typeof CodesPut.Type;

export const RelationResponse = Schema.Struct({
  id: Schema.Number,
  studyPlanId: Schema.Number,
  fromCourseId: Schema.Number,
  fromCourseCode: Schema.String,
  toCourseId: Schema.Number,
  toCourseCode: Schema.String,
  relationType: Schema.String,
  active: Schema.Boolean,
});
export type RelationResponse = typeof RelationResponse.Type;

export const LevelWithCoursesResponse = Schema.Struct({
  ...LevelResponse.fields,
  courses: Schema.optional(Schema.Array(LevelCourseResponse)),
});
export type LevelWithCoursesResponse = typeof LevelWithCoursesResponse.Type;

export const StudyPlanWithChildrenResponse = Schema.Struct({
  ...StudyPlanResponse.fields,
  campuses: Schema.optional(Schema.Array(CampusResponse)),
  levels: Schema.optional(Schema.Array(LevelWithCoursesResponse)),
  relations: Schema.optional(Schema.Array(RelationResponse)),
});
export type StudyPlanWithChildrenResponse = typeof StudyPlanWithChildrenResponse.Type;

// ---------------------------------------------------------------------------
// Offerings
// ---------------------------------------------------------------------------

export const GroupProfessorRef = Schema.Union([
  Schema.String,
  Schema.Struct({
    id: Schema.optional(Schema.Int),
    fullName: Schema.optional(Schema.String),
  }),
]);
export type GroupProfessorRef = typeof GroupProfessorRef.Type;

export const MeetingCreate = Schema.Struct({
  weekday: Schema.Int.check(Schema.isBetween({ minimum: 1, maximum: 7 })),
  startsAt: Schema.String.check(Schema.isPattern(/^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/)),
  endsAt: Schema.String.check(Schema.isPattern(/^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/)),
  classroom: Schema.optional(Schema.NullOr(Schema.String)),
  roomId: Schema.optional(Schema.NullOr(Schema.Int)),
});
export type MeetingCreate = typeof MeetingCreate.Type;

export const GroupCreate = Schema.Struct({
  groupNumber: Schema.Int.check(Schema.isGreaterThanOrEqualTo(1)),
  groupType: Schema.String,
  capacity: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(0))),
  professors: Schema.optional(Schema.Array(GroupProfessorRef).check(Schema.isMaxLength(200))),
  meetings: Schema.optional(Schema.Array(MeetingCreate).check(Schema.isMaxLength(200))),
});
export type GroupCreate = typeof GroupCreate.Type;

export const MeetingCreateBatch = batch(MeetingCreate);
export type MeetingCreateBatch = typeof MeetingCreateBatch.Type;

export const OfferingCreate = Schema.Struct({
  courseId: Schema.optional(Schema.Number),
  courseCode: Schema.optional(Schema.String),
  course: Schema.optional(Schema.String),
  campusId: Schema.optional(Schema.Number),
  campusCode: Schema.optional(Schema.String),
  campus: Schema.optional(Schema.String),
  academicUnitId: Schema.optional(Schema.Number),
  academicUnitCode: Schema.optional(Schema.String),
  unit: Schema.optional(Schema.String),
  termId: Schema.optional(Schema.Number),
  year: Schema.optional(Schema.Number),
  modality: Schema.optional(Schema.String),
  period: Schema.optional(Schema.Number),
  credits: Schema.optional(Schema.Number),
  weeklyHours: Schema.optional(Schema.Number),
  courseType: Schema.optional(Schema.NullOr(Schema.String)),
  groups: Schema.optional(Schema.Array(GroupCreate).check(Schema.isMaxLength(200))),
});
export type OfferingCreate = typeof OfferingCreate.Type;

export const OfferingCreateBatch = batch(OfferingCreate);
export type OfferingCreateBatch = typeof OfferingCreateBatch.Type;

export const OfferingPatch = Schema.Struct({
  credits: Schema.optional(Schema.Number),
  weeklyHours: Schema.optional(Schema.Number),
  courseType: Schema.optional(Schema.NullOr(Schema.String)),
  active: Schema.optional(Schema.Boolean),
});
export type OfferingPatch = typeof OfferingPatch.Type;

export const OfferingPatchBatch = batch(OfferingPatch);
export type OfferingPatchBatch = typeof OfferingPatchBatch.Type;

export const OfferingIdParams = Schema.Struct({
  shortName: Schema.String,
  id: Schema.NumberFromString,
});
export type OfferingIdParams = typeof OfferingIdParams.Type;

export const GroupParams = Schema.Struct({
  shortName: Schema.String,
  id: Schema.NumberFromString,
  groupNumber: Schema.NumberFromString.check(Schema.isInt(), Schema.isGreaterThanOrEqualTo(1)),
});
export type GroupParams = typeof GroupParams.Type;

export const GroupPatch = Schema.Struct({
  groupType: Schema.optional(Schema.String),
  capacity: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(0))),
  active: Schema.optional(Schema.Boolean),
});
export type GroupPatch = typeof GroupPatch.Type;

export const GroupPatchBatch = batch(GroupPatch);
export type GroupPatchBatch = typeof GroupPatchBatch.Type;

export const GroupUpdate = Schema.Struct({
  groupNumber: Schema.Int.check(Schema.isGreaterThanOrEqualTo(1)),
  groupType: Schema.optional(Schema.String),
  capacity: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(0))),
  active: Schema.optional(Schema.Boolean),
});
export type GroupUpdate = typeof GroupUpdate.Type;
export const GroupUpdateBatch = batch(GroupUpdate);
export type GroupUpdateBatch = typeof GroupUpdateBatch.Type;

export const OfferingUpdate = Schema.Struct({
  id: Schema.Number,
  credits: Schema.optional(Schema.Number),
  weeklyHours: Schema.optional(Schema.Number),
  courseType: Schema.optional(Schema.NullOr(Schema.String)),
  active: Schema.optional(Schema.Boolean),
});
export type OfferingUpdate = typeof OfferingUpdate.Type;
export const OfferingUpdateBatch = batch(OfferingUpdate);
export type OfferingUpdateBatch = typeof OfferingUpdateBatch.Type;

export const GroupCreateBatch = batch(GroupCreate);
export type GroupCreateBatch = typeof GroupCreateBatch.Type;

export const OfferingQuery = Schema.Struct({
  universityId: Schema.NumberFromString,
  course: Schema.optional(Schema.String),
  campus: Schema.optional(Schema.String),
  unit: Schema.optional(Schema.String),
  year: Schema.optional(Schema.NumberFromString),
  modality: Schema.optional(Schema.String),
  period: Schema.optional(Schema.NumberFromString),
  limit: Schema.optional(Schema.NumberFromString),
  offset: Schema.optional(Schema.NumberFromString),
  include: Schema.optional(Schema.Literals(["groups"])),
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
});
export type OfferingQuery = typeof OfferingQuery.Type;

/** Slug-scoped offerings list: the university comes from the path slug. */
export const SlugOfferingQuery = Schema.Struct({
  course: Schema.optional(Schema.String),
  campus: Schema.optional(Schema.String),
  unit: Schema.optional(Schema.String),
  year: Schema.optional(Schema.NumberFromString),
  modality: Schema.optional(Schema.String),
  period: Schema.optional(Schema.NumberFromString),
  limit: Schema.optional(Schema.NumberFromString),
  offset: Schema.optional(Schema.NumberFromString),
  include: Schema.optional(Schema.Literals(["groups"])),
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
});
export type SlugOfferingQuery = typeof SlugOfferingQuery.Type;

export const MeetingResponse = Schema.Struct({
  id: Schema.Number,
  weekday: Schema.Number,
  startsAt: Schema.String,
  endsAt: Schema.String,
  classroom: Schema.NullOr(Schema.String),
  roomId: Schema.NullOr(Schema.Number),
  active: Schema.optional(Schema.Boolean),
});
export type MeetingResponse = typeof MeetingResponse.Type;

export const GroupResponse = Schema.Struct({
  id: Schema.Number,
  offeringId: Schema.Number,
  groupNumber: Schema.Number,
  groupType: Schema.String,
  capacity: Schema.Number,
  active: Schema.Boolean,
  professors: Schema.Array(ProfessorResponse),
  meetings: Schema.Array(MeetingResponse),
});
export type GroupResponse = typeof GroupResponse.Type;

export const OfferingResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  courseId: Schema.Number,
  courseCode: Schema.String,
  courseName: Schema.String,
  campusId: Schema.Number,
  campusCode: Schema.String,
  campusName: Schema.String,
  academicUnitId: Schema.Number,
  academicUnitCode: Schema.String,
  academicUnitName: Schema.String,
  termId: Schema.Number,
  term: TermSummary,
  year: Schema.Number,
  modality: Schema.String,
  period: Schema.Number,
  credits: Schema.Number,
  weeklyHours: Schema.Number,
  courseType: Schema.NullOr(Schema.String),
  active: Schema.Boolean,
  groups: Schema.optional(Schema.Array(GroupResponse)),
});
export type OfferingResponse = typeof OfferingResponse.Type;

// ---------------------------------------------------------------------------
// Academic modalities (per-university catalog)
// ---------------------------------------------------------------------------

export const ModalityResponse = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  periodsPerYear: Schema.Number,
  active: Schema.Boolean,
});
export type ModalityResponse = typeof ModalityResponse.Type;
export const ModalityCreateItem = Schema.Struct({
  code: Schema.String,
  name: Schema.String,
  periodsPerYear: Schema.Int.check(Schema.isGreaterThanOrEqualTo(1)),
});
export type ModalityCreateItem = typeof ModalityCreateItem.Type;
export const ModalityCreate = ModalityCreateItem;
export const ModalityCreateBatch = batch(ModalityCreateItem);
export type ModalityCreateBatch = typeof ModalityCreateBatch.Type;
export const ModalityUpdateItem = Schema.Struct({
  code: Schema.String,
  name: Schema.optional(Schema.String),
  periodsPerYear: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(1))),
  active: Schema.optional(Schema.Boolean),
});
export type ModalityUpdateItem = typeof ModalityUpdateItem.Type;
export const ModalityUpdate = ModalityUpdateItem;
export const ModalityUpdateBatch = batch(ModalityUpdateItem);
export type ModalityUpdateBatch = typeof ModalityUpdateBatch.Type;
export const ModalityPatch = Schema.Struct({
  name: Schema.optional(Schema.String),
  periodsPerYear: Schema.optional(Schema.Int.check(Schema.isGreaterThanOrEqualTo(1))),
  active: Schema.optional(Schema.Boolean),
});
export type ModalityPatch = typeof ModalityPatch.Type;
export const ModalityPatchBatch = batch(ModalityPatch);
export type ModalityPatchBatch = typeof ModalityPatchBatch.Type;

// ---------------------------------------------------------------------------
// API keys
// ---------------------------------------------------------------------------

export const ApiKeyListQuery = Schema.Struct({
  userId: Schema.optional(Schema.String),
  search: Schema.optional(Schema.String),
  page: Schema.optional(Schema.NumberFromString),
});
export type ApiKeyListQuery = typeof ApiKeyListQuery.Type;

export const ApiKeyItem = Schema.Struct({
  id: Schema.String,
  userId: Schema.String,
  userName: Schema.NullOr(Schema.String),
  userEmail: Schema.NullOr(Schema.String),
  name: Schema.NullOr(Schema.String),
  start: Schema.NullOr(Schema.String),
  enabled: Schema.Boolean,
  permissions: Schema.NullOr(Schema.Unknown),
  expiresAt: Schema.NullOr(Schema.String),
  createdAt: Schema.String,
  lastRequest: Schema.NullOr(Schema.String),
  requestCount: Schema.Number,
});
export type ApiKeyItem = typeof ApiKeyItem.Type;

export const ApiKeyListResponse = Schema.Struct({
  items: Schema.Array(ApiKeyItem),
  total: Schema.Number,
  page: Schema.Number,
  pageSize: Schema.Number,
});
export type ApiKeyListResponse = typeof ApiKeyListResponse.Type;

export const CreateApiKeyPayload = Schema.Struct({
  name: Schema.String,
  expiresIn: Schema.optional(Schema.Number),
  permissions: Schema.optional(Schema.Record(Schema.String, Schema.Array(Schema.String))),
});
export type CreateApiKeyPayload = typeof CreateApiKeyPayload.Type;

export const CreateApiKeyResponse = Schema.Struct({
  id: Schema.String,
  key: Schema.String,
  name: Schema.NullOr(Schema.String),
  userId: Schema.String,
  expiresAt: Schema.NullOr(Schema.String),
  permissions: Schema.NullOr(Schema.Unknown),
});
export type CreateApiKeyResponse = typeof CreateApiKeyResponse.Type;

export const UpdateApiKeyPayload = Schema.Struct({
  name: Schema.optional(Schema.String),
  enabled: Schema.optional(Schema.Boolean),
  permissions: Schema.optional(
    Schema.NullOr(Schema.Record(Schema.String, Schema.Array(Schema.String))),
  ),
});
export type UpdateApiKeyPayload = typeof UpdateApiKeyPayload.Type;

export const ApiKeyIdParams = Schema.Struct({
  id: Schema.String,
});
export type ApiKeyIdParams = typeof ApiKeyIdParams.Type;

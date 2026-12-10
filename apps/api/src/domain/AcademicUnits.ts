import { Schema } from "effect";

export const AcademicUnitCampus = Schema.Struct({
  id: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  active: Schema.Boolean,
});
export type AcademicUnitCampus = typeof AcademicUnitCampus.Type;

export const AcademicUnit = Schema.Struct({
  id: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  university_id: Schema.optional(Schema.Number),
  active: Schema.optional(Schema.Boolean),
  campuses: Schema.optional(Schema.Array(AcademicUnitCampus)),
});
export type AcademicUnit = typeof AcademicUnit.Type;

export class AcademicUnitsQuery extends Schema.Class<AcademicUnitsQuery>("AcademicUnitsQuery")({
  universityId: Schema.optional(Schema.NumberFromString),
  campusId: Schema.optional(Schema.NumberFromString),
  withProfessors: Schema.optional(Schema.Literals(["true", "false"])),
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
  include: Schema.optional(Schema.Literals(["campuses"])),
}) {}

import { Schema } from "effect";

export const Campus = Schema.Struct({
  id: Schema.Number,
  university_id: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  main: Schema.optional(Schema.Boolean),
  active: Schema.optional(Schema.Boolean),
});
export type Campus = typeof Campus.Type;

export class CampusesQuery extends Schema.Class<CampusesQuery>("CampusesQuery")({
  universityId: Schema.optional(Schema.NumberFromString),
  all: Schema.optional(Schema.Literals(["true", "false"])),
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
}) {}

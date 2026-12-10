import { Schema } from "effect";

export const University = Schema.Struct({
  id: Schema.Number,
  name: Schema.String,
  short_name: Schema.String,
  slug: Schema.String,
  isActive: Schema.Boolean,
});
export type University = typeof University.Type;

export const UniversityIdentityConfig = Schema.Struct({
  studentIdLabel: Schema.NullOr(Schema.String),
  studentIdPattern: Schema.NullOr(Schema.String),
  studentIdExample: Schema.NullOr(Schema.String),
  studentIdConfirmed: Schema.Boolean,
  entryYearMode: Schema.String,
  requireInstitutionalEmail: Schema.Boolean,
});
export type UniversityIdentityConfig = typeof UniversityIdentityConfig.Type;

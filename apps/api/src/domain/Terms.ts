import { Schema } from "effect";

export const TermSummary = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  year: Schema.Number,
  modality: Schema.String,
  modalityName: Schema.String,
  periodsPerYear: Schema.Number,
  period: Schema.Number,
});
export type TermSummary = typeof TermSummary.Type;

export const AcademicTerm = Schema.Struct({
  ...TermSummary.fields,
  active: Schema.Boolean,
});
export type AcademicTerm = typeof AcademicTerm.Type;

export class SuggestedTermQuery extends Schema.Class<SuggestedTermQuery>("SuggestedTermQuery")({
  studyPlanId: Schema.optional(Schema.NumberFromString),
  universityId: Schema.optional(Schema.NumberFromString),
}) {}

export class ActiveTermsQuery extends Schema.Class<ActiveTermsQuery>("ActiveTermsQuery")({
  universityId: Schema.NumberFromString,
}) {}

export class TermsQuery extends Schema.Class<TermsQuery>("TermsQuery")({
  universityId: Schema.NumberFromString,
  campusId: Schema.optional(Schema.NumberFromString),
  studyPlanId: Schema.optional(Schema.NumberFromString),
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
}) {}

export const TermPayload = Schema.Struct({
  year: Schema.Number,
  modality: Schema.String,
  period: Schema.Number,
});
export type TermPayload = typeof TermPayload.Type;

export const TermPayloadBatch = Schema.Union([TermPayload, Schema.Array(TermPayload)]);
export type TermPayloadBatch = typeof TermPayloadBatch.Type;

export const TermPatch = Schema.Struct({
  active: Schema.optional(Schema.Boolean),
});
export type TermPatch = typeof TermPatch.Type;

export const TermUpdate = Schema.Struct({
  year: Schema.Number,
  modality: Schema.String,
  period: Schema.Number,
  active: Schema.optional(Schema.Boolean),
});
export type TermUpdate = typeof TermUpdate.Type;
export const TermUpdateBatch = Schema.Union([TermUpdate, Schema.Array(TermUpdate)]);
export type TermUpdateBatch = typeof TermUpdateBatch.Type;

export const TermPathParams = Schema.Struct({
  shortName: Schema.String,
  year: Schema.NumberFromString,
  modality: Schema.String,
  period: Schema.NumberFromString,
});
export type TermPathParams = typeof TermPathParams.Type;

export const AcademicTermEvent = Schema.Struct({
  id: Schema.Number,
  termId: Schema.Number,
  type: Schema.String,
  name: Schema.String,
  startsOn: Schema.String,
  endsOn: Schema.String,
  active: Schema.Boolean,
});
export type AcademicTermEvent = typeof AcademicTermEvent.Type;

export const TermEventPayload = Schema.Struct({
  type: Schema.String,
  name: Schema.String,
  startsOn: Schema.String,
  endsOn: Schema.String,
});
export type TermEventPayload = typeof TermEventPayload.Type;

export const TermEventPayloadBatch = Schema.Union([
  TermEventPayload,
  Schema.Array(TermEventPayload),
]);
export type TermEventPayloadBatch = typeof TermEventPayloadBatch.Type;

export const TermEventPatch = Schema.Struct({
  type: Schema.optional(Schema.String),
  name: Schema.optional(Schema.String),
  startsOn: Schema.optional(Schema.String),
  endsOn: Schema.optional(Schema.String),
  active: Schema.optional(Schema.Boolean),
});
export type TermEventPatch = typeof TermEventPatch.Type;

export const TermEventUpdate = Schema.Struct({
  eventId: Schema.Number,
  type: Schema.optional(Schema.String),
  name: Schema.optional(Schema.String),
  startsOn: Schema.optional(Schema.String),
  endsOn: Schema.optional(Schema.String),
});
export type TermEventUpdate = typeof TermEventUpdate.Type;
export const TermEventUpdateBatch = Schema.Union([TermEventUpdate, Schema.Array(TermEventUpdate)]);
export type TermEventUpdateBatch = typeof TermEventUpdateBatch.Type;

export const TermEventPathParams = Schema.Struct({
  shortName: Schema.String,
  year: Schema.NumberFromString,
  modality: Schema.String,
  period: Schema.NumberFromString,
  eventId: Schema.NumberFromString,
});
export type TermEventPathParams = typeof TermEventPathParams.Type;

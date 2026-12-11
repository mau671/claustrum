import { Schema } from "effect";

import { TermSummary } from "./Terms";

export const ProfessorSortBy = Schema.Literals([
  "reviews",
  "score",
  "ease",
  "quality",
  "clarity",
  "name",
  "date",
]);
export type ProfessorSortBy = typeof ProfessorSortBy.Type;

export class SearchProfessorsQuery extends Schema.Class<SearchProfessorsQuery>(
  "SearchProfessorsQuery",
)({
  universityId: Schema.optional(Schema.NumberFromString),
  query: Schema.optional(Schema.String),
  search: Schema.optional(Schema.String),
  minAverageScore: Schema.optional(Schema.NumberFromString),
  minReviewCount: Schema.optional(Schema.NumberFromString),
  academicUnitId: Schema.optional(Schema.NumberFromString),
  onlyWithApprovedReviews: Schema.optional(
    Schema.Union([Schema.Boolean, Schema.Literals(["true", "false"])]),
  ),
  sortBy: Schema.optional(ProfessorSortBy),
  sortDesc: Schema.optional(Schema.Union([Schema.Boolean, Schema.Literals(["true", "false"])])),
  limit: Schema.optional(Schema.NumberFromString),
  offset: Schema.optional(Schema.NumberFromString),
  ids: Schema.optional(
    Schema.Union([Schema.Array(Schema.String).check(Schema.isMaxLength(500)), Schema.String]),
  ),
}) {}

export const ProfessorSearchResult = Schema.Struct({
  professor_id: Schema.String,
  universityId: Schema.Number,
  universitySlug: Schema.String,
  university_id: Schema.Number,
  university_slug: Schema.String,
  professor_name: Schema.String,
  approved_review_count: Schema.Number,
  average_overall_score: Schema.NullOr(Schema.Number),
  average_ease_score: Schema.NullOr(Schema.Number),
  average_quality_score: Schema.NullOr(Schema.Number),
  average_clarity_score: Schema.NullOr(Schema.Number),
  courses_reviewed_count: Schema.Number,
  last_approved_review_at: Schema.NullOr(Schema.String),
  search_rank: Schema.NullOr(Schema.Number),
  academic_unit: Schema.NullOr(Schema.String),
  total_count: Schema.Number,
});
export type ProfessorSearchResult = typeof ProfessorSearchResult.Type;

export class ProfessorIdParam extends Schema.Class<ProfessorIdParam>("ProfessorIdParam")({
  id: Schema.String,
}) {}

export const ProfessorDetail = Schema.Struct({
  id: Schema.Number,
  universityId: Schema.Number,
  universitySlug: Schema.String,
  universityName: Schema.String,
  universityShortName: Schema.String,
  universityUrl: Schema.NullOr(Schema.String),
  university_id: Schema.Number,
  university_slug: Schema.String,
  university_name: Schema.String,
  university_short_name: Schema.String,
  university_url: Schema.NullOr(Schema.String),
  full_name: Schema.String,
  academic_unit: Schema.optional(Schema.NullOr(Schema.String)),
  has_teaching_history: Schema.optional(Schema.Boolean),
  hasTeachingHistory: Schema.optional(Schema.Boolean),
});
export type ProfessorDetail = typeof ProfessorDetail.Type;

export const ProfessorCommunitySummary = Schema.Struct({
  summary: Schema.String,
  reviews_analyzed_count: Schema.Number,
  updated_at: Schema.String,
});
export type ProfessorCommunitySummary = typeof ProfessorCommunitySummary.Type;

export const ProfessorReviewSummary = Schema.Struct({
  professor_id: Schema.String,
  universityId: Schema.optional(Schema.Number),
  universitySlug: Schema.optional(Schema.String),
  university_id: Schema.optional(Schema.Number),
  approved_review_count: Schema.Number,
  average_overall_score: Schema.NullOr(Schema.Number),
  average_ease_score: Schema.NullOr(Schema.Number),
  average_quality_score: Schema.NullOr(Schema.Number),
  average_clarity_score: Schema.NullOr(Schema.Number),
  average_fairness_score: Schema.NullOr(Schema.Number),
  would_take_again_percentage: Schema.NullOr(Schema.Number),
  tag_counts: Schema.Unknown,
  community_summary: Schema.NullOr(ProfessorCommunitySummary),
});
export type ProfessorReviewSummary = typeof ProfessorReviewSummary.Type;

export const ProfessorCourse = Schema.Struct({
  id: Schema.Number,
  code: Schema.String,
  name: Schema.String,
});
export type ProfessorCourse = typeof ProfessorCourse.Type;

export const ProfessorTerm = Schema.Struct({
  ...TermSummary.fields,
  active: Schema.Boolean,
});
export type ProfessorTerm = typeof ProfessorTerm.Type;

export const ProfessorHistoryCourse = Schema.Struct({
  id: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  groups: Schema.Array(Schema.Number),
});
export type ProfessorHistoryCourse = typeof ProfessorHistoryCourse.Type;

export const ProfessorHistoryTerm = Schema.Struct({
  term: TermSummary,
  courses: Schema.Array(ProfessorHistoryCourse),
});
export type ProfessorHistoryTerm = typeof ProfessorHistoryTerm.Type;

export class ProfessorNotFound extends Schema.TaggedError<ProfessorNotFound>()(
  "ProfessorNotFound",
  { error: Schema.String },
  { httpApiStatus: 404 },
) {}

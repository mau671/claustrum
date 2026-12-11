import * as Schema from "effect/Schema";

/**
 * Student id (carnet) as declared by the user. The format is per-university
 * (`university_identity_config.student_id_pattern`); the schema only enforces
 * the generic bound here and handlers validate against the destination
 * university's config (NULL pattern = generic 1-20 chars).
 */
const Carnet = Schema.String.pipe(Schema.check(Schema.isPattern(/^\S{1,20}$/)));

export const UserAffiliation = Schema.Struct({
  universityId: Schema.Number,
  universitySlug: Schema.String,
  carnet: Schema.NullOr(Schema.String),
  main: Schema.Boolean,
});
export type UserAffiliation = typeof UserAffiliation.Type;

export class UnauthorizedError extends Schema.TaggedError<UnauthorizedError>()(
  "UnauthorizedError",
  {
    error: Schema.String,
  },
  { httpApiStatus: 401 },
) {}

export class ForbiddenError extends Schema.TaggedError<ForbiddenError>()(
  "ForbiddenError",
  {
    error: Schema.String,
    reason: Schema.optional(Schema.NullOr(Schema.String)),
  },
  { httpApiStatus: 403 },
) {}

export class NotFoundError extends Schema.TaggedError<NotFoundError>()(
  "NotFoundError",
  {
    error: Schema.String,
  },
  { httpApiStatus: 404 },
) {}

export class BadRequestError extends Schema.TaggedError<BadRequestError>()(
  "BadRequestError",
  {
    error: Schema.String,
    details: Schema.optional(Schema.Unknown),
  },
  { httpApiStatus: 400 },
) {}

export class InternalServerError extends Schema.TaggedError<InternalServerError>()(
  "InternalServerError",
  {
    error: Schema.String,
  },
  { httpApiStatus: 500 },
) {}

export { type AuthUser, CurrentUser, checkAuth, checkRole } from "./Auth";

export const UserRole = Schema.Literals(["admin", "moderator", "user", "sync"]);
export type UserRole = typeof UserRole.Type;

export const SuccessResponse = Schema.Struct({
  success: Schema.Boolean,
});
export type SuccessResponse = typeof SuccessResponse.Type;

export const UpdateStudyPlanPayload = Schema.Struct({
  universityId: Schema.optional(Schema.Number),
  studyPlanId: Schema.optional(Schema.Number),
  campusId: Schema.optional(Schema.Number),
  entryYear: Schema.optional(Schema.NullOr(Schema.Number)),
  carnet: Schema.optional(Schema.NullOr(Carnet)),
});
export type UpdateStudyPlanPayload = typeof UpdateStudyPlanPayload.Type;

export const SubmitOnboardingPayload = Schema.Struct({
  universityId: Schema.Number,
  campusId: Schema.Number,
  academicUnitId: Schema.Number,
  studyPlanId: Schema.Number,
  entryYear: Schema.optional(Schema.NullOr(Schema.Number)),
  carnet: Schema.optional(Schema.NullOr(Carnet)),
});
export type SubmitOnboardingPayload = typeof SubmitOnboardingPayload.Type;

export const UserSortBy = Schema.Literals([
  "name",
  "email",
  "role",
  "banned",
  "createdAt",
  "updatedAt",
]);
export type UserSortBy = typeof UserSortBy.Type;

export const ListUsersQuery = Schema.Struct({
  limit: Schema.optional(Schema.NumberFromString),
  offset: Schema.optional(Schema.NumberFromString),
  search: Schema.optional(Schema.String),
  role: Schema.optional(UserRole),
  banned: Schema.optional(Schema.Literals(["true", "false"])),
  sortBy: Schema.optional(UserSortBy),
  sortDesc: Schema.optional(Schema.Union([Schema.Boolean, Schema.Literals(["true", "false"])])),
});
export type ListUsersQuery = typeof ListUsersQuery.Type;

export const UserAdminItem = Schema.Struct({
  id: Schema.String,
  name: Schema.String,
  email: Schema.String,
  emailVerified: Schema.Boolean,
  image: Schema.NullOr(Schema.String),
  role: Schema.NullOr(Schema.String),
  banned: Schema.NullOr(Schema.Boolean),
  banReason: Schema.NullOr(Schema.String),
  banExpires: Schema.NullOr(Schema.String),
  createdAt: Schema.String,
  updatedAt: Schema.String,
});
export type UserAdminItem = typeof UserAdminItem.Type;

export const ListUsersResponse = Schema.Struct({
  users: Schema.Array(UserAdminItem),
  total: Schema.Number,
});
export type ListUsersResponse = typeof ListUsersResponse.Type;

export const UpdateRolePayload = Schema.Struct({
  role: UserRole,
});
export type UpdateRolePayload = typeof UpdateRolePayload.Type;

export const BanUserPayload = Schema.Struct({
  reason: Schema.optional(Schema.String),
  expiresInSeconds: Schema.optional(Schema.Number),
});
export type BanUserPayload = typeof BanUserPayload.Type;

export const UpdateVerificationPayload = Schema.Struct({
  verified: Schema.Boolean,
});
export type UpdateVerificationPayload = typeof UpdateVerificationPayload.Type;

export const UpdateUserAcademicProfilePayload = Schema.Struct({
  carnet: Schema.optional(Schema.NullOr(Carnet)),
  universityId: Schema.optional(Schema.Number),
  campusId: Schema.optional(Schema.Number),
  studyPlanId: Schema.optional(Schema.Number),
  entryYear: Schema.optional(Schema.Number),
});
export type UpdateUserAcademicProfilePayload = typeof UpdateUserAcademicProfilePayload.Type;

export const UserAcademicProfile = Schema.Struct({
  user_id: Schema.String,
  carnet: Schema.NullOr(Schema.String),
  default_university_id: Schema.NullOr(Schema.Number),
  defaultUniversityId: Schema.NullOr(Schema.Number),
  affiliations: Schema.Array(UserAffiliation),
  university_id: Schema.NullOr(Schema.Number),
  university_name: Schema.NullOr(Schema.String),
  campus_id: Schema.NullOr(Schema.Number),
  campus_name: Schema.NullOr(Schema.String),
  academic_unit_id: Schema.NullOr(Schema.Number),
  academic_unit_name: Schema.NullOr(Schema.String),
  study_plan_id: Schema.NullOr(Schema.Number),
  study_plan_name: Schema.NullOr(Schema.String),
  user_study_plan_id: Schema.NullOr(Schema.Number),
  entry_year: Schema.NullOr(Schema.Number),
  term_id: Schema.NullOr(Schema.Number),
  onboarding_completed_at: Schema.NullOr(Schema.String),
  onboarding_dismissed_at: Schema.NullOr(Schema.String),
});
export type UserAcademicProfile = typeof UserAcademicProfile.Type;

export const SendNotificationPayload = Schema.Struct({
  title: Schema.String.check(Schema.isMinLength(1), Schema.isMaxLength(200)),
  message: Schema.String.check(Schema.isMinLength(1), Schema.isMaxLength(1000)),
  link: Schema.optional(Schema.String),
});
export type SendNotificationPayload = typeof SendNotificationPayload.Type;

export const UserProfileResponse = Schema.Struct({
  id: Schema.String,
  email: Schema.String,
  name: Schema.String,
  role: Schema.String,
  banned: Schema.Boolean,
  session: Schema.NullOr(Schema.Unknown),
  user: Schema.Unknown,
  onboardingStatus: Schema.NullOr(Schema.Unknown),
  profileContext: Schema.NullOr(Schema.Unknown),
  userStudyPlanId: Schema.optional(Schema.Number),
  studyPlanId: Schema.optional(Schema.Number),
  campusId: Schema.optional(Schema.Number),
  entryYear: Schema.optional(Schema.Number),
  studyPlanName: Schema.optional(Schema.NullOr(Schema.String)),
  campusName: Schema.optional(Schema.NullOr(Schema.String)),
  universityId: Schema.optional(Schema.NullOr(Schema.Number)),
  defaultUniversityId: Schema.optional(Schema.NullOr(Schema.Number)),
  default_university_id: Schema.optional(Schema.NullOr(Schema.Number)),
  affiliations: Schema.optional(Schema.Array(UserAffiliation)),
  departmentId: Schema.optional(Schema.NullOr(Schema.Number)),
  academicUnitId: Schema.optional(Schema.NullOr(Schema.Number)),
  termId: Schema.optional(Schema.NullOr(Schema.Number)),
  carnet: Schema.optional(Schema.NullOr(Schema.String)),
  user_study_plan_id: Schema.optional(Schema.Number),
  study_plan_id: Schema.optional(Schema.Number),
  campus_id: Schema.optional(Schema.Number),
  entry_year: Schema.optional(Schema.Number),
  study_plan_name: Schema.optional(Schema.NullOr(Schema.String)),
  campus_name: Schema.optional(Schema.NullOr(Schema.String)),
  academic_unit_id: Schema.optional(Schema.NullOr(Schema.Number)),
  term_id: Schema.optional(Schema.NullOr(Schema.Number)),
});
export type UserProfileResponse = typeof UserProfileResponse.Type;

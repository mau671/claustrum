import { Schema } from "effect";
import { HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import { ForbiddenError, UnauthorizedError } from "../domain/Users";
import {
  GroupCreateBatch,
  GroupParams,
  GroupPatchBatch,
  GroupResponse,
  GroupUpdateBatch,
  IncludeInactiveQuery,
  MeetingCreateBatch,
  MeetingResponse,
  OfferingCreateBatch,
  OfferingIdParams,
  OfferingPatchBatch,
  OfferingQuery,
  OfferingResponse,
  OfferingUpdateBatch,
  ProfessorCreateBatch,
  ProfessorResponse,
  SlugOfferingQuery,
  UniversitySlugParams,
  WriteErrors,
} from "../domain/Writes";

const errors = [UnauthorizedError, ForbiddenError, ...WriteErrors] as const;

const oneOrMany = <S extends Schema.Top>(schema: S) => Schema.Union([schema, Schema.Array(schema)]);

export class OfferingsApiGroup extends HttpApiGroup.make("offerings").add(
  HttpApiEndpoint.get("list", "/offerings", {
    query: OfferingQuery,
    success: Schema.Array(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.get("listByUniversity", "/universities/:shortName/offerings", {
    params: UniversitySlugParams,
    query: SlugOfferingQuery,
    success: Schema.Array(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("create", "/universities/:shortName/offerings", {
    params: UniversitySlugParams,
    payload: OfferingCreateBatch,
    success: oneOrMany(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateOfferings", "/universities/:shortName/offerings", {
    params: UniversitySlugParams,
    payload: OfferingUpdateBatch,
    success: oneOrMany(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("update", "/universities/:shortName/offerings/:id", {
    params: OfferingIdParams,
    payload: OfferingPatchBatch,
    success: oneOrMany(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("remove", "/universities/:shortName/offerings/:id", {
    params: OfferingIdParams,
    error: errors,
  }),

  HttpApiEndpoint.get("listGroups", "/universities/:shortName/offerings/:id/groups", {
    params: OfferingIdParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createGroup", "/universities/:shortName/offerings/:id/groups", {
    params: OfferingIdParams,
    payload: GroupCreateBatch,
    success: oneOrMany(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateGroups", "/universities/:shortName/offerings/:id/groups", {
    params: OfferingIdParams,
    payload: GroupUpdateBatch,
    success: oneOrMany(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch(
    "updateGroup",
    "/universities/:shortName/offerings/:id/groups/:groupNumber",
    {
      params: GroupParams,
      payload: GroupPatchBatch,
      success: oneOrMany(GroupResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "deleteGroup",
    "/universities/:shortName/offerings/:id/groups/:groupNumber",
    {
      params: GroupParams,
      error: errors,
    },
  ),

  HttpApiEndpoint.get(
    "listGroupProfessors",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/professors",
    {
      params: GroupParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(ProfessorResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.post(
    "addGroupProfessors",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/professors",
    {
      params: GroupParams,
      payload: ProfessorCreateBatch,
      success: Schema.Array(ProfessorResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replaceGroupProfessors",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/professors",
    {
      params: GroupParams,
      payload: ProfessorCreateBatch,
      success: Schema.Array(ProfessorResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "removeGroupProfessors",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/professors",
    {
      params: GroupParams,
      payload: ProfessorCreateBatch,
      success: Schema.Array(ProfessorResponse),
      error: errors,
    },
  ),

  HttpApiEndpoint.get(
    "listGroupMeetings",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/meetings",
    {
      params: GroupParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(MeetingResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.post(
    "addGroupMeetings",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/meetings",
    {
      params: GroupParams,
      payload: MeetingCreateBatch,
      success: Schema.Array(MeetingResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replaceGroupMeetings",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/meetings",
    {
      params: GroupParams,
      payload: MeetingCreateBatch,
      success: Schema.Array(MeetingResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "removeGroupMeetings",
    "/universities/:shortName/offerings/:id/groups/:groupNumber/meetings",
    {
      params: GroupParams,
      payload: MeetingCreateBatch,
      success: Schema.Array(MeetingResponse),
      error: errors,
    },
  ),
) {}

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
  HttpApiEndpoint.post("create", "/offerings", {
    payload: OfferingCreateBatch,
    success: oneOrMany(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateOfferings", "/offerings", {
    payload: OfferingUpdateBatch,
    success: oneOrMany(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("update", "/offerings/:id", {
    params: OfferingIdParams,
    payload: OfferingPatchBatch,
    success: oneOrMany(OfferingResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("remove", "/offerings/:id", {
    params: OfferingIdParams,
    error: errors,
  }),

  HttpApiEndpoint.get("listGroups", "/offerings/:id/groups", {
    params: OfferingIdParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createGroup", "/offerings/:id/groups", {
    params: OfferingIdParams,
    payload: GroupCreateBatch,
    success: oneOrMany(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateGroups", "/offerings/:id/groups", {
    params: OfferingIdParams,
    payload: GroupUpdateBatch,
    success: oneOrMany(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateGroup", "/offerings/:id/groups/:groupCode", {
    params: GroupParams,
    payload: GroupPatchBatch,
    success: oneOrMany(GroupResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteGroup", "/offerings/:id/groups/:groupCode", {
    params: GroupParams,
    error: errors,
  }),

  HttpApiEndpoint.get("listGroupProfessors", "/offerings/:id/groups/:groupCode/professors", {
    params: GroupParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("addGroupProfessors", "/offerings/:id/groups/:groupCode/professors", {
    params: GroupParams,
    payload: ProfessorCreateBatch,
    success: Schema.Array(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.put("replaceGroupProfessors", "/offerings/:id/groups/:groupCode/professors", {
    params: GroupParams,
    payload: ProfessorCreateBatch,
    success: Schema.Array(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("removeGroupProfessors", "/offerings/:id/groups/:groupCode/professors", {
    params: GroupParams,
    payload: ProfessorCreateBatch,
    success: Schema.Array(ProfessorResponse),
    error: errors,
  }),

  HttpApiEndpoint.get("listGroupMeetings", "/offerings/:id/groups/:groupCode/meetings", {
    params: GroupParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(MeetingResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("addGroupMeetings", "/offerings/:id/groups/:groupCode/meetings", {
    params: GroupParams,
    payload: MeetingCreateBatch,
    success: Schema.Array(MeetingResponse),
    error: errors,
  }),
  HttpApiEndpoint.put("replaceGroupMeetings", "/offerings/:id/groups/:groupCode/meetings", {
    params: GroupParams,
    payload: MeetingCreateBatch,
    success: Schema.Array(MeetingResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("removeGroupMeetings", "/offerings/:id/groups/:groupCode/meetings", {
    params: GroupParams,
    payload: MeetingCreateBatch,
    success: Schema.Array(MeetingResponse),
    error: errors,
  }),
) {}

import { HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import { ForbiddenError, UnauthorizedError } from "../domain/Users";
import {
  ApiKeyIdParams,
  ApiKeyItem,
  ApiKeyListQuery,
  ApiKeyListResponse,
  CreateApiKeyPayload,
  CreateApiKeyResponse,
  UpdateApiKeyPayload,
  WriteErrors,
} from "../domain/Writes";

const errors = [UnauthorizedError, ForbiddenError, ...WriteErrors] as const;

export class ApiKeysApiGroup extends HttpApiGroup.make("apiKeys").add(
  HttpApiEndpoint.get("list", "/apiKeys", {
    query: ApiKeyListQuery,
    success: ApiKeyListResponse,
    error: errors,
  }),
  HttpApiEndpoint.post("create", "/apiKeys", {
    payload: CreateApiKeyPayload,
    success: CreateApiKeyResponse,
    error: errors,
  }),
  HttpApiEndpoint.patch("update", "/apiKeys/:id", {
    params: ApiKeyIdParams,
    payload: UpdateApiKeyPayload,
    success: ApiKeyItem,
    error: errors,
  }),
  HttpApiEndpoint.delete("revoke", "/apiKeys/:id", {
    params: ApiKeyIdParams,
    error: errors,
  }),
) {}

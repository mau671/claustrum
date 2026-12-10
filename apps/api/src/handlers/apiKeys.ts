import { Effect } from "effect";
import { HttpApiBuilder } from "effect/http-api";

import type {
  ApiKeyItem,
  ApiKeyListResponse,
  CreateApiKeyPayload,
  CreateApiKeyResponse,
  UpdateApiKeyPayload,
} from "../domain/Writes";
import type { Env } from "../types";

import { ClaustrumApi } from "../api/index";
import { requireAdminSession } from "../domain/Auth";
import { ApiEnv } from "../domain/Reviews";
import { WriteNotFoundError, WriteServerError, WriteValidationError } from "../domain/Writes";
import { getAuth, getDbPool } from "../lib/db";
import { Database, type SqlClient } from "../services/Database";
import { mapReadErrors, mapTransaction } from "./writeSupport";

interface ApiKeyRow {
  id: string;
  reference_id: string;
  user_name: string | null;
  user_email: string | null;
  name: string | null;
  start: string | null;
  enabled: boolean;
  permissions: unknown;
  metadata: unknown;
  expires_at: Date | string | null;
  created_at: Date | string;
  last_request: Date | string | null;
  request_count: number | string;
}

const DEFAULT_SYNC_PERMISSIONS: Record<string, string[]> = {
  catalog: ["write", "read:inactive"],
  offering: ["write", "read:inactive"],
  reviews: ["write"],
  evaluations: ["write"],
};

const toIso = (value: Date | string | null): string | null => {
  if (value === null) return null;
  if (value instanceof Date) return value.toISOString();
  return String(value);
};

const parsePermissions = (value: unknown): unknown => {
  if (typeof value !== "string") return value ?? null;
  try {
    return JSON.parse(value) as unknown;
  } catch {
    return value;
  }
};

const parseMetadata = (value: unknown): Record<string, unknown> | null => {
  if (value === null || value === undefined) return null;
  if (typeof value === "string") {
    try {
      const parsed = JSON.parse(value) as unknown;
      return parsed !== null && typeof parsed === "object" && !Array.isArray(parsed)
        ? (parsed as Record<string, unknown>)
        : null;
    } catch {
      return null;
    }
  }
  return typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
};

const universityClaimFromMetadata = (value: unknown): string | null => {
  const metadata = parseMetadata(value);
  return metadata && typeof metadata.university === "string" ? metadata.university : null;
};

const mapApiKey = (row: ApiKeyRow): ApiKeyItem => ({
  id: row.id,
  userId: row.reference_id,
  userName: row.user_name,
  userEmail: row.user_email,
  name: row.name,
  start: row.start,
  enabled: Boolean(row.enabled),
  permissions: parsePermissions(row.permissions),
  university: universityClaimFromMetadata(row.metadata),
  expiresAt: toIso(row.expires_at),
  createdAt: toIso(row.created_at) ?? "",
  lastRequest: toIso(row.last_request),
  requestCount: Number(row.request_count),
});

const apiKeySelect = `
  SELECT k.id, k."referenceId" AS reference_id,
         u.name AS user_name, u.email AS user_email,
         k.name, k.start, k.enabled, k.permissions, k.metadata,
         k."expiresAt" AS expires_at, k."createdAt" AS created_at,
         k."lastRequest" AS last_request, k."requestCount" AS request_count
  FROM better_auth.apikey k
  LEFT JOIN better_auth."user" u ON u.id = k."referenceId"`;

const withAuth = <A>(
  env: Env,
  run: (auth: ReturnType<typeof getAuth>) => Promise<A>,
): Effect.Effect<A, WriteServerError> =>
  Effect.acquireUseRelease(
    Effect.sync(() => getDbPool(env)),
    (pool) =>
      Effect.tryPromise({
        try: () => run(getAuth(env, pool)),
        catch: (error) =>
          new WriteServerError({
            error: error instanceof Error ? error.message : String(error),
          }),
      }),
    (pool) => Effect.promise(() => pool.end()),
  );

export const apiKeysHandlers = HttpApiBuilder.group(
  ClaustrumApi,
  "apiKeys",
  Effect.fn(function* (handlers) {
    const db = yield* Database;
    const sql = db as unknown as SqlClient;
    const env = (yield* ApiEnv) as Env;

    const findApiKey = (id: string) =>
      Effect.gen(function* () {
        const rows = yield* sql.unsafe<ApiKeyRow>(`${apiKeySelect} WHERE k.id = $1`, [id]);
        return rows[0] ?? null;
      });

    return handlers
      .handle("list", ({ query }) =>
        mapReadErrors(
          Effect.gen(function* () {
            yield* requireAdminSession();

            const pageSize = 50;
            const page = Math.max(query.page ?? 1, 1);
            const offset = (page - 1) * pageSize;
            const search = query.search?.trim() || null;

            const rows = yield* sql.unsafe<ApiKeyRow>(
              `${apiKeySelect}
             WHERE ($1::text IS NULL OR k."referenceId" = $1::uuid)
               AND (
                 $2::text IS NULL
                 OR u.name ILIKE '%' || $2 || '%'
                 OR u.email ILIKE '%' || $2 || '%'
                 OR k.name ILIKE '%' || $2 || '%'
               )
             ORDER BY k."createdAt" DESC
             LIMIT $3 OFFSET $4`,
              [query.userId ?? null, search, pageSize, offset],
            );

            const countRows = yield* sql.unsafe<{ total: number | string }>(
              `SELECT COUNT(*) AS total
             FROM better_auth.apikey k
             LEFT JOIN better_auth."user" u ON u.id = k."referenceId"
             WHERE ($1::text IS NULL OR k."referenceId" = $1::uuid)
               AND (
                 $2::text IS NULL
                 OR u.name ILIKE '%' || $2 || '%'
                 OR u.email ILIKE '%' || $2 || '%'
                 OR k.name ILIKE '%' || $2 || '%'
               )`,
              [query.userId ?? null, search],
            );

            const total = countRows[0]?.total ?? 0;

            return {
              items: rows.map(mapApiKey),
              total: Number(total),
              page,
              pageSize,
            } satisfies ApiKeyListResponse;
          }),
        ),
      )
      .handle("create", ({ payload }: { payload: CreateApiKeyPayload }) =>
        Effect.gen(function* () {
          const user = yield* requireAdminSession();

          const result = yield* withAuth(env, (auth) =>
            auth.api.createApiKey({
              body: {
                userId: user.id,
                name: payload.name,
                rateLimitEnabled: true,
                rateLimitMax: 10000,
                rateLimitTimeWindow: 60000,
                ...(payload.expiresIn !== undefined ? { expiresIn: payload.expiresIn } : {}),
                permissions: (payload.permissions ?? DEFAULT_SYNC_PERMISSIONS) as Record<
                  string,
                  string[]
                >,
                ...(payload.university !== undefined
                  ? { metadata: { university: payload.university } }
                  : {}),
              },
            }),
          );

          return {
            id: String(result.id),
            key: result.key,
            name: result.name ?? null,
            userId: String(result.referenceId),
            expiresAt: toIso(result.expiresAt ?? null),
            permissions: parsePermissions(result.permissions),
            university: universityClaimFromMetadata(result.metadata) ?? payload.university ?? null,
          } satisfies CreateApiKeyResponse;
        }),
      )
      .handle(
        "update",
        ({ params, payload }: { params: { id: string }; payload: UpdateApiKeyPayload }) =>
          mapTransaction(
            Effect.gen(function* () {
              yield* requireAdminSession();
              const existing = yield* findApiKey(params.id);
              if (!existing) {
                return yield* new WriteNotFoundError({ error: "Llave de API no encontrada" });
              }
              if (
                payload.name === undefined &&
                payload.enabled === undefined &&
                payload.permissions === undefined &&
                payload.university === undefined
              ) {
                return yield* new WriteValidationError({ error: "Nada que actualizar" });
              }

              const mergedMetadata: Record<string, unknown> = Object.assign(
                {},
                parseMetadata(existing.metadata),
              );
              if (payload.university === null) {
                delete mergedMetadata.university;
              } else if (payload.university !== undefined) {
                mergedMetadata.university = payload.university;
              }

              yield* withAuth(env, (auth) =>
                auth.api.updateApiKey({
                  body: {
                    keyId: params.id,
                    userId: existing.reference_id,
                    ...(payload.name !== undefined ? { name: payload.name } : {}),
                    ...(payload.enabled !== undefined ? { enabled: payload.enabled } : {}),
                    ...(payload.university !== undefined ? { metadata: mergedMetadata } : {}),
                    ...(payload.permissions !== undefined
                      ? {
                          permissions: payload.permissions as Record<string, string[]> | null,
                        }
                      : {}),
                  },
                }),
              );

              const updated = yield* findApiKey(params.id);
              if (!updated) {
                return yield* new WriteNotFoundError({ error: "Llave de API no encontrada" });
              }
              return mapApiKey(updated);
            }),
            "/apiKeys",
          ),
      )
      .handle("revoke", ({ params }: { params: { id: string } }) =>
        mapTransaction(
          Effect.gen(function* () {
            yield* requireAdminSession();
            const existing = yield* findApiKey(params.id);
            if (!existing) return;

            yield* withAuth(env, (auth) =>
              auth.api.updateApiKey({
                body: {
                  keyId: params.id,
                  userId: existing.reference_id,
                  enabled: false,
                },
              }),
            );
          }),
          "/apiKeys",
        ),
      );
  }),
);

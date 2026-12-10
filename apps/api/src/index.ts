import { Effect, FileSystem, Layer } from "effect";
import { Etag, HttpEffect, HttpPlatform, HttpRouter } from "effect/http";
import { HttpApiBuilder, HttpApiSwagger } from "effect/http-api";
import { Client } from "pg";

import type { Env } from "./types";

import { ClaustrumApi } from "./api/index";
import { CurrentApiKey, CurrentUser, type ApiKeyPrincipal, type AuthUser } from "./domain/Auth";
import { ApiEnv } from "./domain/Reviews";
import { academicUnitsHandlers } from "./handlers/academicUnits";
import { apiKeysHandlers } from "./handlers/apiKeys";
import { campusesHandlers } from "./handlers/campuses";
import { catalogHandlers } from "./handlers/catalog";
import { coursesHandlers } from "./handlers/courses";
import { EvaluationsHandlers } from "./handlers/evaluations";
import { FeedbackHandlers } from "./handlers/feedback";
import { ModerationHandlers } from "./handlers/moderation";
import { notificationsHandlers } from "./handlers/notifications";
import { offeringsHandlers } from "./handlers/offerings";
import { ProfessorsApiHandlers } from "./handlers/professors";
import { ReportsHandlers } from "./handlers/reports";
import { ReviewsApiHandlers } from "./handlers/reviews";
import { schedulesHandlers } from "./handlers/schedules";
import { StudentsApiHandlers } from "./handlers/students";
import { studyPlansHandlers } from "./handlers/studyPlans";
import { termsHandlers } from "./handlers/terms";
import { universitiesHandlers } from "./handlers/universities";
import { UsersHandlers } from "./handlers/users";
import { getCorsHeaders } from "./lib/cors";
import { getAuth, getDbPool } from "./lib/db";
import { createDatabaseLayer } from "./services/Database";
import { makeStorageService, Storage } from "./services/Storage";

const platformLayer = HttpPlatform.layer.pipe(
  Layer.provide([Etag.layer, FileSystem.layerNoop({})]),
);

const API_KEY_CACHE_TTL_SECONDS = 60;

interface CachedApiKey {
  key: ApiKeyPrincipal;
  user: AuthUser;
}

const apiKeyCacheKey = async (key: string): Promise<string> => {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key));
  return `api-key:${Array.from(new Uint8Array(digest), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("")}`;
};

const isValidCachedApiKey = (value: unknown): value is CachedApiKey => {
  if (!value || typeof value !== "object") return false;
  const cached = value as CachedApiKey;
  if (!cached.key || typeof cached.key !== "object") return false;
  if (typeof cached.key.id !== "string" || cached.key.id === "") return false;
  if (
    cached.key.university !== undefined &&
    cached.key.university !== null &&
    typeof cached.key.university !== "string"
  ) {
    return false;
  }
  if (
    cached.key.permissions !== undefined &&
    cached.key.permissions !== null &&
    typeof cached.key.permissions !== "object"
  ) {
    return false;
  }
  if (!cached.user || typeof cached.user !== "object") return false;
  if (typeof cached.user.id !== "string" || cached.user.id === "") return false;
  if (typeof cached.user.email !== "string" || typeof cached.user.name !== "string") return false;
  if ("banned" in cached.user && typeof cached.user.banned !== "boolean") return false;
  return true;
};

const readCachedApiKey = async (env: Env, key: string): Promise<CachedApiKey | null> => {
  if (!env.API_KEY_CACHE) return null;
  try {
    const cached = await env.API_KEY_CACHE.get<CachedApiKey>(await apiKeyCacheKey(key), "json");
    return isValidCachedApiKey(cached) ? cached : null;
  } catch {
    return null;
  }
};

const isActivelyBanned = (user: {
  banned?: boolean | null;
  banExpires?: Date | string | null;
}): boolean => {
  if (!user.banned) return false;
  if (!user.banExpires) return true;
  const expiresAt =
    user.banExpires instanceof Date
      ? user.banExpires.getTime()
      : new Date(user.banExpires).getTime();
  return Number.isNaN(expiresAt) || expiresAt > Date.now();
};

const isRateLimited = (error: unknown): boolean => {
  if (!error || typeof error !== "object") return false;
  const record = error as { status?: unknown; statusCode?: unknown; code?: unknown };
  return (
    record.status === 429 ||
    record.statusCode === 429 ||
    record.status === "TOO_MANY_REQUESTS" ||
    record.code === "RATE_LIMITED"
  );
};

const writeCachedApiKey = async (env: Env, key: string, value: CachedApiKey): Promise<void> => {
  if (!env.API_KEY_CACHE) return;
  try {
    await env.API_KEY_CACHE.put(await apiKeyCacheKey(key), JSON.stringify(value), {
      expirationTtl: API_KEY_CACHE_TTL_SECONDS,
    });
  } catch {
    // Cache failures must never block authentication.
  }
};

const universityClaimFromMetadata = (metadata: unknown): string | null => {
  if (metadata === null || metadata === undefined) return null;
  let parsed: unknown = metadata;
  if (typeof metadata === "string") {
    try {
      parsed = JSON.parse(metadata) as unknown;
    } catch {
      return null;
    }
  }
  if (parsed !== null && typeof parsed === "object" && !Array.isArray(parsed)) {
    const university = (parsed as Record<string, unknown>).university;
    return typeof university === "string" ? university : null;
  }
  return null;
};

const hydrateCachedUser = (user: AuthUser): AuthUser => ({
  ...user,
  createdAt: user.createdAt ? new Date(user.createdAt) : undefined,
  updatedAt: user.updatedAt ? new Date(user.updatedAt) : undefined,
  banExpires: user.banExpires ? new Date(user.banExpires) : null,
});

const handlersLayer = Layer.mergeAll(
  universitiesHandlers,
  campusesHandlers,
  academicUnitsHandlers,
  studyPlansHandlers,
  termsHandlers,
  coursesHandlers,
  schedulesHandlers,
  ProfessorsApiHandlers,
  ReviewsApiHandlers,
  StudentsApiHandlers,
  EvaluationsHandlers,
  ModerationHandlers,
  FeedbackHandlers,
  ReportsHandlers,
  UsersHandlers,
  notificationsHandlers,
  catalogHandlers,
  offeringsHandlers,
  apiKeysHandlers,
);

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const corsHeaders = getCorsHeaders(request, env);

    if (request.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: corsHeaders,
      });
    }

    const url = new URL(request.url);

    // Better Auth endpoints
    if (url.pathname.startsWith("/api/auth")) {
      const pool = getDbPool(env);
      const auth = getAuth(env, pool);

      try {
        if (url.pathname === "/api/auth/me" && request.method === "GET") {
          const session = await auth.api.getSession({
            headers: request.headers,
          });

          if (!session || !session.user) {
            return Response.json(
              { session: null, user: null, profileContext: null, onboardingStatus: null },
              { headers: corsHeaders },
            );
          }

          const userId = session.user.id;
          const cacheBuster = `/* bypass-cache-${Date.now()} */`;
          const [onboardingResult, profileResult] = await Promise.all([
            pool.query(
              `SELECT onboarding_dismissed_at, onboarding_completed_at ${cacheBuster} FROM public."user" WHERE id = $1`,
              [userId],
            ),
            pool.query(`SELECT * FROM public.get_user_profile_with_context($1) ${cacheBuster}`, [
              userId,
            ]),
          ]);

          return Response.json(
            {
              session: session.session,
              user: session.user,
              onboardingStatus: onboardingResult.rows[0] || null,
              profileContext: profileResult.rows[0] || null,
            },
            { headers: corsHeaders },
          );
        }

        const authResponse = await auth.handler(request);
        if (authResponse) {
          const responseHeaders = new Headers(authResponse.headers);
          for (const [key, value] of Object.entries(corsHeaders)) {
            responseHeaders.set(key, value);
          }
          return new Response(authResponse.body, {
            status: authResponse.status,
            statusText: authResponse.statusText,
            headers: responseHeaders,
          });
        }
      } finally {
        ctx.waitUntil(pool.end());
      }
    }

    // Server-Sent Events stream for real-time notifications
    if (url.pathname === "/api/v1/notifications/stream") {
      let pool: ReturnType<typeof getDbPool> | null = null;
      let sessionUser: AuthUser | null = null;

      try {
        const cookieHeader = request.headers.get("cookie") ?? "";
        const hasAuth =
          cookieHeader.includes("session_token") || request.headers.has("authorization");
        if (hasAuth) {
          pool = getDbPool(env);
          const auth = getAuth(env, pool);
          const session = await auth.api.getSession({
            headers: request.headers,
          });
          if (session?.user) {
            sessionUser = {
              id: session.user.id,
              email: session.user.email,
              name: session.user.name,
            };
          }
        }
      } catch (e) {
        console.warn("Auth error in notifications stream:", e);
      } finally {
        if (pool) ctx.waitUntil(pool.end());
      }

      if (!sessionUser) {
        return new Response("Unauthorized", {
          status: 401,
          headers: corsHeaders,
        });
      }

      const { readable, writable } = new TransformStream();
      const writer = writable.getWriter();
      const encoder = new TextEncoder();

      let intervalId: ReturnType<typeof setInterval> | null = null;
      let isClosed = false;

      const cleanup = () => {
        if (isClosed) return;
        isClosed = true;
        if (intervalId) {
          clearInterval(intervalId);
          intervalId = null;
        }
        try {
          void writer.close();
        } catch {
          // ignore already closed
        }
      };

      request.signal.addEventListener("abort", cleanup);

      void (async () => {
        try {
          await writer.write(
            encoder.encode(
              `event: connected\ndata: ${JSON.stringify({ userId: sessionUser.id, timestamp: Date.now() })}\n\n`,
            ),
          );

          intervalId = setInterval(async () => {
            if (isClosed) return;
            try {
              await writer.write(encoder.encode(": keepalive\n\n"));
            } catch {
              cleanup();
            }
          }, 25000);
        } catch {
          cleanup();
        }
      })();

      return new Response(readable, {
        headers: {
          ...corsHeaders,
          "Content-Type": "text/event-stream",
          "Cache-Control": "no-cache, no-transform",
          Connection: "keep-alive",
        },
      });
    }

    // Effect HttpApi endpoints (/api/v1/*)
    if (url.pathname.startsWith("/api/v1")) {
      let sessionUser: AuthUser | null = null;
      let apiKeyPrincipal: ApiKeyPrincipal | null = null;

      const apiKeyHeader = request.headers.get("x-api-key");

      // API keys take precedence over cookies. We deliberately never call
      // getSession when the header is present.
      if (apiKeyHeader) {
        const isWriteRequest = request.method !== "GET";
        const cached = isWriteRequest ? null : await readCachedApiKey(env, apiKeyHeader);
        if (cached) {
          const hydratedUser = hydrateCachedUser(cached.user);
          if (isActivelyBanned(hydratedUser)) {
            return Response.json(
              { error: "Cuenta suspendida" },
              { status: 403, headers: corsHeaders },
            );
          }
          sessionUser = hydratedUser;
          apiKeyPrincipal = cached.key;
        } else {
          const authPool = getDbPool(env);
          try {
            const auth = getAuth(env, authPool);
            const result = await auth.api.verifyApiKey({
              body: { key: apiKeyHeader },
            });

            if (!result.valid || !result.key) {
              return Response.json(
                { error: "Llave de API inválida" },
                { status: 401, headers: corsHeaders },
              );
            }

            const owner = await authPool.query<{
              id: string;
              email: string;
              name: string;
              role: string | null;
              banned: boolean | null;
              banReason: string | null;
              banExpires: Date | null;
              emailVerified: boolean;
              image: string | null;
              createdAt: Date;
              updatedAt: Date;
            }>(
              `SELECT id, email, name, role, banned, "banReason", "banExpires",
                      "emailVerified", image, "createdAt", "updatedAt"
               FROM better_auth."user"
               WHERE id = $1
               LIMIT 1`,
              [result.key.referenceId],
            );

            const ownerUser = owner.rows[0];
            if (!ownerUser) {
              return Response.json(
                { error: "La llave de API no tiene un usuario asociado" },
                { status: 401, headers: corsHeaders },
              );
            }

            const user: AuthUser = {
              id: ownerUser.id,
              email: ownerUser.email,
              name: ownerUser.name,
              role: ownerUser.role ?? null,
              banned: ownerUser.banned ?? false,
              banReason: ownerUser.banReason ?? null,
              banExpires: ownerUser.banExpires ?? null,
              emailVerified: ownerUser.emailVerified,
              image: ownerUser.image,
              createdAt: ownerUser.createdAt,
              updatedAt: ownerUser.updatedAt,
            };

            if (isActivelyBanned(user)) {
              return Response.json(
                { error: "Cuenta suspendida" },
                { status: 403, headers: corsHeaders },
              );
            }

            const principal: ApiKeyPrincipal = {
              id: result.key.id,
              name: result.key.name ?? null,
              permissions: (result.key.permissions ?? null) as ApiKeyPrincipal["permissions"],
              university: universityClaimFromMetadata(result.key.metadata),
            };

            sessionUser = user;
            apiKeyPrincipal = principal;
            // Write requests bypass the cache read above. Caching them here
            // would turn every bulk mutation into one KV write.
            if (!isWriteRequest) {
              await writeCachedApiKey(env, apiKeyHeader, { key: principal, user });
            }
          } catch (e) {
            console.warn("Failed to verify API key:", e);
            if (isRateLimited(e)) {
              return Response.json(
                { error: "Demasiadas solicitudes" },
                { status: 429, headers: corsHeaders },
              );
            }
            return Response.json(
              { error: "Llave de API inválida" },
              { status: 401, headers: corsHeaders },
            );
          } finally {
            ctx.waitUntil(authPool.end());
          }
        }
      } else {
        const cookieHeader = request.headers.get("cookie") ?? "";
        const hasAuth =
          cookieHeader.includes("session_token") || request.headers.has("authorization");

        if (hasAuth) {
          const authPool = getDbPool(env);
          try {
            const auth = getAuth(env, authPool);
            const session = await auth.api.getSession({
              headers: request.headers,
            });
            if (session?.user) {
              sessionUser = {
                id: session.user.id,
                email: session.user.email,
                name: session.user.name,
                role: session.user.role ?? null,
                banned: session.user.banned ?? false,
                banReason: session.user.banReason ?? null,
              };
            }
          } catch (e) {
            console.warn("Failed to retrieve user session:", e);
          } finally {
            ctx.waitUntil(authPool.end());
          }
        }
      }

      // API keys are scoped to the catalog/offering surface. They must never
      // read or mutate user-owned data even when they belong to an admin.
      if (apiKeyPrincipal) {
        const catalogPrefixes = [
          "/api/v1/universities",
          "/api/v1/campuses",
          "/api/v1/academicunits",
          "/api/v1/studyplans",
          "/api/v1/terms",
          "/api/v1/courses",
          "/api/v1/professors",
          "/api/v1/offerings",
          "/api/v1/schedules/courses",
        ];
        const isReviewWrite = request.method === "POST" && url.pathname === "/api/v1/reviews";
        const isEvaluationWrite =
          request.method === "POST" && url.pathname === "/api/v1/evaluations";
        const allowed =
          url.pathname === "/api/v1/openapi.json" ||
          url.pathname === "/api/v1/docs" ||
          url.pathname.startsWith("/api/v1/docs/") ||
          isReviewWrite ||
          isEvaluationWrite ||
          catalogPrefixes.some(
            (prefix) => url.pathname === prefix || url.pathname.startsWith(`${prefix}/`),
          );

        if (!allowed) {
          return Response.json(
            { error: "Las llaves de API no pueden acceder a datos de usuarios" },
            { status: 403, headers: corsHeaders },
          );
        }
      }

      const client = new Client({
        connectionString: env.HYPERDRIVE ? env.HYPERDRIVE.connectionString : env.DATABASE_URL,
      });
      await client.connect();

      const databaseLayer = createDatabaseLayer(client, {
        id: apiKeyPrincipal?.id ?? sessionUser?.id ?? null,
        source: apiKeyPrincipal ? "api_key" : sessionUser ? "session" : "system",
      });
      const storageLayer = Layer.succeed(Storage, makeStorageService(env.EVALUATIONS_BUCKET));
      const envLayer = Layer.succeed(ApiEnv, env);

      const userLayer = Layer.succeed(CurrentUser, sessionUser);
      const apiKeyLayer = Layer.succeed(CurrentApiKey, apiKeyPrincipal);

      const isDocs = url.pathname.startsWith("/api/v1/docs");
      const isOpenApi = url.pathname === "/api/v1/openapi.json";

      const baseApiLayer = HttpApiBuilder.layer(ClaustrumApi, {
        openapiPath: isOpenApi || isDocs ? "/api/v1/openapi.json" : undefined,
      }).pipe(
        Layer.provide(handlersLayer),
        Layer.provide(databaseLayer),
        Layer.provide(storageLayer),
        Layer.provide(envLayer),
        Layer.provide(userLayer),
        Layer.provide(apiKeyLayer),
        Layer.provide(platformLayer),
        Layer.provide(Etag.layer),
      );

      const apiLayer = isDocs
        ? baseApiLayer.pipe(
            Layer.provide(HttpApiSwagger.layer(ClaustrumApi, { path: "/api/v1/docs" })),
          )
        : baseApiLayer;

      const program = Effect.gen(function* () {
        const httpEffect = yield* HttpRouter.toHttpEffect(apiLayer);
        const webHandler = HttpEffect.toWebHandler(httpEffect);
        return yield* Effect.tryPromise({
          try: () => webHandler(request),
          catch: (err) => (err instanceof Error ? err : new Error(String(err))),
        });
      }).pipe(Effect.scoped);

      try {
        const response = await Effect.runPromise(program as Effect.Effect<Response, Error>);
        const responseHeaders = new Headers(response.headers);
        for (const [key, value] of Object.entries(corsHeaders)) {
          responseHeaders.set(key, value);
        }

        if (
          request.method === "GET" &&
          response.status === 200 &&
          !request.headers.has("x-api-key") &&
          url.searchParams.get("includeInactive") !== "true" &&
          !responseHeaders.has("Cache-Control")
        ) {
          const path = url.pathname;
          if (
            path.includes("/studyplans") ||
            path.includes("/universities") ||
            path.includes("/campuses") ||
            path.includes("/academicunits") ||
            path.includes("/terms")
          ) {
            responseHeaders.set(
              "Cache-Control",
              "public, max-age=300, stale-while-revalidate=86400",
            );
          } else if (path.includes("/schedules/courses")) {
            responseHeaders.set(
              "Cache-Control",
              "public, max-age=120, stale-while-revalidate=3600",
            );
          } else if (
            path.includes("/students/me") ||
            path.includes("/users/me") ||
            path.includes("/schedules") ||
            path.includes("/notifications")
          ) {
            responseHeaders.set("Cache-Control", "private, no-cache, no-store, must-revalidate");
          }
        }
        // Stream the body through untouched: decoding it as text would corrupt
        // binary responses (e.g. evaluation PDFs served from R2).
        const hasBody =
          response.body !== null && response.status !== 204 && response.status !== 304;
        const fallbackBody =
          response.status >= 400
            ? JSON.stringify({ error: `HTTP ${response.status}`, status: response.status })
            : null;
        return new Response(hasBody ? response.body : fallbackBody, {
          status: response.status,
          statusText: response.statusText,
          headers: responseHeaders,
        });
      } catch (error) {
        console.error("Effect HttpApi error:", error);
        return Response.json(
          { error: "Internal server error" },
          { status: 500, headers: corsHeaders },
        );
      } finally {
        ctx.waitUntil(client.end());
      }
    }

    return Response.json({ error: "Not found" }, { status: 404, headers: corsHeaders });
  },
};

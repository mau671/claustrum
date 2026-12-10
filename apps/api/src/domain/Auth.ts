import * as Context from "effect/Context";
import * as Effect from "effect/Effect";
import * as Option from "effect/Option";

import { ForbiddenError, UnauthorizedError } from "./Users";

export type ApiKeyPermissions = Record<string, readonly string[]>;

export interface ApiKeyPrincipal {
  readonly id: string;
  readonly name: string | null;
  readonly permissions: ApiKeyPermissions | null;
  /** University slug claim from the API key metadata (`university`). Null for legacy keys without the claim. */
  readonly university: string | null;
}

export interface AuthUser {
  readonly id: string;
  readonly email: string;
  readonly name: string;
  readonly role?: string | null;
  readonly banned?: boolean;
  readonly banReason?: string | null;
  readonly banExpires?: Date | null;
  readonly emailVerified?: boolean;
  readonly image?: string | null;
  readonly createdAt?: Date;
  readonly updatedAt?: Date;
}

export class CurrentUser extends Context.Service<CurrentUser, AuthUser | null>()(
  "claustrum/CurrentUser",
) {}

export class CurrentApiKey extends Context.Service<CurrentApiKey, ApiKeyPrincipal | null>()(
  "claustrum/CurrentApiKey",
) {}

export const isApiKeyRequest = (): Effect.Effect<boolean> =>
  Effect.map(Effect.serviceOption(CurrentApiKey), (apiKey) => Boolean(Option.getOrNull(apiKey)));

const hasPermission = (
  permissions: ApiKeyPermissions | null,
  resource: string,
  action: string,
): boolean => {
  if (!permissions) return false;
  const actions = permissions[resource] ?? [];
  return (
    actions.includes("*") || actions.includes(action) || actions.includes(`${resource}:${action}`)
  );
};

export const canReadInactive = (apiKey: ApiKeyPrincipal | null): boolean => {
  if (!apiKey) return false;
  return (
    hasPermission(apiKey.permissions, "catalog", "read:inactive") ||
    hasPermission(apiKey.permissions, "offering", "read:inactive") ||
    (apiKey.permissions?.read?.includes("inactive") ?? false)
  );
};

/**
 * Requires an API key with `<scope>:write`. Unlike `requireWrite`, it never
 * accepts a session: used by machine imports that must skip Turnstile.
 */
export const requireApiKeyWrite = (
  scope: string,
): Effect.Effect<ApiKeyPrincipal, UnauthorizedError | ForbiddenError> =>
  Effect.gen(function* () {
    const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
    if (!apiKey) {
      return yield* Effect.fail(new UnauthorizedError({ error: "Se requiere una llave de API" }));
    }
    if (!hasPermission(apiKey.permissions, scope, "write")) {
      return yield* Effect.fail(
        new ForbiddenError({
          error: `La llave de API no tiene el permiso ${scope}:write`,
        }),
      );
    }
    return apiKey;
  });

/**
 * Publisher API keys are scoped to a single university through the
 * `university` (slug) claim in their metadata. A write under
 * `/universities/:shortName/...` requires the claim to match the path slug
 * exactly; keys without the claim are rejected (clean cut: legacy keys must
 * be recreated). Session (admin) writes are not claim-bound.
 */
export const requireUniversityClaim = (shortName: string): Effect.Effect<void, ForbiddenError> =>
  Effect.gen(function* () {
    const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
    if (!apiKey) return;
    const claim = apiKey.university?.trim().toLowerCase() ?? "";
    if (claim === "" || claim !== shortName.trim().toLowerCase()) {
      return yield* Effect.fail(
        new ForbiddenError({
          error: "La llave de API no está autorizada para esta universidad",
        }),
      );
    }
  });

/**
 * Allows either an authenticated admin session or an API key whose permissions
 * include `<scope>:write`.
 */
export const requireWrite = (
  scope: "catalog" | "offering",
): Effect.Effect<void, UnauthorizedError | ForbiddenError> =>
  Effect.gen(function* () {
    const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
    if (apiKey) {
      if (hasPermission(apiKey.permissions, scope, "write")) return;
      return yield* Effect.fail(
        new ForbiddenError({
          error: `La llave de API no tiene el permiso ${scope}:write`,
        }),
      );
    }

    const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
    yield* checkRole(user, ["admin"]);
  });

/**
 * Write access for a university-scoped route: `requireWrite` plus, for API
 * keys, the `university` claim check against the path slug.
 */
export const requireScopedWrite = (
  scope: "catalog" | "offering",
  shortName: string,
): Effect.Effect<void, UnauthorizedError | ForbiddenError> =>
  Effect.gen(function* () {
    yield* requireWrite(scope);
    yield* requireUniversityClaim(shortName);
  });

/**
 * Requires an interactive admin session. API keys are rejected even when they
 * belong to an admin account, because they must never reach user data.
 */
export const requireAdminSession = (): Effect.Effect<
  AuthUser,
  UnauthorizedError | ForbiddenError
> =>
  Effect.gen(function* () {
    const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
    if (apiKey) {
      return yield* Effect.fail(
        new ForbiddenError({
          error: "Las llaves de API no pueden acceder a datos de usuarios",
        }),
      );
    }

    const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
    yield* checkRole(user, ["admin"]);
    return user;
  });

/**
 * Requires an interactive moderator/admin session. API keys are rejected.
 */
export const requireModeratorSession = (): Effect.Effect<
  AuthUser,
  UnauthorizedError | ForbiddenError
> =>
  Effect.gen(function* () {
    const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
    if (apiKey) {
      return yield* Effect.fail(
        new ForbiddenError({
          error: "Las llaves de API no pueden moderar contenido",
        }),
      );
    }

    const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
    yield* checkRole(user, ["admin", "moderator"]);
    return user;
  });

/**
 * Reads of inactive records require an admin session or a key with
 * `read:inactive`. Public callers receive only active rows.
 */
export const requireReadInactive = (): Effect.Effect<void, UnauthorizedError | ForbiddenError> =>
  Effect.gen(function* () {
    const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
    if (apiKey) {
      if (canReadInactive(apiKey)) return;
      return yield* Effect.fail(
        new ForbiddenError({ error: "No autorizado para leer registros inactivos" }),
      );
    }

    const user = yield* checkAuth(Option.getOrNull(yield* Effect.serviceOption(CurrentUser)));
    yield* checkRole(user, ["admin"]);
  });

export const checkAuth = (
  user: AuthUser | null | undefined,
): Effect.Effect<AuthUser, UnauthorizedError | ForbiddenError> => {
  if (!user) {
    return Effect.fail(new UnauthorizedError({ error: "No autorizado" }));
  }
  if (user.banned) {
    return Effect.fail(
      new ForbiddenError({
        error: "Cuenta suspendida",
        reason: user.banReason ?? null,
      }),
    );
  }
  return Effect.succeed(user);
};

export const checkRole = (
  user: AuthUser,
  allowedRoles: readonly string[],
): Effect.Effect<AuthUser, ForbiddenError> => {
  const userRoles = (user.role ?? "user").split(",").map((r) => r.trim());

  const hasAccess = userRoles.some((r) => allowedRoles.includes(r));
  if (!hasAccess) {
    return Effect.fail(
      new ForbiddenError({
        error: "Acceso denegado: permisos insuficientes",
      }),
    );
  }

  return Effect.succeed(user);
};

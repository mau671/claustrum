-- 0171_better_auth_apikey.sql
-- Creates the `apikey` model required by @better-auth/api-key@1.7.7.
-- Column names follow Better Auth's camelCase convention and are quoted.

BEGIN;

SET LOCAL lock_timeout = '5s';

CREATE TABLE IF NOT EXISTS better_auth.apikey (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  "configId" TEXT NOT NULL DEFAULT 'default',
  "name" TEXT NULL,
  "start" TEXT NULL,
  "referenceId" UUID NOT NULL REFERENCES better_auth."user"(id) ON DELETE CASCADE,
  "prefix" TEXT NULL,
  "key" TEXT NOT NULL,
  "refillInterval" INTEGER NULL,
  "refillAmount" INTEGER NULL,
  "lastRefillAt" TIMESTAMPTZ NULL,
  "enabled" BOOLEAN NOT NULL DEFAULT true,
  "rateLimitEnabled" BOOLEAN NOT NULL DEFAULT true,
  "rateLimitTimeWindow" INTEGER NULL,
  "rateLimitMax" INTEGER NULL,
  "requestCount" INTEGER NOT NULL DEFAULT 0,
  "remaining" INTEGER NULL,
  "lastRequest" TIMESTAMPTZ NULL,
  "expiresAt" TIMESTAMPTZ NULL,
  "createdAt" TIMESTAMPTZ NOT NULL DEFAULT now(),
  "updatedAt" TIMESTAMPTZ NOT NULL DEFAULT now(),
  "permissions" TEXT NULL,
  "metadata" TEXT NULL
);

COMMENT ON TABLE better_auth.apikey IS 'API keys managed by the Better Auth api-key plugin.';

CREATE UNIQUE INDEX IF NOT EXISTS apikey_key_idx
  ON better_auth.apikey ("key");

CREATE INDEX IF NOT EXISTS apikey_reference_id_idx
  ON better_auth.apikey ("referenceId");

CREATE INDEX IF NOT EXISTS apikey_config_id_idx
  ON better_auth.apikey ("configId");

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON better_auth.apikey TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON better_auth.apikey TO hyperdrive_user;
  END IF;
END $$;

COMMIT;

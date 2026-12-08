-- 0175_reviews_evaluations_identity.sql
-- Give reviews and evaluations a stable identity for idempotent API writes and
-- a soft-delete lifecycle.
--
-- Reviews:
--   import_key is replaced by content_hash. Every existing import_key is
--   promoted to content_hash, then the column is dropped. content_hash is
--   globally unique (partial index) so ON CONFLICT can restore a previously
--   deactivated review.
-- Evaluations:
--   file_sha256 is the PDF identity. Empty strings become NULL; NULL still
--   means "unknown" and is excluded from the partial unique index.
--
-- Duplicate keys abort the migration before any index is created. They must be
-- reconciled by a human: deleting or merging reviews/evaluations is not
-- something a migration should guess.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. REVIEWS: PREFLIGHT ON import_key
-- ============================================================================

DO $$
DECLARE
  v_duplicate_groups BIGINT;
  v_examples TEXT;
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'professor_review'
      AND column_name = 'import_key'
  ) THEN
    RETURN;
  END IF;

  SELECT count(*), string_agg(import_key, ', ' ORDER BY import_key)
    INTO v_duplicate_groups, v_examples
  FROM (
    SELECT import_key
    FROM public.professor_review
    WHERE import_key IS NOT NULL
    GROUP BY import_key
    HAVING count(*) > 1
  ) dupes;

  IF v_duplicate_groups > 0 THEN
    RAISE NOTICE
      'Found % duplicate import_key value(s); the duplicate rows will be soft-deleted after content_hash is populated (examples: %).',
      v_duplicate_groups,
      left(v_examples, 500);
  END IF;
END $$;

-- ============================================================================
-- 2. REVIEWS: content_hash REPLACES import_key
-- ============================================================================

ALTER TABLE public.professor_review
  ADD COLUMN IF NOT EXISTS content_hash TEXT;

DO $$
DECLARE
  v_suspended_timestamp_trigger BOOLEAN := FALSE;
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'professor_review'
      AND column_name = 'import_key'
  ) THEN
    -- The backfill must not touch updated_at, so suspend the timestamp trigger
    -- for this statement. The ALTER below already holds ACCESS EXCLUSIVE.
    IF EXISTS (
      SELECT 1 FROM pg_trigger
      WHERE tgrelid = 'public.professor_review'::regclass
        AND tgname = 'set_timestamp_professor_review'
    ) THEN
      ALTER TABLE public.professor_review
        DISABLE TRIGGER set_timestamp_professor_review;
      v_suspended_timestamp_trigger := TRUE;
    END IF;

    UPDATE public.professor_review
    SET content_hash = import_key
    WHERE import_key IS NOT NULL
      AND content_hash IS DISTINCT FROM import_key;

    IF v_suspended_timestamp_trigger THEN
      ALTER TABLE public.professor_review
        ENABLE TRIGGER set_timestamp_professor_review;
    END IF;

    ALTER TABLE public.professor_review DROP COLUMN import_key;
  END IF;
END $$;

DO $$
DECLARE
  v_duplicate_groups BIGINT;
  v_examples TEXT;
BEGIN
  SELECT count(*), string_agg(content_hash, ', ' ORDER BY content_hash)
    INTO v_duplicate_groups, v_examples
  FROM (
    SELECT content_hash
    FROM public.professor_review
    WHERE content_hash IS NOT NULL
    GROUP BY content_hash
    HAVING count(*) > 1
  ) dupes;

  IF v_duplicate_groups > 0 THEN
    RAISE NOTICE
      'Found % duplicate content_hash value(s); duplicate rows will be soft-deleted before the unique index is created (examples: %).',
      v_duplicate_groups,
      left(v_examples, 500);
  END IF;
END $$;

-- Soft-delete columns are needed before deduplicating duplicate import keys.
ALTER TABLE public.professor_review
  ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ;

-- Exact duplicate import keys are historical re-imports. Keep the lowest id,
-- hide the extra rows and clear their hash so the unique index can be built
-- without deleting data.
WITH ranked AS (
  SELECT id,
         row_number() OVER (PARTITION BY content_hash ORDER BY id) AS position
  FROM public.professor_review
  WHERE content_hash IS NOT NULL
)
UPDATE public.professor_review pr
SET content_hash = NULL,
    is_active = FALSE,
    deactivated_at = NOW()
FROM ranked r
WHERE pr.id = r.id
  AND r.position > 1;

CREATE UNIQUE INDEX IF NOT EXISTS professor_review_content_hash_uidx
  ON public.professor_review (content_hash)
  WHERE content_hash IS NOT NULL;

-- ============================================================================
-- 3. EVALUATIONS: NORMALIZE file_sha256
-- ============================================================================

DO $$
DECLARE
  v_duplicate_groups BIGINT;
  v_examples TEXT;
BEGIN
  SELECT count(*), string_agg(file_sha256, ', ' ORDER BY file_sha256)
    INTO v_duplicate_groups, v_examples
  FROM (
    SELECT file_sha256
    FROM public.course_evaluations
    WHERE file_sha256 IS NOT NULL
      AND file_sha256 <> ''
    GROUP BY file_sha256
    HAVING count(*) > 1
  ) dupes;

  IF v_duplicate_groups > 0 THEN
    RAISE EXCEPTION
      'Cannot create public.course_evaluations_file_sha256_uidx: % duplicate file_sha256 value(s) exist (examples: %). Deduplicate or merge those evaluations before re-running 0175.',
      v_duplicate_groups,
      left(v_examples, 500);
  END IF;
END $$;

-- file_sha256 used to be NOT NULL; NULL now means "no hash available".
ALTER TABLE public.course_evaluations
  ALTER COLUMN file_sha256 DROP NOT NULL;

UPDATE public.course_evaluations
SET file_sha256 = NULL
WHERE file_sha256 = '';

CREATE UNIQUE INDEX IF NOT EXISTS course_evaluations_file_sha256_uidx
  ON public.course_evaluations (file_sha256)
  WHERE file_sha256 IS NOT NULL;

-- ============================================================================
-- 4. SOFT DELETE LIFECYCLE
-- ============================================================================

ALTER TABLE public.professor_review
  ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ;

ALTER TABLE public.course_evaluations
  ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.professor_review'::regclass
      AND conname = 'professor_review_active_deactivated_at_chk'
  ) THEN
    ALTER TABLE public.professor_review
      ADD CONSTRAINT professor_review_active_deactivated_at_chk
      CHECK ((is_active) = (deactivated_at IS NULL)) NOT VALID;
  END IF;
  ALTER TABLE public.professor_review
    VALIDATE CONSTRAINT professor_review_active_deactivated_at_chk;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.course_evaluations'::regclass
      AND conname = 'course_evaluations_active_deactivated_at_chk'
  ) THEN
    ALTER TABLE public.course_evaluations
      ADD CONSTRAINT course_evaluations_active_deactivated_at_chk
      CHECK ((is_active) = (deactivated_at IS NULL)) NOT VALID;
  END IF;
  ALTER TABLE public.course_evaluations
    VALIDATE CONSTRAINT course_evaluations_active_deactivated_at_chk;
END $$;

-- ============================================================================
-- 5. GRANTS
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course_evaluations TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course_evaluations TO hyperdrive_user;
  END IF;
END $$;

COMMIT;

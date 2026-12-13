-- 0193_professor_review_comment_quality.sql
-- Persists a deterministic 0-100 usefulness score for the free-text review
-- comment, computed in application code (no external AI service). The version
-- column records which scoring rules produced the score so a later
-- recalibration can be applied and identified per row.
--
-- ADDITIVE ONLY:
--   * two nullable SMALLINT columns (metadata-only ADD COLUMN, no rewrite);
--   * three CHECK constraints added NOT VALID and validated in the same file;
--   * one partial index for the moderation backlog.
--
-- NULL means "not scored yet"; legacy rows stay NULL until
-- scripts/backfill-review-quality.ts fills them. Once the backfill is verified
-- a later migration can contract to NOT NULL with the validated-check pattern.
--
-- LOCK RISK:
--   ADD COLUMN (nullable, no default) .. ACCESS EXCLUSIVE, metadata only, brief.
--   ADD CHECK NOT VALID + VALIDATE ..... SHARE UPDATE EXCLUSIVE scan, DML allowed.
--   CREATE INDEX (plain) .............. SHARE lock during the build. The runner
--                                        wraps each file in BEGIN..COMMIT, so
--                                        CONCURRENTLY cannot run here. On ~25k
--                                        rows the build is tens of milliseconds.
--   ANALYZE ........................... SHARE UPDATE EXCLUSIVE full scan.
--
-- REVERSIBILITY: DROP the index and the two columns (no data is destroyed);
-- the backfill is idempotent and re-runnable.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. COLUMNS (nullable; the backfill/API fills them)
-- ============================================================================
ALTER TABLE public.professor_review
  ADD COLUMN IF NOT EXISTS comment_quality_score SMALLINT,
  ADD COLUMN IF NOT EXISTS comment_quality_version SMALLINT;

COMMENT ON COLUMN public.professor_review.comment_quality_score IS
  'Deterministic 0-100 usefulness score of the comment text (no external AI). NULL = not scored yet.';
COMMENT ON COLUMN public.professor_review.comment_quality_version IS
  'Scoring rules version that produced comment_quality_score; bump to recalibrate. NULL iff the score is NULL.';

-- ============================================================================
-- 2. CONSTRAINTS (NOT VALID + VALIDATE: no long blocking scan)
-- ============================================================================
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.professor_review'::regclass
      AND conname = 'professor_review_comment_quality_score_range_check'
  ) THEN
    ALTER TABLE public.professor_review
      ADD CONSTRAINT professor_review_comment_quality_score_range_check
      CHECK (comment_quality_score IS NULL OR comment_quality_score BETWEEN 0 AND 100)
      NOT VALID;
  END IF;
  ALTER TABLE public.professor_review
    VALIDATE CONSTRAINT professor_review_comment_quality_score_range_check;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.professor_review'::regclass
      AND conname = 'professor_review_comment_quality_version_check'
  ) THEN
    ALTER TABLE public.professor_review
      ADD CONSTRAINT professor_review_comment_quality_version_check
      CHECK (comment_quality_version IS NULL OR comment_quality_version >= 1)
      NOT VALID;
  END IF;
  ALTER TABLE public.professor_review
    VALIDATE CONSTRAINT professor_review_comment_quality_version_check;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.professor_review'::regclass
      AND conname = 'professor_review_comment_quality_pair_check'
  ) THEN
    ALTER TABLE public.professor_review
      ADD CONSTRAINT professor_review_comment_quality_pair_check
      CHECK ((comment_quality_score IS NULL) = (comment_quality_version IS NULL))
      NOT VALID;
  END IF;
  ALTER TABLE public.professor_review
    VALIDATE CONSTRAINT professor_review_comment_quality_pair_check;
END $$;

-- ============================================================================
-- 3. MODERATION BACKLOG INDEX (worst scores first, sort-free paging)
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_professor_review_pending_comment_quality
  ON public.professor_review (comment_quality_score, id)
  WHERE status = 'pending' AND is_active = TRUE;

ANALYZE public.professor_review;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT column_name, data_type, is_nullable FROM information_schema.columns
--     WHERE table_schema='public' AND table_name='professor_review'
--       AND column_name LIKE 'comment_quality%';  -- expect 2 nullable smallint
--   SELECT conname FROM pg_constraint
--     WHERE conrelid='public.professor_review'::regclass
--       AND conname LIKE 'professor_review_comment_quality%';  -- expect 3
--   SELECT count(*) FROM public.professor_review
--     WHERE comment_quality_score IS NULL;  -- equals total rows before backfill
-- ============================================================================

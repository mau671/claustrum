-- 0176_audit_reviews_evaluations.sql
-- Attach reviews, evaluations and their dependent tables to the audit trail
-- introduced in 0170, following the actor/audit contract used by the catalog
-- (0173/0174).
--
-- professor_review_course has no natural single-column key, so it gets a
-- surrogate id for audit_row(). professor_review_summary is keyed by
-- professor_id, which is what the audit trail records.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. ACTOR COLUMNS
-- ============================================================================

ALTER TABLE public.professor_review
  ADD COLUMN IF NOT EXISTS created_by TEXT,
  ADD COLUMN IF NOT EXISTS updated_by TEXT;

ALTER TABLE public.course_evaluations
  ADD COLUMN IF NOT EXISTS created_by TEXT,
  ADD COLUMN IF NOT EXISTS updated_by TEXT;

ALTER TABLE public.professor_review_summary
  ADD COLUMN IF NOT EXISTS created_by TEXT,
  ADD COLUMN IF NOT EXISTS updated_by TEXT;

-- ============================================================================
-- 2. SURROGATE KEY FOR professor_review_course
-- ============================================================================

ALTER TABLE public.professor_review_course
  ADD COLUMN IF NOT EXISTS id BIGSERIAL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.professor_review_course'::regclass
      AND conname = 'professor_review_course_id_key'
  ) THEN
    ALTER TABLE public.professor_review_course
      ADD CONSTRAINT professor_review_course_id_key UNIQUE (id);
  END IF;
END $$;

-- ============================================================================
-- 3. ACTOR + AUDIT TRIGGERS
-- ============================================================================

DO $$
DECLARE
  v_table TEXT;
BEGIN
  FOREACH v_table IN ARRAY ARRAY[
    'professor_review',
    'course_evaluations',
    'professor_review_summary'
  ]
  LOOP
    IF NOT EXISTS (
      SELECT 1 FROM pg_trigger
      WHERE tgrelid = format('public.%I', v_table)::regclass
        AND tgname = v_table || '_actor'
    ) THEN
      EXECUTE format(
        'CREATE TRIGGER %I BEFORE INSERT OR UPDATE ON public.%I
         FOR EACH ROW EXECUTE FUNCTION public.set_actor_columns()',
        v_table || '_actor',
        v_table
      );
    END IF;
  END LOOP;
END $$;

-- professor_review, course_evaluations and professor_review_course use id.
-- professor_review_summary has no id column; its primary key is professor_id.
DO $$
DECLARE
  v_table TEXT;
  v_pk TEXT;
BEGIN
  FOR v_table, v_pk IN
    SELECT table_name, pk_column
    FROM (VALUES
      ('professor_review', 'id'),
      ('course_evaluations', 'id'),
      ('professor_review_course', 'id'),
      ('professor_review_summary', 'professor_id')
    ) AS audited(table_name, pk_column)
  LOOP
    IF NOT EXISTS (
      SELECT 1 FROM pg_trigger
      WHERE tgrelid = format('public.%I', v_table)::regclass
        AND tgname = v_table || '_audit'
    ) THEN
      EXECUTE format(
        'CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON public.%I
         FOR EACH ROW EXECUTE FUNCTION public.audit_row(%L)',
        v_table || '_audit',
        v_table,
        v_pk
      );
    END IF;
  END LOOP;
END $$;

-- ============================================================================
-- 4. GRANTS
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course_evaluations TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review_course TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review_summary TO hyperdrive_role;
    GRANT USAGE, SELECT ON SEQUENCE public.professor_review_course_id_seq TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course_evaluations TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review_course TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor_review_summary TO hyperdrive_user;
    GRANT USAGE, SELECT ON SEQUENCE public.professor_review_course_id_seq TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_user;
  END IF;
END $$;

COMMIT;

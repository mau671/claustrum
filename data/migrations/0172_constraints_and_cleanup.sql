-- 0172_constraints_and_cleanup.sql
-- Final pass of the refactor:
--   1. Enforce the is_active/deactivated_at invariant on catalog tables.
--   2. Make university.short_name a natural unique key.
--   3. Drop the retired sync_seed_run ledger.
--   4. Explicit grants for the objects introduced in 0169-0171 and verification.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. is_active <=> deactivated_at IS NULL
-- ============================================================================

DO $$
DECLARE
  v_table TEXT;
  v_constraint TEXT;
BEGIN
  FOR v_table IN
    SELECT c.table_name
    FROM information_schema.columns c
    WHERE c.table_schema = 'public'
      AND c.column_name = 'is_active'
      AND EXISTS (
        SELECT 1
        FROM information_schema.columns d
        WHERE d.table_schema = 'public'
          AND d.table_name = c.table_name
          AND d.column_name = 'deactivated_at'
      )
    ORDER BY c.table_name
  LOOP
    v_constraint := v_table || '_active_deactivated_at_chk';

    IF NOT EXISTS (
      SELECT 1
      FROM pg_constraint con
      JOIN pg_class rel ON rel.oid = con.conrelid
      JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
      WHERE nsp.nspname = 'public'
        AND rel.relname = v_table
        AND con.conname = v_constraint
    ) THEN
      EXECUTE format(
        'ALTER TABLE public.%I ADD CONSTRAINT %I CHECK ((is_active) = (deactivated_at IS NULL)) NOT VALID',
        v_table,
        v_constraint
      );
    END IF;

    EXECUTE format(
      'ALTER TABLE public.%I VALIDATE CONSTRAINT %I',
      v_table,
      v_constraint
    );
  END LOOP;
END $$;

-- ============================================================================
-- 2. university.short_name NATURAL KEY
-- ============================================================================

DO $$
DECLARE
  v_duplicates TEXT;
BEGIN
  SELECT string_agg(format('%s (x%s)', short_name, duplicate_count), ', ')
    INTO v_duplicates
  FROM (
    SELECT short_name, count(*) AS duplicate_count
    FROM public.university
    GROUP BY short_name
    HAVING count(*) > 1
  ) dupes;

  IF v_duplicates IS NOT NULL THEN
    RAISE EXCEPTION
      'Cannot add UNIQUE (short_name) to public.university: duplicate short_name values exist: %. Resolve them before re-running 0172.',
      v_duplicates;
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint con
    WHERE con.conrelid = 'public.university'::regclass
      AND con.contype = 'u'
      AND con.conkey = ARRAY[
        (SELECT attnum FROM pg_attribute
         WHERE attrelid = 'public.university'::regclass AND attname = 'short_name')
      ]::smallint[]
  ) THEN
    ALTER TABLE public.university
      ADD CONSTRAINT university_short_name_key UNIQUE (short_name);
  END IF;
END $$;

-- The unique constraint replaces this plain lookup index.
DROP INDEX IF EXISTS public.idx_university_short_name;

-- ============================================================================
-- 3. DROP RETIRED SYNC LEDGER
-- ============================================================================

DROP TABLE IF EXISTS public.sync_seed_run;

-- ============================================================================
-- 4. EXPLICIT GRANTS
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.audit_event TO hyperdrive_role;
    GRANT USAGE, SELECT ON SEQUENCE public.audit_event_id_seq TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_role;

    GRANT SELECT, INSERT, UPDATE, DELETE ON better_auth.apikey TO hyperdrive_role;

    GRANT EXECUTE ON FUNCTION public.get_active_academic_terms() TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_academic_terms_by_plan(BIGINT, BIGINT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_professor_offering_terms(TEXT, INTEGER) TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.audit_event TO hyperdrive_user;
    GRANT USAGE, SELECT ON SEQUENCE public.audit_event_id_seq TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_user;

    GRANT SELECT, INSERT, UPDATE, DELETE ON better_auth.apikey TO hyperdrive_user;

    GRANT EXECUTE ON FUNCTION public.get_active_academic_terms() TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_academic_terms_by_plan(BIGINT, BIGINT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_professor_offering_terms(TEXT, INTEGER) TO hyperdrive_user;
  END IF;
END $$;

-- ============================================================================
-- 5. VERIFY PRIVILEGES
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    IF NOT has_table_privilege('hyperdrive_role', 'public.audit_event', 'INSERT') THEN
      RAISE EXCEPTION 'hyperdrive_role is missing INSERT on public.audit_event';
    END IF;

    IF NOT has_table_privilege('hyperdrive_role', 'better_auth.apikey', 'INSERT') THEN
      RAISE EXCEPTION 'hyperdrive_role is missing INSERT on better_auth.apikey';
    END IF;

    IF NOT has_function_privilege('hyperdrive_role', 'public.audit_row()', 'EXECUTE') THEN
      RAISE EXCEPTION 'hyperdrive_role is missing EXECUTE on public.audit_row()';
    END IF;

    IF NOT has_function_privilege('hyperdrive_role', 'public.get_active_academic_terms()', 'EXECUTE') THEN
      RAISE EXCEPTION 'hyperdrive_role is missing EXECUTE on public.get_active_academic_terms()';
    END IF;
  END IF;
END $$;

COMMIT;

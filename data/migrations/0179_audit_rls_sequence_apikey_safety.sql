-- 0179_audit_rls_sequence_apikey_safety.sql
-- Production safety hardening (idempotent; safe to re-run):
--   1. audit_row(): skip UPDATE audit rows whose only changed fields are
--      updated_at/updated_by (defense in depth behind the code-side no-op
--      upsert guards in the catalog/offering sync endpoints). Real
--      transitions are still audited; the stored changed_fields list also
--      drops those two noise columns.
--   2. audit_event is append-only for the application roles: REVOKE
--      UPDATE/DELETE from hyperdrive_role/hyperdrive_user (SELECT kept;
--      the audit trigger is SECURITY DEFINER so it needs no caller rights
--      beyond the definer's INSERT).
--   3. Public/anon SELECT RLS policies on professor_review,
--      course_evaluations and professor_review_course now also require
--      is_active = TRUE, so soft-deleted reviews/evaluations stay hidden
--      from direct (PostgREST-style) reads. Hyperdrive/service policies
--      are untouched: the API (BYPASSRLS) still sees inactive rows.
--   4. Existing better_auth.apikey rows get the high rate limit chosen for
--      the deployment (enabled, max 10000 per 60000 ms window).
--   5. Only-raise repair of every public sequence owned by a table column:
--      a sequence is never rewound. The effective next value implied by
--      (last_value, is_called) is preserved unless max(column) requires a
--      higher one. The owning table is locked SHARE ROW EXCLUSIVE while
--      the max is read and the sequence is advanced, so a concurrent
--      explicit-id insert cannot slip between the two steps.
--
-- This migration deletes no data.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. AUDIT TRIGGER: SKIP NOISE-ONLY UPDATES
-- ============================================================================

CREATE OR REPLACE FUNCTION public.audit_row()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_actor_id TEXT := NULLIF(current_setting('app.actor_id', true), '');
  v_actor_source TEXT := NULLIF(current_setting('app.actor_source', true), '');
  v_before JSONB;
  v_after JSONB;
  v_changed_fields TEXT[];
  v_row_pk TEXT;
BEGIN
  IF TG_OP = 'DELETE' THEN
    v_before := to_jsonb(OLD);
    v_row_pk := to_jsonb(OLD) ->> TG_ARGV[0];
  ELSE
    v_after := to_jsonb(NEW);
    v_row_pk := to_jsonb(NEW) ->> TG_ARGV[0];
  END IF;

  IF TG_OP = 'UPDATE' THEN
    v_before := to_jsonb(OLD);
    -- updated_at is refreshed by set_actor_columns() on every UPDATE and
    -- updated_by only records who touched the row. An UPDATE that changes
    -- nothing else (e.g. an unchanged sync row hit by ON CONFLICT DO
    -- UPDATE) must not produce an audit row -- and must not stop producing
    -- one just because the actor changed.
    SELECT array_agg(n.key ORDER BY n.key)
      INTO v_changed_fields
    FROM jsonb_each(v_after) AS n(key, value)
    WHERE v_before -> n.key IS DISTINCT FROM n.value
      AND n.key NOT IN ('updated_at', 'updated_by');

    IF v_changed_fields IS NULL THEN
      RETURN NULL;
    END IF;
  END IF;

  INSERT INTO public.audit_event (
    actor_id,
    actor_source,
    action,
    table_name,
    row_pk,
    before,
    after,
    changed_fields
  )
  VALUES (
    v_actor_id,
    COALESCE(v_actor_source, 'system'),
    TG_OP,
    TG_TABLE_NAME,
    v_row_pk,
    v_before,
    v_after,
    v_changed_fields
  );

  RETURN NULL;
END;
$$;

COMMENT ON FUNCTION public.audit_row() IS 'AFTER row trigger that records changes into public.audit_event; pass the primary key column as TG_ARGV[0]. UPDATEs whose only changes are updated_at/updated_by are skipped.';

-- ============================================================================
-- 2. AUDIT_EVENT: APPEND-ONLY FOR APPLICATION ROLES
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    REVOKE UPDATE, DELETE ON public.audit_event FROM hyperdrive_role;
    GRANT SELECT ON public.audit_event TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    REVOKE UPDATE, DELETE ON public.audit_event FROM hyperdrive_user;
    GRANT SELECT ON public.audit_event TO hyperdrive_user;
  END IF;

  REVOKE UPDATE, DELETE ON public.audit_event FROM PUBLIC;
END $$;

-- ============================================================================
-- 3. RLS: PUBLIC READS ONLY SEE ACTIVE REVIEWS/EVALUATIONS
-- ============================================================================
-- Known public SELECT policies are recreated with the is_active filter.
-- A generic pass then patches any other non-privileged SELECT policy on
-- professor_review/course_evaluations (both tables carry is_active).
-- Policies for hyperdrive/service roles and non-SELECT policies are left
-- alone so the API can still read/restore inactive rows.

DO $$
BEGIN
  -- professor_review: "Public can read approved professor reviews"
  IF EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'professor_review'
      AND policyname = 'Public can read approved professor reviews'
  ) AND EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'professor_review'
      AND column_name = 'is_active'
  ) THEN
    DROP POLICY "Public can read approved professor reviews" ON public.professor_review;
    CREATE POLICY "Public can read approved professor reviews"
      ON public.professor_review
      FOR SELECT
      TO anon, authenticated
      USING (status = 'approved' AND is_active = TRUE);
  END IF;

  -- course_evaluations: "Anyone can read approved evaluations"
  IF EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'course_evaluations'
      AND policyname = 'Anyone can read approved evaluations'
  ) AND EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'course_evaluations'
      AND column_name = 'is_active'
  ) THEN
    DROP POLICY "Anyone can read approved evaluations" ON public.course_evaluations;
    CREATE POLICY "Anyone can read approved evaluations"
      ON public.course_evaluations
      FOR SELECT
      USING (status = 'approved' AND is_active = TRUE);
  END IF;

  -- professor_review_course has no is_active column of its own; visibility
  -- follows the parent review.
  IF EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'professor_review_course'
      AND policyname = 'Public can read approved professor review courses'
  ) AND EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'professor_review'
      AND column_name = 'is_active'
  ) THEN
    DROP POLICY "Public can read approved professor review courses" ON public.professor_review_course;
    CREATE POLICY "Public can read approved professor review courses"
      ON public.professor_review_course
      FOR SELECT
      TO anon, authenticated
      USING (
        EXISTS (
          SELECT 1
          FROM public.professor_review pr
          WHERE pr.id = professor_review_course.review_id
            AND pr.status = 'approved'
            AND pr.is_active = TRUE
        )
      );
  END IF;
END $$;

DO $$
DECLARE
  r RECORD;
  v_to_clause TEXT;
BEGIN
  DROP TABLE IF EXISTS pg_temp.rls_policies_to_fix_0179;
  CREATE TEMP TABLE rls_policies_to_fix_0179 AS
  SELECT p.tablename, p.policyname, p.permissive, p.roles, p.qual
  FROM pg_policies p
  WHERE p.schemaname = 'public'
    AND p.tablename IN ('professor_review', 'course_evaluations')
    AND p.cmd = 'SELECT'
    AND EXISTS (
      SELECT 1
      FROM information_schema.columns c
      WHERE c.table_schema = 'public'
        AND c.table_name = p.tablename
        AND c.column_name = 'is_active'
    )
    AND NOT (p.roles && ARRAY['hyperdrive_role', 'hyperdrive_user', 'service_role', 'postgres']::name[])
    AND (p.qual IS NULL OR position('is_active' IN p.qual) = 0);

  FOR r IN SELECT * FROM pg_temp.rls_policies_to_fix_0179 ORDER BY tablename, policyname LOOP
    IF r.roles = ARRAY['public']::name[] THEN
      v_to_clause := '';
    ELSE
      SELECT 'TO ' || string_agg(quote_ident(role_name), ', ' ORDER BY ord)
        INTO v_to_clause
      FROM unnest(r.roles) WITH ORDINALITY AS u(role_name, ord);
    END IF;

    EXECUTE format('DROP POLICY %I ON public.%I', r.policyname, r.tablename);
    EXECUTE format(
      'CREATE POLICY %I ON public.%I AS %s FOR SELECT %s USING ((%s) AND is_active = TRUE)',
      r.policyname,
      r.tablename,
      CASE WHEN r.permissive = 'RESTRICTIVE' THEN 'RESTRICTIVE' ELSE 'PERMISSIVE' END,
      v_to_clause,
      COALESCE(r.qual, 'true')
    );
    RAISE NOTICE '0179: added is_active filter to SELECT policy % on public.%', r.policyname, r.tablename;
  END LOOP;

  DROP TABLE pg_temp.rls_policies_to_fix_0179;
END $$;

-- ============================================================================
-- 4. API KEYS: HIGH RATE LIMIT FOR EXISTING ROWS
-- ============================================================================

DO $$
BEGIN
  IF to_regclass('better_auth.apikey') IS NOT NULL
     AND EXISTS (
       SELECT 1 FROM information_schema.columns
       WHERE table_schema = 'better_auth' AND table_name = 'apikey'
         AND column_name = 'rateLimitEnabled'
     )
     AND EXISTS (
       SELECT 1 FROM information_schema.columns
       WHERE table_schema = 'better_auth' AND table_name = 'apikey'
         AND column_name = 'rateLimitMax'
     )
     AND EXISTS (
       SELECT 1 FROM information_schema.columns
       WHERE table_schema = 'better_auth' AND table_name = 'apikey'
         AND column_name = 'rateLimitTimeWindow'
     ) THEN
    UPDATE better_auth.apikey
    SET "rateLimitEnabled" = TRUE,
        "rateLimitMax" = 10000,
        "rateLimitTimeWindow" = 60000
    WHERE "rateLimitEnabled" IS DISTINCT FROM TRUE
       OR "rateLimitMax" IS DISTINCT FROM 10000
       OR "rateLimitTimeWindow" IS DISTINCT FROM 60000;
  END IF;
END $$;

-- ============================================================================
-- 5. SEQUENCES: ONLY-RAISE REPAIR FOR ALL PUBLIC SEQUENCES
-- ============================================================================
-- For every sequence owned by a public table column: lock the table
-- SHARE ROW EXCLUSIVE, read max(column), and advance the sequence only if
-- the next counter-dependent value would collide with existing ids.
-- The current effective next value -- last_value + increment when
-- is_called, otherwise last_value -- is the floor: setval() is never
-- called with a lower target, so a pre-advanced sequence (or one whose
-- table shrank) is preserved instead of rewound to max+1.
-- Sequences with cache > 1 may have values cached in other sessions;
-- setval() cannot rewind those either, and only-raise keeps that safe.
-- Standalone sequences (no owning column) have no max(id) to compare
-- against and are left untouched.

DO $$
DECLARE
  r RECORD;
  v_max_id BIGINT;
  v_last_value BIGINT;
  v_is_called BOOLEAN;
  v_effective_next BIGINT;
  v_needed_next BIGINT;
  v_target_next BIGINT;
BEGIN
  FOR r IN
    SELECT s.sequence_name, s.table_name, s.column_name, s.increment_by, s.max_value, s.type_category
    FROM (
      SELECT DISTINCT ON (seq.oid)
        seq.relname AS sequence_name,
        ref.relname AS table_name,
        att.attname AS column_name,
        ps.seqincrement AS increment_by,
        ps.seqmax AS max_value,
        t.typcategory AS type_category
      FROM pg_class seq
      JOIN pg_namespace nsp ON nsp.oid = seq.relnamespace
      JOIN pg_sequence ps ON ps.seqrelid = seq.oid
      LEFT JOIN pg_depend dep
        ON dep.objid = seq.oid
       AND dep.deptype IN ('a', 'i')
       AND dep.classid = 'pg_class'::regclass
       AND dep.refclassid = 'pg_class'::regclass
      LEFT JOIN pg_class ref
        ON ref.oid = dep.refobjid AND ref.relkind IN ('r', 'p')
      LEFT JOIN pg_attribute att
        ON att.attrelid = ref.oid AND att.attnum = dep.refobjsubid AND att.attnum > 0
      LEFT JOIN pg_type t ON t.oid = att.atttypid
      WHERE nsp.nspname = 'public'
        AND seq.relkind = 'S'
      ORDER BY seq.oid, ref.relname NULLS LAST
    ) s
    ORDER BY s.table_name NULLS LAST, s.sequence_name
  LOOP
    IF r.table_name IS NULL OR r.column_name IS NULL THEN
      RAISE NOTICE '0179: sequence public.% has no owning column; leaving unchanged', r.sequence_name;
      CONTINUE;
    END IF;

    IF r.type_category IS DISTINCT FROM 'N' THEN
      RAISE NOTICE '0179: sequence public.% is not owned by a numeric column; leaving unchanged', r.sequence_name;
      CONTINUE;
    END IF;

    IF r.increment_by IS NULL OR r.increment_by <= 0 THEN
      RAISE NOTICE '0179: sequence public.% has non-positive increment; leaving unchanged', r.sequence_name;
      CONTINUE;
    END IF;

    EXECUTE format('LOCK TABLE public.%I IN SHARE ROW EXCLUSIVE MODE', r.table_name);

    EXECUTE format('SELECT last_value, is_called FROM public.%I', r.sequence_name)
      INTO v_last_value, v_is_called;
    EXECUTE format('SELECT MAX(%I) FROM public.%I', r.column_name, r.table_name)
      INTO v_max_id;

    v_effective_next := CASE WHEN v_is_called THEN v_last_value + r.increment_by ELSE v_last_value END;
    v_needed_next := CASE WHEN v_max_id IS NULL THEN v_effective_next ELSE v_max_id + r.increment_by END;
    v_target_next := GREATEST(v_effective_next, v_needed_next);

    IF v_target_next > v_effective_next THEN
      IF r.max_value IS NOT NULL AND v_target_next > r.max_value THEN
        RAISE WARNING '0179: sequence public.% would exceed its max value; leaving unchanged', r.sequence_name;
      ELSE
        PERFORM setval(format('public.%I', r.sequence_name)::regclass, v_target_next, false);
        RAISE NOTICE '0179: raised sequence public.% to % (max % = %)',
          r.sequence_name, v_target_next, r.table_name, v_max_id;
      END IF;
    END IF;
  END LOOP;
END $$;

COMMIT;

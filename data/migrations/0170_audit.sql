-- 0170_audit.sql
-- Adds an append-only audit trail for the domain catalog and attaches
-- actor/provenance columns to the audited tables.
--
-- Actor context is supplied per transaction by the application:
--   SELECT set_config('app.actor_id', $1, true);
--   SELECT set_config('app.actor_source', $2, true);
-- When the settings are absent or empty, audit rows fall back to a NULL actor
-- and `actor_source = 'system'`, and created_by/updated_by are left untouched.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. AUDIT EVENT TABLE
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.audit_event (
  id BIGSERIAL PRIMARY KEY,
  occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  actor_id TEXT,
  actor_source TEXT NOT NULL DEFAULT 'system',
  action TEXT NOT NULL,
  table_name TEXT NOT NULL,
  row_pk TEXT NOT NULL,
  before JSONB,
  after JSONB,
  changed_fields TEXT[]
);

COMMENT ON TABLE public.audit_event IS 'Append-only audit trail of INSERT/UPDATE/DELETE on domain tables.';
COMMENT ON COLUMN public.audit_event.actor_id IS 'Application actor (user or API key id) from app.actor_id.';
COMMENT ON COLUMN public.audit_event.actor_source IS 'Origin of the change (user, api_key, sync, system).';
COMMENT ON COLUMN public.audit_event.row_pk IS 'Primary key of the affected row, serialized as text.';
COMMENT ON COLUMN public.audit_event.changed_fields IS 'Top-level columns whose value changed on UPDATE.';

CREATE INDEX IF NOT EXISTS audit_event_row_idx
  ON public.audit_event (table_name, row_pk, occurred_at DESC);

CREATE INDEX IF NOT EXISTS audit_event_actor_idx
  ON public.audit_event (actor_id, occurred_at DESC);

-- ============================================================================
-- 2. AUDIT TRIGGER FUNCTION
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
    SELECT array_agg(n.key ORDER BY n.key)
      INTO v_changed_fields
    FROM jsonb_each(v_after) AS n(key, value)
    WHERE v_before -> n.key IS DISTINCT FROM n.value;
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

COMMENT ON FUNCTION public.audit_row() IS 'AFTER row trigger that records changes into public.audit_event; pass the primary key column as TG_ARGV[0].';

-- ============================================================================
-- 3. ACTOR COLUMNS + BEFORE TRIGGER
-- ============================================================================

CREATE OR REPLACE FUNCTION public.set_actor_columns()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
DECLARE
  v_actor_id TEXT := NULLIF(current_setting('app.actor_id', true), '');
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF v_actor_id IS NOT NULL THEN
      NEW.created_by := v_actor_id;
    END IF;
  ELSIF TG_OP = 'UPDATE' THEN
    IF v_actor_id IS NOT NULL THEN
      NEW.updated_by := v_actor_id;
    END IF;
    NEW.updated_at := now();
  END IF;

  RETURN NEW;
END;
$$;

COMMENT ON FUNCTION public.set_actor_columns() IS 'BEFORE trigger that stamps created_by/updated_by from app.actor_id and refreshes updated_at.';

-- ============================================================================
-- 4. ATTACH AUDIT TRIGGERS TO DOMAIN TABLES
-- ============================================================================

DO $$
DECLARE
  v_table TEXT;
  v_tables TEXT[] := ARRAY[
    'country',
    'university',
    'campus',
    'academic_unit',
    'academic_modality',
    'academic_term',
    'academic_unit_campus',
    'study_plan',
    'study_plan_campus',
    'study_plan_level',
    'course',
    'study_plan_level_course',
    'course_relation',
    'course_offering',
    'course_offering_group',
    'course_offering_group_professor',
    'course_offering_meeting',
    'professor',
    'room'
  ];
BEGIN
  FOREACH v_table IN ARRAY v_tables LOOP
    EXECUTE format(
      'ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS created_by TEXT',
      v_table
    );
    EXECUTE format(
      'ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS updated_by TEXT',
      v_table
    );

    EXECUTE format(
      'DROP TRIGGER IF EXISTS %I ON public.%I',
      v_table || '_actor',
      v_table
    );
    EXECUTE format(
      'CREATE TRIGGER %I BEFORE INSERT OR UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.set_actor_columns()',
      v_table || '_actor',
      v_table
    );

    EXECUTE format(
      'DROP TRIGGER IF EXISTS %I ON public.%I',
      v_table || '_audit',
      v_table
    );
    EXECUTE format(
      'CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.audit_row(''id'')',
      v_table || '_audit',
      v_table
    );
  END LOOP;
END $$;

-- ============================================================================
-- 5. PERMISSIONS
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.audit_event TO hyperdrive_role;
    GRANT USAGE, SELECT ON SEQUENCE public.audit_event_id_seq TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.audit_event TO hyperdrive_user;
    GRANT USAGE, SELECT ON SEQUENCE public.audit_event_id_seq TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_user;
  END IF;
END $$;

COMMIT;

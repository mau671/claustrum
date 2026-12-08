-- 0173_room_term_event_lifecycle.sql
-- Give rooms and academic term events the same lifecycle/audit contract as the
-- rest of the catalog: soft delete, actor columns, audit triggers and (for
-- events) a natural key that makes POST idempotent/restorable.
--
-- Rooms already have a natural key (campus_id, building, number). Term events
-- are unique by (academic_term_id, type, name); the production dataset has no
-- duplicates for that key.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. LIFECYCLE + AUDIT COLUMNS
-- ============================================================================

ALTER TABLE public.room
  ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS created_by TEXT,
  ADD COLUMN IF NOT EXISTS updated_by TEXT;

ALTER TABLE public.academic_term_event
  ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS created_by TEXT,
  ADD COLUMN IF NOT EXISTS updated_by TEXT;

-- ============================================================================
-- 2. INVARIANTS
-- ============================================================================

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.room'::regclass
      AND conname = 'room_active_deactivated_at_chk'
  ) THEN
    ALTER TABLE public.room
      ADD CONSTRAINT room_active_deactivated_at_chk
      CHECK ((is_active) = (deactivated_at IS NULL)) NOT VALID;
  END IF;
  ALTER TABLE public.room VALIDATE CONSTRAINT room_active_deactivated_at_chk;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.academic_term_event'::regclass
      AND conname = 'academic_term_event_active_deactivated_at_chk'
  ) THEN
    ALTER TABLE public.academic_term_event
      ADD CONSTRAINT academic_term_event_active_deactivated_at_chk
      CHECK ((is_active) = (deactivated_at IS NULL)) NOT VALID;
  END IF;
  ALTER TABLE public.academic_term_event
    VALIDATE CONSTRAINT academic_term_event_active_deactivated_at_chk;
END $$;

-- ============================================================================
-- 3. NATURAL KEY FOR TERM EVENTS
-- ============================================================================

DO $$
DECLARE
  v_duplicates TEXT;
BEGIN
  SELECT string_agg(
           format('%s/%s/%s (x%s)', academic_term_id, type, name, duplicate_count),
           ', '
         )
    INTO v_duplicates
  FROM (
    SELECT academic_term_id, type, name, count(*) AS duplicate_count
    FROM public.academic_term_event
    GROUP BY academic_term_id, type, name
    HAVING count(*) > 1
  ) dupes;

  IF v_duplicates IS NOT NULL THEN
    RAISE EXCEPTION
      'Cannot add a natural key to public.academic_term_event: duplicate (term, type, name) values exist: %. Resolve them before re-running 0173.',
      v_duplicates;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname = 'public'
      AND indexname = 'academic_term_event_term_type_name_key'
  ) THEN
    CREATE UNIQUE INDEX academic_term_event_term_type_name_key
      ON public.academic_term_event (academic_term_id, type, name);
  END IF;
END $$;

-- ============================================================================
-- 4. ACTOR + AUDIT TRIGGERS
-- ============================================================================

DO $$
DECLARE
  v_table TEXT;
BEGIN
  FOREACH v_table IN ARRAY ARRAY['room', 'academic_term_event']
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

    IF NOT EXISTS (
      SELECT 1 FROM pg_trigger
      WHERE tgrelid = format('public.%I', v_table)::regclass
        AND tgname = v_table || '_audit'
    ) THEN
      EXECUTE format(
        'CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON public.%I
         FOR EACH ROW EXECUTE FUNCTION public.audit_row(''id'')',
        v_table || '_audit',
        v_table
      );
    END IF;
  END LOOP;
END $$;

-- ============================================================================
-- 5. GRANTS
-- ============================================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.room TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.academic_term_event TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.room TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.academic_term_event TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_user;
  END IF;
END $$;

COMMIT;

-- 0174_lookup_lifecycle_audit.sql
-- Close the last catalog audit gap: the lookup tables (group_type, course_type,
-- academic_degree) already had is_active but no deactivated_at, actor columns
-- or audit trigger. They are written by the offering/catalog import through the
-- API, so they must follow the same lifecycle contract.

BEGIN;

SET LOCAL lock_timeout = '5s';

DO $$
DECLARE
  v_table TEXT;
BEGIN
  FOREACH v_table IN ARRAY ARRAY['group_type', 'course_type', 'academic_degree']
  LOOP
    EXECUTE format(
      'ALTER TABLE public.%I
         ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ,
         ADD COLUMN IF NOT EXISTS created_by TEXT,
         ADD COLUMN IF NOT EXISTS updated_by TEXT',
      v_table
    );

    IF NOT EXISTS (
      SELECT 1 FROM pg_constraint
      WHERE conrelid = format('public.%I', v_table)::regclass
        AND conname = v_table || '_active_deactivated_at_chk'
    ) THEN
      EXECUTE format(
        'ALTER TABLE public.%I
           ADD CONSTRAINT %I CHECK ((is_active) = (deactivated_at IS NULL)) NOT VALID',
        v_table,
        v_table || '_active_deactivated_at_chk'
      );
    END IF;
    EXECUTE format(
      'ALTER TABLE public.%I VALIDATE CONSTRAINT %I',
      v_table,
      v_table || '_active_deactivated_at_chk'
    );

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
         FOR EACH ROW EXECUTE FUNCTION public.audit_row(''code'')',
        v_table || '_audit',
        v_table
      );
    END IF;
  END LOOP;
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.group_type TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course_type TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.academic_degree TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.group_type TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course_type TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.academic_degree TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.audit_row() TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.set_actor_columns() TO hyperdrive_user;
  END IF;
END $$;

COMMIT;

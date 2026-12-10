-- 0182_academic_term_canonical_label.sql
-- Makes public.academic_term.display_name canonical and self-maintaining:
-- "<year> - <academic_modality.name> <period_number>" (e.g.
-- "2026 - VERANO 1"). The column is kept (existing SQL functions/views may
-- still return it internally), but the API no longer exposes it.
--
-- A BEFORE INSERT OR UPDATE trigger always recomputes display_name from the
-- structured columns, so callers may omit it or pass any value. Existing
-- rows are normalized to the same format in this migration.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. TRIGGER FUNCTION
-- ============================================================================

CREATE OR REPLACE FUNCTION public.trigger_set_academic_term_display_name()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_modality_name TEXT;
BEGIN
  SELECT am.name
    INTO v_modality_name
    FROM public.academic_modality AS am
   WHERE am.id = NEW.academic_modality_id;

  IF v_modality_name IS NOT NULL THEN
    NEW.display_name := NEW.year::TEXT || ' - ' || v_modality_name || ' ' || NEW.period_number::TEXT;
  END IF;

  RETURN NEW;
END;
$$;

COMMENT ON FUNCTION public.trigger_set_academic_term_display_name()
  IS 'BEFORE trigger function that sets academic_term.display_name to the canonical label "<year> - <academic_modality.name> <period_number>".';

-- ============================================================================
-- 2. TRIGGER
-- ============================================================================

DROP TRIGGER IF EXISTS set_academic_term_display_name ON public.academic_term;

CREATE TRIGGER set_academic_term_display_name
  BEFORE INSERT OR UPDATE ON public.academic_term
  FOR EACH ROW
  EXECUTE FUNCTION public.trigger_set_academic_term_display_name();

-- ============================================================================
-- 3. NORMALIZE EXISTING ROWS
-- ============================================================================

UPDATE public.academic_term AS term
   SET display_name = term.year::TEXT || ' - ' || am.name || ' ' || term.period_number::TEXT
  FROM public.academic_modality AS am
 WHERE am.id = term.academic_modality_id
   AND term.display_name <> (term.year::TEXT || ' - ' || am.name || ' ' || term.period_number::TEXT);

COMMENT ON COLUMN public.academic_term.display_name
  IS 'Canonical stored label: "<year> - <academic_modality.name> <period_number>" (e.g. "2026 - VERANO 1"). Maintained by the set_academic_term_display_name trigger; not exposed by the API.';

COMMIT;

-- 0186_contract_notnull_uniques_triggers.sql
-- Multi-university CONTRACT phase (clean cut):
--   * university_id NOT NULL (safe validated-check pattern) on academic_modality,
--     course, professor, schedule_equivalence_placeholder_course; slug NOT NULL.
--   * Composite uniques replace global single-column uniques:
--       campus(university_id, code), academic_unit(university_id, code),
--       course(university_id, code), professor(university_id, full_name),
--       academic_modality(university_id, code), university(slug),
--       placeholder(university_id, study_plan_id, course_code, ilike) NULLS NOT DISTINCT.
--   * user_study_plan is deliberately UNRESTRICTED beyond its existing
--     UNIQUE(user_id, study_plan_id, campus_id): several active plans per user
--     are allowed (multi-career / multi-university). NO one-active index.
--   * assert_same_university triggers on every cross-university relation +
--     university_id immutability guards on owning tables.
--   * NO university_id on academic_term (derives via academic_modality, whose
--     row is per-university; the (modality, year, period) UK already scopes it)
--     and NO new column on professor_stats (1:1 derived from professor).
--
-- PRECONDITIONS (checked in-file; aborts safely):
--   P1 Zero NULLs in the five NOT NULL targets.  P2 No duplicate slugs.
--
-- LOCK RISK:
--   ADD CHECK NOT VALID + VALIDATE ... SHARE UPDATE EXCLUSIVE scan (concurrent
--                                        DML allowed); SET NOT NULL then is
--                                        metadata-only (PG12+ validated check).
--   CREATE UNIQUE INDEX (plain) ...... SHARE lock blocks writes during build.
--                                        Catalog tables are small. PRODUCTION
--                                        VARIANT for large copies: build indexes
--                                        with CREATE UNIQUE INDEX CONCURRENTLY
--                                        *manually* (outside any transaction,
--                                        because scripts/migrate.ts wraps files
--                                        in BEGIN..COMMIT where CONCURRENTLY is
--                                        illegal), then apply the USING INDEX +
--                                        DROP-old steps. A failed concurrent
--                                        build leaves an INVALID index: drop it
--                                        (DROP INDEX CONCURRENTLY) before retry.
--
-- REVERSIBILITY: NOT NULL drops are trivial; UK swaps are reversible only while
-- no colliding cross-university rows exist (by design they will). Forward-fix.
--
-- POST-APPLICATION VERIFICATION QUERIES: see footer.

BEGIN;
SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. PRECONDITIONS
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM public.academic_modality WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.course WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.professor WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.schedule_equivalence_placeholder_course WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.university WHERE slug IS NULL) THEN
    RAISE EXCEPTION '0186 PRECONDITION P1 FAILED: NULLs remain in NOT NULL targets. Re-run 0183/0184 backfills first.';
  END IF;
  IF EXISTS (SELECT 1 FROM public.university GROUP BY slug HAVING count(*) > 1) THEN
    RAISE EXCEPTION '0186 PRECONDITION P2 FAILED: duplicate university.slug values exist.';
  END IF;
END $$;

-- ============================================================================
-- 2. NOT NULL via validated-check pattern (no full-scan rewrite at SET time)
-- ============================================================================
DO $$
DECLARE
  r RECORD;
BEGIN
  FOR r IN SELECT * FROM (VALUES
    ('public.academic_modality', 'university_id', 'academic_modality_university_id_nn'),
    ('public.course', 'university_id', 'course_university_id_nn'),
    ('public.professor', 'university_id', 'professor_university_id_nn'),
    ('public.schedule_equivalence_placeholder_course', 'university_id', 'schedule_placeholder_university_id_nn'),
    ('public.university', 'slug', 'university_slug_nn')
  ) AS t(tbl, col, con) LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = r.con AND conrelid = r.tbl::regclass) THEN
      EXECUTE format('ALTER TABLE %s ADD CONSTRAINT %I CHECK (%I IS NOT NULL) NOT VALID', r.tbl, r.con, r.col);
    END IF;
    EXECUTE format('ALTER TABLE %s VALIDATE CONSTRAINT %I', r.tbl, r.con);
    EXECUTE format('ALTER TABLE %s ALTER COLUMN %I SET NOT NULL', r.tbl, r.col);
    EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', r.tbl, r.con);
  END LOOP;
END $$;

-- ============================================================================
-- 3. COMPOSITE UNIQUES via index + ADD CONSTRAINT USING INDEX, then drop globals
--    (exact legacy constraint names verified against the catalog)
-- ============================================================================
CREATE UNIQUE INDEX IF NOT EXISTS ux_campus_university_code_key
  ON public.campus (university_id, code);
CREATE UNIQUE INDEX IF NOT EXISTS ux_academic_unit_university_code_key
  ON public.academic_unit (university_id, code);
CREATE UNIQUE INDEX IF NOT EXISTS ux_course_university_code_key
  ON public.course (university_id, code);
CREATE UNIQUE INDEX IF NOT EXISTS ux_professor_university_full_name_key
  ON public.professor (university_id, full_name);
CREATE UNIQUE INDEX IF NOT EXISTS ux_academic_modality_university_code_key
  ON public.academic_modality (university_id, code);
CREATE UNIQUE INDEX IF NOT EXISTS ux_university_slug_key
  ON public.university (slug);

ALTER TABLE public.campus DROP CONSTRAINT IF EXISTS campus_code_key;
ALTER TABLE public.campus
  ADD CONSTRAINT campus_university_code_key UNIQUE USING INDEX ux_campus_university_code_key;
ALTER TABLE public.academic_unit DROP CONSTRAINT IF EXISTS academic_unit_code_key;
ALTER TABLE public.academic_unit
  ADD CONSTRAINT academic_unit_university_code_key UNIQUE USING INDEX ux_academic_unit_university_code_key;
ALTER TABLE public.course DROP CONSTRAINT IF EXISTS course_code_key;
ALTER TABLE public.course
  ADD CONSTRAINT course_university_code_key UNIQUE USING INDEX ux_course_university_code_key;
ALTER TABLE public.professor DROP CONSTRAINT IF EXISTS professor_full_name_key;
ALTER TABLE public.professor
  ADD CONSTRAINT professor_university_full_name_key UNIQUE USING INDEX ux_professor_university_full_name_key;
ALTER TABLE public.academic_modality DROP CONSTRAINT IF EXISTS academic_modality_code_key;
ALTER TABLE public.academic_modality
  ADD CONSTRAINT academic_modality_university_code_key UNIQUE USING INDEX ux_academic_modality_university_code_key;
ALTER TABLE public.university
  ADD CONSTRAINT university_slug_key UNIQUE USING INDEX ux_university_slug_key;

-- Placeholder rules: identity includes NULLs (global rule = study_plan_id NULL;
-- pattern rule = course_code NULL), so NULLS NOT DISTINCT is required for
-- duplicate global/pattern rules within a university to collide.
CREATE UNIQUE INDEX IF NOT EXISTS sep_university_rule_uidx
  ON public.schedule_equivalence_placeholder_course (
    university_id,
    study_plan_id,
    course_code,
    course_name_ilike_pattern
  ) NULLS NOT DISTINCT;
ALTER TABLE public.schedule_equivalence_placeholder_course
  DROP CONSTRAINT IF EXISTS schedule_equivalence_placeholder_course_course_code_key;
-- (index-only uniqueness: identity spans nullable rule columns; the match_check
--  (course_code OR pattern NOT NULL) still applies.)

-- ============================================================================
-- 4. assert_same_university trigger functions
--    Convention: fetch each parent's university by PK; raise ERRCODE 23514 only
--    when BOTH sides resolve and differ (missing parents are left to the FK).
--    SECURITY INVOKER + search_path pinned, matching 0182's trigger style.
-- ============================================================================
CREATE OR REPLACE FUNCTION public.trg_assert_same_university_academic_unit_campus()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v1 BIGINT; v2 BIGINT;
BEGIN
  SELECT university_id INTO v1 FROM public.academic_unit WHERE id = NEW.academic_unit_id;
  SELECT university_id INTO v2 FROM public.campus WHERE id = NEW.campus_id;
  IF v1 IS NOT NULL AND v2 IS NOT NULL AND v1 <> v2 THEN
    RAISE EXCEPTION 'academic_unit_campus cruza universidades: unidad=% sede=%', v1, v2 USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_study_plan_campus()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v1 BIGINT; v2 BIGINT;
BEGIN
  SELECT au.university_id INTO v1
  FROM public.study_plan sp JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  WHERE sp.id = NEW.study_plan_id;
  SELECT university_id INTO v2 FROM public.campus WHERE id = NEW.campus_id;
  IF v1 IS NOT NULL AND v2 IS NOT NULL AND v1 <> v2 THEN
    RAISE EXCEPTION 'study_plan_campus cruza universidades: plan=% sede=%', v1, v2 USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_study_plan_modality()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v1 BIGINT; v2 BIGINT;
BEGIN
  SELECT university_id INTO v1 FROM public.academic_unit WHERE id = NEW.academic_unit_id;
  SELECT university_id INTO v2 FROM public.academic_modality WHERE id = NEW.academic_modality_id;
  IF v1 IS NOT NULL AND v2 IS NOT NULL AND v1 <> v2 THEN
    RAISE EXCEPTION 'study_plan cruza universidades: unidad=% modalidad=%', v1, v2 USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_course_relation()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_plan BIGINT; v_from BIGINT; v_to BIGINT;
BEGIN
  SELECT au.university_id INTO v_plan
  FROM public.study_plan sp JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  WHERE sp.id = NEW.study_plan_id;
  SELECT university_id INTO v_from FROM public.course WHERE id = NEW.from_course_id;
  SELECT university_id INTO v_to FROM public.course WHERE id = NEW.to_course_id;
  IF v_plan IS NOT NULL AND v_from IS NOT NULL AND v_plan <> v_from THEN
    RAISE EXCEPTION 'course_relation cruza universidades: plan=% curso_origen=%', v_plan, v_from USING ERRCODE = '23514';
  END IF;
  IF v_plan IS NOT NULL AND v_to IS NOT NULL AND v_plan <> v_to THEN
    RAISE EXCEPTION 'course_relation cruza universidades: plan=% curso_destino=%', v_plan, v_to USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_course_offering()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_course BIGINT; v_campus BIGINT; v_unit BIGINT; v_term BIGINT;
BEGIN
  SELECT university_id INTO v_course FROM public.course WHERE id = NEW.course_id;
  SELECT university_id INTO v_campus FROM public.campus WHERE id = NEW.campus_id;
  SELECT university_id INTO v_unit FROM public.academic_unit WHERE id = NEW.academic_unit_id;
  SELECT am.university_id INTO v_term
  FROM public.academic_term at_ JOIN public.academic_modality am ON am.id = at_.academic_modality_id
  WHERE at_.id = NEW.academic_term_id;
  IF v_course IS NOT NULL AND v_campus IS NOT NULL AND v_course <> v_campus THEN
    RAISE EXCEPTION 'course_offering cruza universidades: curso=% sede=%', v_course, v_campus USING ERRCODE = '23514';
  END IF;
  IF v_course IS NOT NULL AND v_unit IS NOT NULL AND v_course <> v_unit THEN
    RAISE EXCEPTION 'course_offering cruza universidades: curso=% unidad=%', v_course, v_unit USING ERRCODE = '23514';
  END IF;
  IF v_course IS NOT NULL AND v_term IS NOT NULL AND v_course <> v_term THEN
    RAISE EXCEPTION 'course_offering cruza universidades: curso=% periodo=%', v_course, v_term USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_cogp()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_prof BIGINT; v_course BIGINT;
BEGIN
  SELECT university_id INTO v_prof FROM public.professor WHERE id = NEW.professor_id;
  SELECT c.university_id INTO v_course
  FROM public.course_offering_group cog
  JOIN public.course_offering co ON co.id = cog.course_offering_id
  JOIN public.course c ON c.id = co.course_id
  WHERE cog.id = NEW.course_offering_group_id;
  IF v_prof IS NOT NULL AND v_course IS NOT NULL AND v_prof <> v_course THEN
    RAISE EXCEPTION 'course_offering_group_professor cruza universidades: profesor=% curso=%', v_prof, v_course USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_professor_review()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_prof BIGINT; v_term BIGINT;
BEGIN
  SELECT university_id INTO v_prof FROM public.professor WHERE id = NEW.professor_id;
  IF NEW.academic_term_id IS NOT NULL THEN
    SELECT am.university_id INTO v_term
    FROM public.academic_term at_ JOIN public.academic_modality am ON am.id = at_.academic_modality_id
    WHERE at_.id = NEW.academic_term_id;
  END IF;
  IF v_prof IS NOT NULL AND v_term IS NOT NULL AND v_prof <> v_term THEN
    RAISE EXCEPTION 'professor_review cruza universidades: profesor=% periodo=%', v_prof, v_term USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_professor_review_course()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_prof BIGINT; v_course BIGINT;
BEGIN
  SELECT p.university_id INTO v_prof
  FROM public.professor_review pr JOIN public.professor p ON p.id = pr.professor_id
  WHERE pr.id = NEW.review_id;
  SELECT university_id INTO v_course FROM public.course WHERE id = NEW.course_id;
  IF v_prof IS NOT NULL AND v_course IS NOT NULL AND v_prof <> v_course THEN
    RAISE EXCEPTION 'professor_review_course cruza universidades: profesor=% curso=%', v_prof, v_course USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_student_course_record()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_course BIGINT; v_plan BIGINT; v_term BIGINT;
BEGIN
  SELECT university_id INTO v_course FROM public.course WHERE id = NEW.course_id;
  SELECT au.university_id INTO v_plan
  FROM public.study_plan sp JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  WHERE sp.id = NEW.study_plan_id;
  IF NEW.academic_term_id IS NOT NULL THEN
    SELECT am.university_id INTO v_term
    FROM public.academic_term at_ JOIN public.academic_modality am ON am.id = at_.academic_modality_id
    WHERE at_.id = NEW.academic_term_id;
  END IF;
  IF v_course IS NOT NULL AND v_plan IS NOT NULL AND v_course <> v_plan THEN
    RAISE EXCEPTION 'student_course_record cruza universidades: curso=% plan=%', v_course, v_plan USING ERRCODE = '23514';
  END IF;
  IF v_course IS NOT NULL AND v_term IS NOT NULL AND v_course <> v_term THEN
    RAISE EXCEPTION 'student_course_record cruza universidades: curso=% periodo=%', v_course, v_term USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_saved_schedule_item()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_term BIGINT; v_course BIGINT;
BEGIN
  SELECT am.university_id INTO v_term
  FROM public.saved_schedule ss
  JOIN public.academic_term at_ ON at_.id = ss.academic_term_id
  JOIN public.academic_modality am ON am.id = at_.academic_modality_id
  WHERE ss.id = NEW.saved_schedule_id;
  SELECT c.university_id INTO v_course
  FROM public.course_offering_group cog
  JOIN public.course_offering co ON co.id = cog.course_offering_id
  JOIN public.course c ON c.id = co.course_id
  WHERE cog.id = NEW.course_offering_group_id;
  IF v_term IS NOT NULL AND v_course IS NOT NULL AND v_term <> v_course THEN
    RAISE EXCEPTION 'saved_schedule_item cruza universidades: periodo=% curso=%', v_term, v_course USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_placeholder()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_plan BIGINT;
BEGIN
  IF NEW.study_plan_id IS NOT NULL THEN
    SELECT au.university_id INTO v_plan
    FROM public.study_plan sp JOIN public.academic_unit au ON au.id = sp.academic_unit_id
    WHERE sp.id = NEW.study_plan_id;
    IF v_plan IS NOT NULL AND NEW.university_id IS NOT NULL AND v_plan <> NEW.university_id THEN
      RAISE EXCEPTION 'schedule_equivalence_placeholder_course cruza universidades: regla=% plan=%', NEW.university_id, v_plan USING ERRCODE = '23514';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_user_study_plan()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_plan BIGINT; v_campus BIGINT;
BEGIN
  SELECT au.university_id INTO v_plan
  FROM public.study_plan sp JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  WHERE sp.id = NEW.study_plan_id;
  SELECT university_id INTO v_campus FROM public.campus WHERE id = NEW.campus_id;
  IF v_plan IS NOT NULL AND v_campus IS NOT NULL AND v_plan <> v_campus THEN
    RAISE EXCEPTION 'user_study_plan cruza universidades: plan=% sede=%', v_plan, v_campus USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_assert_same_university_course_evaluations()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_course BIGINT; v_prof BIGINT; v_term BIGINT;
BEGIN
  SELECT university_id INTO v_course FROM public.course WHERE id = NEW.course_id;
  IF NEW.professor_id IS NOT NULL THEN
    SELECT university_id INTO v_prof FROM public.professor WHERE id = NEW.professor_id;
  END IF;
  IF NEW.term_id IS NOT NULL THEN
    SELECT am.university_id INTO v_term
    FROM public.academic_term at_ JOIN public.academic_modality am ON am.id = at_.academic_modality_id
    WHERE at_.id = NEW.term_id;
  END IF;
  IF v_course IS NOT NULL AND v_prof IS NOT NULL AND v_course <> v_prof THEN
    RAISE EXCEPTION 'course_evaluations cruza universidades: curso=% profesor=%', v_course, v_prof USING ERRCODE = '23514';
  END IF;
  IF v_course IS NOT NULL AND v_term IS NOT NULL AND v_course <> v_term THEN
    RAISE EXCEPTION 'course_evaluations cruza universidades: curso=% periodo=%', v_course, v_term USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.trg_prevent_university_id_change()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
BEGIN
  IF OLD.university_id IS DISTINCT FROM NEW.university_id THEN
    RAISE EXCEPTION 'No se permite cambiar university_id en % (fila %): % -> %', TG_TABLE_NAME, OLD.id, OLD.university_id, NEW.university_id USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;

-- ============================================================================
-- 5. ATTACH TRIGGERS (DROP IF EXISTS + CREATE; UPDATE OF only relevant cols)
-- ============================================================================
DROP TRIGGER IF EXISTS trg_assert_same_university_academic_unit_campus ON public.academic_unit_campus;
CREATE TRIGGER trg_assert_same_university_academic_unit_campus
  BEFORE INSERT OR UPDATE OF academic_unit_id, campus_id ON public.academic_unit_campus
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_academic_unit_campus();

DROP TRIGGER IF EXISTS trg_assert_same_university_study_plan_campus ON public.study_plan_campus;
CREATE TRIGGER trg_assert_same_university_study_plan_campus
  BEFORE INSERT OR UPDATE OF study_plan_id, campus_id ON public.study_plan_campus
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_study_plan_campus();

DROP TRIGGER IF EXISTS trg_assert_same_university_study_plan_modality ON public.study_plan;
CREATE TRIGGER trg_assert_same_university_study_plan_modality
  BEFORE INSERT OR UPDATE OF academic_unit_id, academic_modality_id ON public.study_plan
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_study_plan_modality();

DROP TRIGGER IF EXISTS trg_assert_same_university_course_relation ON public.course_relation;
CREATE TRIGGER trg_assert_same_university_course_relation
  BEFORE INSERT OR UPDATE OF study_plan_id, from_course_id, to_course_id ON public.course_relation
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_course_relation();

DROP TRIGGER IF EXISTS trg_assert_same_university_course_offering ON public.course_offering;
CREATE TRIGGER trg_assert_same_university_course_offering
  BEFORE INSERT OR UPDATE OF course_id, campus_id, academic_unit_id, academic_term_id ON public.course_offering
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_course_offering();

DROP TRIGGER IF EXISTS trg_assert_same_university_cogp ON public.course_offering_group_professor;
CREATE TRIGGER trg_assert_same_university_cogp
  BEFORE INSERT OR UPDATE OF course_offering_group_id, professor_id ON public.course_offering_group_professor
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_cogp();

DROP TRIGGER IF EXISTS trg_assert_same_university_professor_review ON public.professor_review;
CREATE TRIGGER trg_assert_same_university_professor_review
  BEFORE INSERT OR UPDATE OF professor_id, academic_term_id ON public.professor_review
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_professor_review();

DROP TRIGGER IF EXISTS trg_assert_same_university_professor_review_course ON public.professor_review_course;
CREATE TRIGGER trg_assert_same_university_professor_review_course
  BEFORE INSERT OR UPDATE OF review_id, course_id ON public.professor_review_course
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_professor_review_course();

DROP TRIGGER IF EXISTS trg_assert_same_university_student_course_record ON public.student_course_record;
CREATE TRIGGER trg_assert_same_university_student_course_record
  BEFORE INSERT OR UPDATE OF study_plan_id, course_id, academic_term_id ON public.student_course_record
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_student_course_record();

DROP TRIGGER IF EXISTS trg_assert_same_university_saved_schedule_item ON public.saved_schedule_item;
CREATE TRIGGER trg_assert_same_university_saved_schedule_item
  BEFORE INSERT OR UPDATE OF saved_schedule_id, course_offering_group_id ON public.saved_schedule_item
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_saved_schedule_item();

DROP TRIGGER IF EXISTS trg_assert_same_university_placeholder ON public.schedule_equivalence_placeholder_course;
CREATE TRIGGER trg_assert_same_university_placeholder
  BEFORE INSERT OR UPDATE OF university_id, study_plan_id ON public.schedule_equivalence_placeholder_course
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_placeholder();

DROP TRIGGER IF EXISTS trg_assert_same_university_user_study_plan ON public.user_study_plan;
CREATE TRIGGER trg_assert_same_university_user_study_plan
  BEFORE INSERT OR UPDATE OF study_plan_id, campus_id ON public.user_study_plan
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_user_study_plan();

DROP TRIGGER IF EXISTS trg_assert_same_university_course_evaluations ON public.course_evaluations;
CREATE TRIGGER trg_assert_same_university_course_evaluations
  BEFORE INSERT OR UPDATE OF course_id, professor_id, term_id ON public.course_evaluations
  FOR EACH ROW EXECUTE FUNCTION public.trg_assert_same_university_course_evaluations();

DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['campus','academic_unit','academic_modality','course','professor','schedule_equivalence_placeholder_course'] LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS trg_prevent_university_id_change_%1$s ON public.%1$s', t);
    EXECUTE format(
      'CREATE TRIGGER trg_prevent_university_id_change_%1$s BEFORE UPDATE OF university_id ON public.%1$s FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_university_id_change()', t);
  END LOOP;
END $$;

-- ============================================================================
-- 6. VERIFY historical cleanliness (triggers only guard new writes)
-- ============================================================================
DO $$
DECLARE v_bad BIGINT;
BEGIN
  SELECT count(*) INTO v_bad FROM public.academic_unit_campus x
  JOIN public.academic_unit au ON au.id = x.academic_unit_id
  JOIN public.campus cp ON cp.id = x.campus_id
  WHERE au.university_id <> cp.university_id;
  IF v_bad > 0 THEN RAISE EXCEPTION '0186 VERIFY FAILED: % academic_unit_campus rows cross universities.', v_bad; END IF;

  SELECT count(*) INTO v_bad FROM public.course_offering co
  JOIN public.course c ON c.id = co.course_id
  JOIN public.campus cp ON cp.id = co.campus_id
  WHERE c.university_id <> cp.university_id;
  IF v_bad > 0 THEN RAISE EXCEPTION '0186 VERIFY FAILED: % course_offering rows cross universities (course vs campus).', v_bad; END IF;

  SELECT count(*) INTO v_bad FROM public.study_plan sp
  JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  JOIN public.academic_modality am ON am.id = sp.academic_modality_id
  WHERE au.university_id <> am.university_id;
  IF v_bad > 0 THEN RAISE EXCEPTION '0186 VERIFY FAILED: % study_plan rows cross universities (unit vs modality).', v_bad; END IF;
END $$;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT column_name, is_nullable FROM information_schema.columns
--     WHERE table_name IN ('course','professor','academic_modality') AND column_name='university_id';
--   SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
--     WHERE conrelid IN ('public.course'::regclass,'public.professor'::regclass,'public.campus'::regclass)
--       AND contype='u';  -- expect (university_id, ...) composites, globals gone
--   SELECT indexname FROM pg_indexes WHERE indexname IN
--     ('sep_university_rule_uidx','user_university_one_main_uidx','user_university_carnet_uidx');
--   -- cross-tenant insert must fail (rolled-back tx with one unit + other-uni campus)
-- ============================================================================

-- 0185_expand_university_columns.sql
-- Sequencing note (post-merge renumbering): this refactor originally lived at
-- 0183-0188; the remote development branch landed its own
-- 0183_professor_reviews_pagination.sql and
-- 0184_professor_review_summary_single_pass.sql first, so the refactor now runs
-- 0185-0190 on top of them. 0189 reconciles its RPC bodies against those two.
-- Multi-university EXPAND phase (part 1): nullable university_id ownership
-- columns on academic_modality, course, professor and
-- schedule_equivalence_placeholder_course; safe backfills; validated FKs;
-- supporting indexes; campus.main.
--
-- PRECONDITIONS (verified in-file; aborts before DDL if violated):
--   P1. Exactly one university with short_name='ITCR' exists (0172 UNIQUE).
--   P2. No course/professor/modality is linked to >1 university through its
--       derivation path (would make the backfill ambiguous).
--   P3. Orphan rows (no derivation path) can only be filled when the
--       university table contains exactly one row total (today's ITCR-only
--       reality). Otherwise this RAISES listing unresolved ids for triage.
--
-- LOCK RISK BY STATEMENT:
--   ADD COLUMN (nullable, no default) .. ACCESS EXCLUSIVE, metadata-only, brief.
--   campus.main NOT NULL DEFAULT false . ACCESS EXCLUSIVE but PG11+ fast-default
--                                        (no rewrite).
--   Backfill UPDATEs ................... ROW EXCLUSIVE (catalog tables are small).
--   ADD FK NOT VALID + VALIDATE ........ VALIDATE takes SHARE UPDATE EXCLUSIVE
--                                        (concurrent DML allowed).
--   CREATE INDEX (plain) ............... SHARE lock during build. The runner
--                                        (scripts/migrate.ts) wraps each file in
--                                        BEGIN..COMMIT, so CONCURRENTLY cannot run
--                                        inside this file; catalog tables are small.
--   SET LOCAL lock_timeout='5s' fails fast instead of queueing behind long txs.
--
-- REVERSIBILITY: before 0188 this is fully reversible (drop FKs/indexes/columns).
-- Backfills are idempotent (WHERE university_id IS NULL) and resolve ITCR by
-- short_name, never by hardcoded id.
--
-- POST-APPLICATION VERIFICATION QUERIES: see footer.

BEGIN;
SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. EXPAND COLUMNS (nullable; NOT NULL lands in 0188 after backfill proofs)
-- ============================================================================
ALTER TABLE public.academic_modality
  ADD COLUMN IF NOT EXISTS university_id BIGINT;

ALTER TABLE public.course
  ADD COLUMN IF NOT EXISTS university_id BIGINT;

ALTER TABLE public.professor
  ADD COLUMN IF NOT EXISTS university_id BIGINT;

ALTER TABLE public.schedule_equivalence_placeholder_course
  ADD COLUMN IF NOT EXISTS university_id BIGINT;

ALTER TABLE public.campus
  ADD COLUMN IF NOT EXISTS main BOOLEAN NOT NULL DEFAULT false;

COMMENT ON COLUMN public.academic_modality.university_id IS 'Owning university (added 0185; NOT NULL in 0188). Modalities are per-university catalog rows.';
COMMENT ON COLUMN public.course.university_id IS 'Owning university (added 0185; NOT NULL in 0188). Course codes are unique only within a university.';
COMMENT ON COLUMN public.professor.university_id IS 'Owning university (added 0185; NOT NULL in 0188). Full names are unique only within a university.';
COMMENT ON COLUMN public.schedule_equivalence_placeholder_course.university_id IS 'Owning university (added 0185; NOT NULL in 0188). Placeholder rules are per-university even when study_plan_id IS NULL (global rule).';
COMMENT ON COLUMN public.campus.main IS 'True for the university''s main campuses (consumed by the web as the replacement for hardcoded MAIN_CAMPUS_CODES={AL,CA,LM,SC,SJ}). Several campuses per university may be main; intentionally NO one-main unique constraint.';

-- ============================================================================
-- 2. BACKFILL GUARDS + BACKFILLS
--    Derivation paths (all end at academic_unit.university_id or campus):
--      course    -> study_plan_level_course -> study_plan_level -> study_plan -> academic_unit
--      professor -> course_offering_group_professor -> course_offering_group
--                   -> course_offering -> campus
--      modality  -> academic_term -> course_offering -> campus
--      placeholder -> study_plan (if set) else course.code (if unique-match) else fallback
--    Orphan fallback: ITCR id, only when university has exactly 1 row total.
-- ============================================================================
DO $$
DECLARE
  v_itcr_id BIGINT;
  v_uni_count BIGINT;
  v_fallback_id BIGINT;
  v_bad BIGINT;
  v_examples TEXT;
BEGIN
  SELECT id INTO v_itcr_id FROM public.university WHERE short_name = 'ITCR';
  IF v_itcr_id IS NULL THEN
    RAISE EXCEPTION '0185 PRECONDITION P1 FAILED: no university with short_name=ITCR; cannot resolve backfill target.';
  END IF;

  SELECT count(*) INTO v_uni_count FROM public.university;
  v_fallback_id := CASE WHEN v_uni_count = 1 THEN v_itcr_id ELSE NULL END;
  RAISE NOTICE '0185: ITCR university_id=%, total universities=%, orphan fallback=%',
    v_itcr_id, v_uni_count, COALESCE(v_fallback_id::TEXT, '(none - orphans will abort)');

  -- P2a: courses linked to >1 university
  SELECT count(*), string_agg(course_id::TEXT, ',' ORDER BY course_id)
    INTO v_bad, v_examples
  FROM (
    SELECT c.id AS course_id
    FROM public.course c
    JOIN public.study_plan_level_course splc ON splc.course_id = c.id
    JOIN public.study_plan_level spl ON spl.id = splc.study_plan_level_id
    JOIN public.study_plan sp ON sp.id = spl.study_plan_id
    JOIN public.academic_unit au ON au.id = sp.academic_unit_id
    GROUP BY c.id
    HAVING count(DISTINCT au.university_id) > 1
  ) ambiguous;
  IF v_bad > 0 THEN
    RAISE EXCEPTION '0185 PRECONDITION P2 FAILED: % course(s) linked to multiple universities (ids: %). Resolve manually before re-running.', v_bad, left(v_examples, 500);
  END IF;

  -- P2b: professors linked to >1 university (via offering campuses)
  SELECT count(*), string_agg(professor_id::TEXT, ',' ORDER BY professor_id)
    INTO v_bad, v_examples
  FROM (
    SELECT p.id AS professor_id
    FROM public.professor p
    JOIN public.course_offering_group_professor cogp ON cogp.professor_id = p.id
    JOIN public.course_offering_group cog ON cog.id = cogp.course_offering_group_id
    JOIN public.course_offering co ON co.id = cog.course_offering_id
    JOIN public.campus cp ON cp.id = co.campus_id
    GROUP BY p.id
    HAVING count(DISTINCT cp.university_id) > 1
  ) ambiguous;
  IF v_bad > 0 THEN
    RAISE EXCEPTION '0185 PRECONDITION P2 FAILED: % professor(s) linked to multiple universities (ids: %).', v_bad, left(v_examples, 500);
  END IF;

  -- P2c: modalities linked to >1 university (via terms -> offerings -> campus)
  SELECT count(*), string_agg(modality_id::TEXT, ',' ORDER BY modality_id)
    INTO v_bad, v_examples
  FROM (
    SELECT am.id AS modality_id
    FROM public.academic_modality am
    JOIN public.academic_term at_ ON at_.academic_modality_id = am.id
    JOIN public.course_offering co ON co.academic_term_id = at_.id
    JOIN public.campus cp ON cp.id = co.campus_id
    GROUP BY am.id
    HAVING count(DISTINCT cp.university_id) > 1
  ) ambiguous;
  IF v_bad > 0 THEN
    RAISE EXCEPTION '0185 PRECONDITION P2 FAILED: % modality(ies) linked to multiple universities (ids: %).', v_bad, left(v_examples, 500);
  END IF;

  -- --- course backfill ---
  WITH linked AS (
    SELECT c.id AS course_id, min(au.university_id) AS university_id
    FROM public.course c
    JOIN public.study_plan_level_course splc ON splc.course_id = c.id
    JOIN public.study_plan_level spl ON spl.id = splc.study_plan_level_id
    JOIN public.study_plan sp ON sp.id = spl.study_plan_id
    JOIN public.academic_unit au ON au.id = sp.academic_unit_id
    GROUP BY c.id
  )
  UPDATE public.course c
  SET university_id = linked.university_id
  FROM linked
  WHERE c.id = linked.course_id AND c.university_id IS NULL;
  IF v_fallback_id IS NOT NULL THEN
    UPDATE public.course SET university_id = v_fallback_id WHERE university_id IS NULL;
  END IF;
  IF EXISTS (SELECT 1 FROM public.course WHERE university_id IS NULL) THEN
    SELECT count(*), string_agg(id::TEXT, ',' ORDER BY id) INTO v_bad, v_examples
    FROM public.course WHERE university_id IS NULL;
    RAISE EXCEPTION '0185: % course(s) have no resolvable university (ids: %). Fallback requires exactly one university row; assign manually then re-run.', v_bad, left(v_examples, 500);
  END IF;

  -- --- professor backfill ---
  WITH linked AS (
    SELECT p.id AS professor_id, min(cp.university_id) AS university_id
    FROM public.professor p
    JOIN public.course_offering_group_professor cogp ON cogp.professor_id = p.id
    JOIN public.course_offering_group cog ON cog.id = cogp.course_offering_group_id
    JOIN public.course_offering co ON co.id = cog.course_offering_id
    JOIN public.campus cp ON cp.id = co.campus_id
    GROUP BY p.id
  )
  UPDATE public.professor p
  SET university_id = linked.university_id
  FROM linked
  WHERE p.id = linked.professor_id AND p.university_id IS NULL;
  IF v_fallback_id IS NOT NULL THEN
    UPDATE public.professor SET university_id = v_fallback_id WHERE university_id IS NULL;
  END IF;
  IF EXISTS (SELECT 1 FROM public.professor WHERE university_id IS NULL) THEN
    SELECT count(*), string_agg(id::TEXT, ',' ORDER BY id) INTO v_bad, v_examples
    FROM public.professor WHERE university_id IS NULL;
    RAISE EXCEPTION '0185: % professor(s) have no resolvable university (ids: %).', v_bad, left(v_examples, 500);
  END IF;

  -- --- academic_modality backfill ---
  WITH linked AS (
    SELECT am.id AS modality_id, min(cp.university_id) AS university_id
    FROM public.academic_modality am
    JOIN public.academic_term at_ ON at_.academic_modality_id = am.id
    JOIN public.course_offering co ON co.academic_term_id = at_.id
    JOIN public.campus cp ON cp.id = co.campus_id
    GROUP BY am.id
  )
  UPDATE public.academic_modality am
  SET university_id = linked.university_id
  FROM linked
  WHERE am.id = linked.modality_id AND am.university_id IS NULL;
  IF v_fallback_id IS NOT NULL THEN
    UPDATE public.academic_modality SET university_id = v_fallback_id WHERE university_id IS NULL;
  END IF;
  IF EXISTS (SELECT 1 FROM public.academic_modality WHERE university_id IS NULL) THEN
    RAISE EXCEPTION '0185: academic_modality rows remain without university_id; fallback unavailable (multiple universities). Assign manually then re-run.';
  END IF;

  -- --- placeholder backfill (course.university_id already filled above) ---
  UPDATE public.schedule_equivalence_placeholder_course sep
  SET university_id = au.university_id
  FROM public.study_plan sp
  JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  WHERE sep.study_plan_id = sp.id AND sep.university_id IS NULL;

  UPDATE public.schedule_equivalence_placeholder_course sep
  SET university_id = c.university_id
  FROM public.course c
  WHERE sep.course_code = c.code AND sep.university_id IS NULL
    AND NOT EXISTS (
      SELECT 1 FROM public.course c2
      WHERE c2.code = sep.course_code AND c2.university_id IS DISTINCT FROM c.university_id
    );
  IF v_fallback_id IS NOT NULL THEN
    UPDATE public.schedule_equivalence_placeholder_course
    SET university_id = v_fallback_id WHERE university_id IS NULL;
  END IF;
  IF EXISTS (SELECT 1 FROM public.schedule_equivalence_placeholder_course WHERE university_id IS NULL) THEN
    RAISE EXCEPTION '0185: placeholder rule(s) remain without university_id (ambiguous course_code or no ITCR fallback). Resolve manually then re-run.';
  END IF;

  -- --- campus.main backfill (ITCR main campuses, resolved by short_name join) ---
  UPDATE public.campus cp
  SET main = true
  FROM public.university u
  WHERE cp.university_id = u.id
    AND u.short_name = 'ITCR'
    AND cp.code IN ('AL','CA','LM','SC','SJ')
    AND cp.main = false;
END $$;

-- ============================================================================
-- 3. FOREIGN KEYS: NOT VALID then VALIDATE (no write stall during validation)
-- ============================================================================
DO $$
DECLARE
  r RECORD;
BEGIN
  FOR r IN SELECT * FROM (VALUES
    ('public.academic_modality', 'academic_modality_university_id_fkey'),
    ('public.course', 'course_university_id_fkey'),
    ('public.professor', 'professor_university_id_fkey'),
    ('public.schedule_equivalence_placeholder_course', 'schedule_equivalence_placeholder_course_university_id_fkey')
  ) AS t(tbl, con) LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = r.con AND conrelid = r.tbl::regclass) THEN
      EXECUTE format('ALTER TABLE %s ADD CONSTRAINT %I FOREIGN KEY (university_id) REFERENCES public.university(id) ON DELETE RESTRICT ON UPDATE CASCADE NOT VALID', r.tbl, r.con);
    END IF;
    EXECUTE format('ALTER TABLE %s VALIDATE CONSTRAINT %I', r.tbl, r.con);
  END LOOP;
END $$;

-- ============================================================================
-- 4. SUPPORTING INDEXES (FK indexes + scoped-query support)
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_course_university_id
  ON public.course (university_id);
CREATE INDEX IF NOT EXISTS idx_professor_university_id
  ON public.professor (university_id);
CREATE INDEX IF NOT EXISTS idx_academic_modality_university_id
  ON public.academic_modality (university_id);
CREATE INDEX IF NOT EXISTS idx_sep_university_active_plan
  ON public.schedule_equivalence_placeholder_course (university_id, is_active, study_plan_id);

-- ============================================================================
-- 5. VERIFY (raises and rolls back the whole file if inconsistent)
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM public.course WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.professor WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.academic_modality WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.schedule_equivalence_placeholder_course WHERE university_id IS NULL) THEN
    RAISE EXCEPTION '0185 VERIFY FAILED: NULL university_id remains after backfill.';
  END IF;
END $$;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT count(*) FILTER (WHERE university_id IS NULL) FROM public.course;
--   SELECT count(*) FILTER (WHERE university_id IS NULL) FROM public.professor;
--   SELECT count(*) AS itcr_main_campuses FROM public.campus cp
--     JOIN public.university u ON u.id = cp.university_id
--     WHERE u.short_name = 'ITCR' AND cp.main;
--   SELECT conname, convalidated FROM pg_constraint WHERE conname LIKE '%university_id_fkey';
-- ============================================================================

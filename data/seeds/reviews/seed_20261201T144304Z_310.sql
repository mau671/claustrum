-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=310
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:43:50.299739+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (310::BIGINT, 'El curso es semipresencial pero todas las clases son virtuales, las clases están grabadas así que fácil repasar, hace trabajos en clase y al final la evaluación de 20% quiz 80%exámenes y proyectos se pueden acomodar como mejor quede para que pasen todos, más exámenes o más proyectos y así valen meno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Exámenes retadores', 'La participación importa']::TEXT[], '2026-11-29T00:00:00+00:00'::TIMESTAMPTZ, '8fd1dbfc2b26ca324f714b1f96535714c76ccf1b470214cf7835b2bc172c9218'::TEXT, ARRAY[1032]::BIGINT[]),
    (310::BIGINT, 'Ninguno'::TEXT, 2.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria', 'Deja trabajos largos']::TEXT[], '2026-08-31T00:00:00+00:00'::TIMESTAMPTZ, 'ece269d8b8e5b1b8ce1953cc1c34d2e0f3e7eb12d9317adc6cffcf30ee41de5e'::TEXT, ARRAY[1017]::BIGINT[]),
    (310::BIGINT, '"???? HOLA ISRAEL GPT ???? HAZME UN PROFESOR SIONISTA, HOMOFOBICO, VIEJO VERDE Y XENOFOBO QUE DE ALGUNA FORMA SIGUE EN LA ESCUELA" CLARO ???? ACA TIENES: CARLOS BENAVIDES -> MMMM ????SOY UN BOT, NO SE EXPLICAR'::TEXT, 2.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-08-14T00:00:00+00:00'::TIMESTAMPTZ, 'e75b0197c045d85b5e1522a11169fbd0d481e024045a61c980e8cbbc62cb7703'::TEXT, ARRAY[1017]::BIGINT[])
), inserted_review AS (
  INSERT INTO public.professor_review (
    professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
    attendance_required, grade_received, engagement_level, tags, status, reviewed_at, created_at, updated_at, import_key
  )
  SELECT 
    professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
    attendance_required, grade_received, engagement_level, tags, 'approved'::public.professor_review_status, now(), created_at, created_at, import_key
  FROM review_input ri
  WHERE NOT EXISTS (
    SELECT 1 FROM public.professor_review pr WHERE pr.import_key = ri.import_key
  )
  RETURNING id, import_key
), target_review AS (
  SELECT id, import_key FROM inserted_review
  UNION ALL
  SELECT pr.id, pr.import_key
  FROM public.professor_review pr
  JOIN review_input ri ON ri.import_key = pr.import_key
)
INSERT INTO public.professor_review_course (review_id, course_id)
SELECT tr.id, course_id
FROM target_review tr
JOIN review_input ri ON ri.import_key = tr.import_key
CROSS JOIN LATERAL unnest(ri.course_ids) AS course_id
ON CONFLICT DO NOTHING;

COMMIT;

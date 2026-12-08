-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=206
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:25:53.587107+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (206::BIGINT, 'Explica super bien, ayuda demasiado, y aunque la dificultad de lo que se ve en clase es bastante alta, los examenes son bastante similares. Eso si, tiene que practicar bastante por su cuenta, a mi me costó pero la profe ayuda también, es muy cómica y cae bien. Sientese al frente porque habla bajo'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, '3b75120955dc02a1ee8ca07362639d8733bacdfa1d53ee42e65c2fa05f166cc6'::TEXT, ARRAY[604]::BIGINT[]),
    (206::BIGINT, 'Lo mejor que puede existir para llevar física, hoy y siempre, si entendí y pasé, todo gracias a la profe. Usted va a la clase, ve la teoría por encima y el resto del tiempo es hacer ejercicios, los quizzes suelen ser complicados, y califica algo duro, pero es completamente lograble. Recomiendo 100%'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchos exámenes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, '725f2e381d5c99e1288775ad7b00953e84d85faeb9c1d73591ff8b1385b514f4'::TEXT, ARRAY[604]::BIGINT[])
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

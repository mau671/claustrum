-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=554
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:27:20.601889+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (554::BIGINT, 'muy buen profesor, ayuda a que uno aprenda y hace lo posible para ayudar. así parezca muy serio si ud hace las cosas bien él le ayudará lo más posible. con hacer las libretas bien, estudiar y hacer un buen trabajo en el laboratorio ya con eso tendrá una buena nota asegurada'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Aspectos de calificación claros', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-08T00:00:00+00:00'::TIMESTAMPTZ, 'd51ea8c915f668f9816516408b2314b0ee643adf538f18640dff273c41f99d33'::TEXT, ARRAY[1433, 2738]::BIGINT[]),
    (554::BIGINT, 'Muy buena nota la verdad, al inicio parece un señor amargado pero es muy chill la verdad, parece super estricto pero si hace como a el le gusta todo bien, hasta deja entregar cosas tarde. Hizo una comida compartida al final, todo lindo es. Explica super bien y ayuda. Definitivamente el mejor, lo amo'::TEXT, 8.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, 'e9c59370b668a86739fe5ddf491a506dbd670e7b29e5612d25b022df10eb91ab'::TEXT, ARRAY[1433, 2738]::BIGINT[]),
    (554::BIGINT, 'Sinceramente, es una lástima que para lo mucho que sabe, trate tan mal a los estudiantes. Muchas veces su forma de hablar es humillante, ha hecho llorar a personas y además se cree superior, no acepta cuando se equivoca y ni siquiera le gusta que le hagan preguntas, para que lo tengan en cuenta :)'::TEXT, 4.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('10','')::SMALLINT, NULL::SMALLINT, ARRAY['Exámenes retadores']::TEXT[], '2026-04-16T00:00:00+00:00'::TIMESTAMPTZ, '6c2784c2a927e23a712c6a3446ffd3b072d73f789a18fb5d1cce2ce813800d1a'::TEXT, ARRAY[613, 2738]::BIGINT[])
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

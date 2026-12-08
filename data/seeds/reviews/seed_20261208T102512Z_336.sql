-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=336
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:20.094465+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (336::BIGINT, 'Un profesor que sabe enseñar, todo se le entiene claro y se nota que su verdadera preocupacion a lo largo del curso es que todos los estudiantes aprendan, no agrega dificultad innesesaria al curso, mas bien gracias a ssu gran trabajo a la hora de dar los temas resulta facil el curso.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Clases largas', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, 'a6624e768efb935f48675aab0a21922de31c36b6b3bccb90127544b8d801a094'::TEXT, ARRAY[1035]::BIGINT[]),
    (336::BIGINT, 'Es bueno. Ya no deja proyectos por la IA, toda la evaluación se centra en exámenes y lecturas semanales. Los exámenes tienen puntos extra pero los exámenes se tienen que responder de manera muy específica.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Requiere mucha lectura', 'Da crédito extra']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '19647850061ddb821dde770ea73fdbcefb55ebb284a24bb63b36e4317ad4daf3'::TEXT, ARRAY[1035]::BIGINT[])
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

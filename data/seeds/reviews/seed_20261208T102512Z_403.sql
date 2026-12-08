-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=403
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:35.942219+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (403::BIGINT, 'El profesor como tal no es muy bueno, sus clases son confusas y se la pasa con la presentación, se siente algo vago a la hora de explicar. Cree que todo es básico. El curso es interesante, algo pesado sobretodo por el proyecto final. El profe da instrucciones vagas y los exámenes son confusos.'::TEXT, 6.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Clase fácil', 'Asistencia obligatoria', 'Brinda apoyo']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '0bbc7ec68842c954797e6188bf77c29cef90661d89a648913a875135da26e210'::TEXT, ARRAY[1304]::BIGINT[]),
    (403::BIGINT, 'Profe bueno, logra explicar los criterios de evaluación y la materia satisfactoriamente. A veces cuesta un poco entenderlo pero eso es algo subjetivo, pero siempre se muestra abierto a resolver cualquier duda . Este curso en específico demanda mucho tiempo y trabajo en equipo. Esforzarse es clave'::TEXT, 8.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['La participación importa', 'Deja trabajos largos', 'Muchos proyectos grupales']::TEXT[], '2026-06-16T00:00:00+00:00'::TIMESTAMPTZ, 'dca0f43aede8c621b743ef91597c9c1e379d5fba8218503a2a1cdd5ca384c686'::TEXT, ARRAY[3050]::BIGINT[])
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

-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=481
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:45.885315+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (481::BIGINT, 'Al principio de las clases era un poco desordenada en la pizarra pero si uno habla con ella se ordena mucho mejor y deja de correr tanto al explicar, explica súper bien, califica justo y sus trabajos o quices ayudan mucho a estudiar, además de que son en pareja y sencillos.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Brinda apoyo', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, 'd31b841d775473446b654e0ceace4bd594de28722f994995c79240b1cd648630'::TEXT, ARRAY[634]::BIGINT[]),
    (481::BIGINT, 'Es super paciente, divertida y explica maravilloso, mientras usted ponga atención fijo le va a ir bien. Se necesita practicar porque la materia lo requiere pero las prácticas de ella lo hacen aún más sencillo'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-08-16T00:00:00+00:00'::TIMESTAMPTZ, '60e2329b612f45e72a93ef791589a8e441d43ff3d4969387babe125d94cc5b7e'::TEXT, ARRAY[634]::BIGINT[]),
    (481::BIGINT, 'La profe es un amor de persona, se nota que le interesa que el estudiante entienda. Califica super suave y deja muchas prácticas. Lo único malo: es un poco desordenada con la pizarra.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-07-22T00:00:00+00:00'::TIMESTAMPTZ, 'daefb0edfc5a04ae591458e97df556f9d5ced1ace551b3e255573db4a39d4de3'::TEXT, ARRAY[634]::BIGINT[]),
    (481::BIGINT, 'La profesora enseña muy bien la materia, intenta que los estudiantes la ayuden participando en clase, pero no terminó de enseñar todo lo que entraba en el examen, enviaba en los resúmenes para examen lo que no se vio, también nos cuidó en un examen y ayudaba con las respuestas'::TEXT, 8.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'La participación importa', 'Brinda apoyo']::TEXT[], '2026-07-14T00:00:00+00:00'::TIMESTAMPTZ, '3b2804e7e8b4389ed162cfcd82fb771146d7b3f29e1092c6c8abd3d7ea9a7e33'::TEXT, ARRAY[1057]::BIGINT[])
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

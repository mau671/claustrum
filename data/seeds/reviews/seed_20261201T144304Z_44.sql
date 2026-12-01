-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=44
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:43:10.110935+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (44::BIGINT, 'Sus clases se basan en él hablando por cuatro horas, muchas veces se siente como si estuviera dando lo mismo una y otra vez. Deja demasiadas tareas y no es muy claro a la hora de dar retroalimentación, pero es un curso que se pasa fácil, solo hay que hacer las cosas como él las pide.'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Asistencia obligatoria', 'Deja trabajos largos']::TEXT[], '2026-11-26T00:00:00+00:00'::TIMESTAMPTZ, '210a05847ba563974ddd3267dad2bab107acfa808e81c07fcc82c6b1bc76a740'::TEXT, ARRAY[2442]::BIGINT[]),
    (44::BIGINT, 'Nunca se hizo nada en clase, literal solo era sentarse por horas a escucharlo. Así que puede aprovechar ese tiempo para hacer algo de otros curso. Y escoja bien a su grupo de proyecto!! Por favor ????'::TEXT, 8.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Clases largas', 'Deja trabajos largos']::TEXT[], '2026-11-25T00:00:00+00:00'::TIMESTAMPTZ, 'dc44ac315c721e968fce06b1d868294b58c4bd00bca4a466f67be13000662375'::TEXT, ARRAY[2442]::BIGINT[]),
    (44::BIGINT, 'No se aprende nada el proyecto exije más que un TFG y solo adoctrina'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchas tareas', 'Exámenes retadores']::TEXT[], '2026-11-20T00:00:00+00:00'::TIMESTAMPTZ, '99370265f13e898752d1b9dc55bb01715e73d1873941aa4148f566de3869edeb'::TEXT, ARRAY[2412]::BIGINT[]),
    (44::BIGINT, 'El mejor profe del mundo'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2026-11-17T00:00:00+00:00'::TIMESTAMPTZ, '1e21ab4d2fbe3c7581fc50ad89492c9efa126e9f4216ff31f304c6705e567c9e'::TEXT, ARRAY[2438]::BIGINT[]),
    (44::BIGINT, 'Califica duro y no se aprende ni un pelo'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('60','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clase fácil', 'Muchas tareas']::TEXT[], '2026-11-07T00:00:00+00:00'::TIMESTAMPTZ, 'b0ae5126ce162782ae29d38db885f799f7bde055e750539f8ed43b0a7360550f'::TEXT, ARRAY[2412]::BIGINT[]),
    (44::BIGINT, 'Es buena introducción a la carrera si lo que quieres es salirte de ella'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('50','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2026-08-31T00:00:00+00:00'::TIMESTAMPTZ, '82dd1f025dd47901812553638032ed23ac80122e7324a2b502ddc5dca9f8564c'::TEXT, ARRAY[2438]::BIGINT[]),
    (44::BIGINT, 'Ninguno'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('20','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clase fácil']::TEXT[], '2026-08-04T00:00:00+00:00'::TIMESTAMPTZ, 'de12b66113e4cb80b30383959f5125f92ba6524607f39464cb93d37790dc77c5'::TEXT, ARRAY[99]::BIGINT[]),
    (44::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-08-04T00:00:00+00:00'::TIMESTAMPTZ, 'bb6e8ba755add69381c770c3f36c164e93c811f7d95b779f79c338b285660a5a'::TEXT, ARRAY[2438]::BIGINT[]),
    (44::BIGINT, 'cursos facil de pasar en todos da exactamente la misma materia, solo habla de él mismo y quiere hacerse amigo de todos'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-07-20T00:00:00+00:00'::TIMESTAMPTZ, 'd0ec6f6a23df8d52df5b6ff86e3fcca5c5e9fc7a2f32b5791a5262d144997eee'::TEXT, ARRAY[99]::BIGINT[])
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

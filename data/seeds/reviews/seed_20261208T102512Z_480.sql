-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=480
-- TEC-DATA-META years=2020,2021,2022,2023,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:44.653586+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (480::BIGINT, 'Un pacho las clases con el profe, no sabía si estaba en clase de mate o de artes plásticas, jajaja. Pasé con 100; da mucho crédito extra. Si tiene oportunidad de llevar con él, ¡¿QUÉ ESPERA?!'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Da crédito extra', 'Clases excelentes']::TEXT[], '2026-12-07T00:00:00+00:00'::TIMESTAMPTZ, '3008b0ba02565beb834d5097a1de95d4a320dc33971c912c5e11a17771c3dcbf'::TEXT, ARRAY[563]::BIGINT[]),
    (480::BIGINT, 'El mejor profe que he tenido'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Respetado por los estudiantes', 'Brinda apoyo']::TEXT[], '2026-07-21T00:00:00+00:00'::TIMESTAMPTZ, '5c4941982dae698b6ddcd9841ce83ed6088cd6c070fda542b75aa19d6e6830b3'::TEXT, ARRAY[2439]::BIGINT[]),
    (480::BIGINT, 'Ninguno'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Muchas tareas', 'Da crédito extra']::TEXT[], '2026-07-13T00:00:00+00:00'::TIMESTAMPTZ, '8b5609fd7c44303f76484f14240f2ec5d91ae7b37bda10088becc45be22b2ccd'::TEXT, ARRAY[563]::BIGINT[]),
    (480::BIGINT, 'Si usted realmente quiere aprender, es alguien responsable y disfruta de las matemáticas, MATRICULE CON MARCIAL. Le va a ayudar a entender todos los temas de manera práctica por medio de analogías, muchas tareas y un montón de chistes. El mejor profe que he tenido en la vida (no estoy exagerando).'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da crédito extra', 'Clases excelentes']::TEXT[], '2026-07-03T00:00:00+00:00'::TIMESTAMPTZ, '40f10eb4adcaaf862c0c1554e6e0982bdd64d24762ab25ec72a323450a49d15a'::TEXT, ARRAY[563]::BIGINT[]),
    (480::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da crédito extra', 'Clases excelentes']::TEXT[], '2026-07-01T00:00:00+00:00'::TIMESTAMPTZ, 'a506d1c7d896e53a9fe4404d719c8341f885fa7ff16c79157831dbe3c79b99d1'::TEXT, ARRAY[1018, 2439, 563]::BIGINT[]),
    (480::BIGINT, 'Es un muy buen profesor, aunque mande muchísimas tareas vale la pena.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Muchas tareas']::TEXT[], '2023-06-23T00:00:00+00:00'::TIMESTAMPTZ, '8c6b32a619455a6c76844db60b76d649f9710ff6a3d5554d1c3522be1906acfd'::TEXT, ARRAY[563]::BIGINT[]),
    (480::BIGINT, 'Es la persona mas amable y divertida del Tec, deja muchos ejercicios pero busca que sus estudiantes aprendan y se diviertan y le gusta que hagan todo en orden sus estudiantes'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Muchas tareas', 'Respetado por los estudiantes']::TEXT[], '2023-04-07T00:00:00+00:00'::TIMESTAMPTZ, '2b88671553ae3a81582de1e90af5256cd974d85d62e23da82f5574be6e27e8d2'::TEXT, ARRAY[563]::BIGINT[]),
    (480::BIGINT, 'Es el mejor profe de mate y yo creo que de todo el TEC, sus clases son súper entretenidas, explica todo bien y con ejemplos que lo ayudan a uno a entender mejor, y si tiene que explicar muchas veces hasta que se entienda, lo va a hacer, deja bastantes trabajos pero son muy entretenidos de hacer.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Inspirador', 'Clases excelentes']::TEXT[], '2022-01-31T00:00:00+00:00'::TIMESTAMPTZ, '41868ceb4f4fbfe0fcd7fe20257328b1f5eb56456f3e638e70ec669ab5de4287'::TEXT, ARRAY[1018, 2439, 563]::BIGINT[]),
    (480::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2021-07-20T00:00:00+00:00'::TIMESTAMPTZ, '7d1181c098f57233900dfbde2b5c5bd9a9a4ca73e17ae279b72c0ef6a1c5ecac'::TEXT, ARRAY[605, 2444]::BIGINT[]),
    (480::BIGINT, 'DEL TEC, POR LEJOS EL MEJOR PROFE'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Asistencia obligatoria', 'Respetado por los estudiantes']::TEXT[], '2020-01-10T00:00:00+00:00'::TIMESTAMPTZ, '498fd5d2e5fc3da6950e0e85987362bd260fa821f93e2a2249958b28dc28059c'::TEXT, ARRAY[605, 2444]::BIGINT[])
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

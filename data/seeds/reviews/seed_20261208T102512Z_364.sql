-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=364
-- TEC-DATA-META years=2023,2024,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:29.816603+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (364::BIGINT, 'Explica muy bien y vacila mucho. Sus quizzes no son tan complicados pero mejor estudien la materia. Dura mucho calificando todo pero es lo de menos.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'La participación importa', 'Clases largas']::TEXT[], '2026-12-02T00:00:00+00:00'::TIMESTAMPTZ, 'd5f253e64d919130c74466b58951268ea591f2184ded803f34d841ebc08bc1dc'::TEXT, ARRAY[613]::BIGINT[]),
    (364::BIGINT, 'Él tiene una manera de ser un poco vacilona por lo que siempre van a tener espacio para reír. Se preocupa por que todos entiendan y aclara con tranquilidad cualquier inquietud que se presente antes, durante o después de la clase.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Aspectos de calificación claros', 'Tomaría su clase nuevamente']::TEXT[], '2026-02-20T00:00:00+00:00'::TIMESTAMPTZ, 'df0f10f1ce06363ac40522b6f07322c2c17b6cb0b52f41efb1bfd971feed408d'::TEXT, ARRAY[567]::BIGINT[]),
    (364::BIGINT, 'Muy buena persona y ayuda bastante (responde muy bien las consultas que uno le haga), pero para Python le falta bastante, mas por ser profesor de Química y no especializarse en ello. Hacer bien las tareas y ponerle en el primer examen para pasar con lo minino. Por aquello regalo una tarea extra(OJO)'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Clases largas', 'Da crédito extra']::TEXT[], '2024-06-24T00:00:00+00:00'::TIMESTAMPTZ, 'e656ad8af6f734ef99b82ea0bb63ca620ec3dc52fe171e7843ab55e014b767c3'::TEXT, ARRAY[1184]::BIGINT[]),
    (364::BIGINT, 'El profe es amigable, solo que a veces se le olvidan cosas por explicar y por eso las clases se alargan al final. Al preguntarle, es bastante claro y dedicado. Al final de semestre, tarde un poco a dar las notas finales.'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-20T00:00:00+00:00'::TIMESTAMPTZ, '473983ce09ab4e37977d475eea22d0c88c72f2038a4579679f20813661bc464a'::TEXT, ARRAY[567]::BIGINT[]),
    (364::BIGINT, 'Curioso que diera progra, pero es muy amable y muy tranquilo, solo que sus clases son un poco aburridas, se pasa con las tareas pero con buenos porcentajes y exámenes decentes, entonces es fácil pasar taller.'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-19T00:00:00+00:00'::TIMESTAMPTZ, '5a8372cd8fad0cdd7ab0399c91fa06231808fca9ceaf36e9879fca11fd477f79'::TEXT, ARRAY[1184]::BIGINT[]),
    (364::BIGINT, 'El profesor posee una forma muy amena de dar la clase. Es muy claro y colaborativo con todos los trabajos del curso. Además, considero que califica relativamente tranquilo, pero sin ser regalado ni injusto.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Aspectos de calificación claros', 'Clases excelentes']::TEXT[], '2024-06-18T00:00:00+00:00'::TIMESTAMPTZ, 'd49cb387b0f177e80c44b695cc07736c3414bca02c954581bf489fa907f8d295'::TEXT, ARRAY[567]::BIGINT[]),
    (364::BIGINT, 'Califica justo, ayuda al estudiante siempre que uno lo necesite, es comprensivo e incluso puede llegar a ser divertido, pues se presta para repetir los experimentos que realiza en su mesa cuando son divertidos.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Aspectos de calificación claros', 'Tomaría su clase nuevamente']::TEXT[], '2024-06-13T00:00:00+00:00'::TIMESTAMPTZ, '4e388498f8c03433ac6b7a54505aface9a1878ff6d6a2c8886804567d6909f1e'::TEXT, ARRAY[567]::BIGINT[]),
    (364::BIGINT, 'La verdad no sé por qué este profe terminó dando progra en constru, pero la verdad es un profe excelente y doy de que en química también. Las evaluaciones son demasiado fáciles y es muy sencillo pasar con él. 100% recomendado para cualquier curso'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Asistencia obligatoria', 'Clases largas']::TEXT[], '2024-06-05T00:00:00+00:00'::TIMESTAMPTZ, 'c2ee1ed6f91e66eea91d1bcc1cc17c55d1a3bea76e1e576d4462a0c8b3ae556d'::TEXT, ARRAY[1184, 1244, 4225, 374]::BIGINT[]),
    (364::BIGINT, 'Pasar el curso con él es super fácil, intenta enseñar todo lo necesario, aunque a veces se enreda un poco y pierde mucho tiempo, entonces si tiene un curso justo después tiene que correr. Pero es excelente, si puede matricule con él.'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Clases largas', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2023-06-14T00:00:00+00:00'::TIMESTAMPTZ, '54abf8c3c2d347f3d580ba58dec39028edb6270fe0d2fb78d6de162eb395ee91'::TEXT, ARRAY[567]::BIGINT[]),
    (364::BIGINT, 'El profe es excelente, las prácticas son muy sencillas con él, explica claro como hacer todo y ayuda con los cálculos. No califica duro, sus quices son fáciles si se sabe bien los términos. Es muy comprensivo, si ocupa ayuda pídala sin miedo. Si diera lab de química II matricularía con él sin dudar.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Brinda apoyo', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2023-06-01T00:00:00+00:00'::TIMESTAMPTZ, 'dcaeb37a7add4d5a01813ad172390d3e76bdd2c582c08cfbb2cd20521acb0d9a'::TEXT, ARRAY[567]::BIGINT[])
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

-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=229
-- TEC-DATA-META years=2023,2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:43:39.184079+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (229::BIGINT, 'Explica muy bien. Califica justo, no regala puntos pero tampoco califica duro. Es estricto con las evaluaciones en el sentido que no va a negociar mucho para mejorar alguna nota, se apega mucho a la rúbrica.'::TEXT, 4.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Tomaría su clase nuevamente']::TEXT[], '2026-11-29T00:00:00+00:00'::TIMESTAMPTZ, 'f345124a3dd194767b889c8105b35e79457336d68135d9a52cdf6bd8095251b8'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'Vega God, es dema buen profe, explica muy claro, si tiene que explicar una misma cosa 10 veces lo hace, toca llevar la teoría al día, si no la lleva al día se complica más, haga los aprendizajes a conciencia, ir a consulta ayuda demasiado, eso sí, al evaluar es duro, y los quices son complicados.'::TEXT, 2.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Exámenes retadores', 'Tomaría su clase nuevamente']::TEXT[], '2026-06-08T00:00:00+00:00'::TIMESTAMPTZ, '079b4324e624a4bb7d49a297a0988e1704d90b42ed9677ea9a8883099764ff8a'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'El profe es demasiado bueno se ve que sabe mucho además de que las clases son muy dinámicas siempre se devuelve a explicar lo que se necesite, eso si el curso es bastante difícil'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2025-06-07T00:00:00+00:00'::TIMESTAMPTZ, '9f451ef4f5ea9d06db7a28060672efdfbd0710a2d20b10ed11a0b53d92b49e33'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'Es un profe muy bueno a la hora de explicar, con el va a aprender mucho. Califica segun la catedra evidenemtente, entonces no va a regalar los puntos. los quices son un regalo, con que sepa lo básico del tema se la juega, es un profe divertido y amable'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2024-12-27T00:00:00+00:00'::TIMESTAMPTZ, 'a07c8463148f41710c90d3385dfb2925ef1185c79c9b05599487295892571975'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'Como profesor es bueno, tiene vocación. Sin embargo no da crédito al estudiante, hace quices complicados y cualquier cosa que requiera respecto a evaluación no ayuda, en consulta ayuda con dudas. Si es la primera vez que lleva el curso 0 recomendado si ya tiene una base puede ser opción.'::TEXT, 4.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('50','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2024-06-21T00:00:00+00:00'::TIMESTAMPTZ, '701a9270308f911917b5e0f4aa79f492348efb3fc319ea1e89dd228e7eb09ead'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'Excelente profesor. Califica fuerte pero se aprende muchísimo con él. Si quiere entender la materia no dude en matricular con el pero prepárese porque califica a como explica.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2024-04-12T00:00:00+00:00'::TIMESTAMPTZ, 'bcb915a33fd3cf177481040b14ad388ee9c05dab4913233759b654a280d83b79'::TEXT, ARRAY[610]::BIGINT[]),
    (229::BIGINT, 'Explica muy bien, los quices son difíciles y califica bastante duro. Si se pone atención en clase se tiene lo necesario para hacer los exámenes de cátedra, eso sí, se debe practicar mucho.'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases largas', 'Aspectos de calificación claros']::TEXT[], '2024-01-05T00:00:00+00:00'::TIMESTAMPTZ, 'a39905801b5856392ae0ea1300be874813635500975a10c5316c3636d3842801'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'Hace experimentos (se nota que le gusta mucho el curso). Los asistentes califican duro pero los quices son faciles si estudia. El proyecto estuvo difícil pero para eso dio 10 semanas. Dedíquele tiempo al curso porque si cree que lo va a pasar estudiando un día antes, con ningún profe lo va a pasar.'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Da buena retroalimentación', 'Tomaría su clase nuevamente']::TEXT[], '2023-06-29T00:00:00+00:00'::TIMESTAMPTZ, '3d7a3b3d1edfd5f5ae7e1cd8d02c7f548b7f9728ccc0ae3fa3b6322f57f31cdb'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'Tiene VOCACIÓN, se esfuerza porque los estudiantes aprendan, observador y súper servicial. Clases dinámicas y estructuradas, se aprovecha un 100% del tiempo. Motiva a los estudiantes hasta el final. El mejor para el curso. "Estricto" para calificar, pero su clase está al nivel de lo que solicita.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Inspirador', 'Clases excelentes']::TEXT[], '2023-06-29T00:00:00+00:00'::TIMESTAMPTZ, '34ad3b76745849a1e4680a7cd0446374f6a6f6fc2f62c51e28b5f49ed2bbd5c5'::TEXT, ARRAY[636, 1726]::BIGINT[]),
    (229::BIGINT, 'La verdad se nota que es un profe que sabe mucho, pero los quices son rudos. Ademas no explica las bases teoricas asumiendo que ya uno sabe todo, empieza de una vez con ejercicios, va rápido y uno se siente perdido desde el inicio. El proyecto estuvo bastante largo, complejo y calificó duro.'::TEXT, 2.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases largas', 'Exámenes retadores']::TEXT[], '2023-06-26T00:00:00+00:00'::TIMESTAMPTZ, '2886f22564986abf6fb86d0bf92ebd56e2e43e4594452b3310f579842b837a8e'::TEXT, ARRAY[636, 1726]::BIGINT[])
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

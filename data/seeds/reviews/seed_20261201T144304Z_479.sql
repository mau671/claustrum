-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=479
-- TEC-DATA-META years=2020,2021,2022,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:44:02.621264+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (479::BIGINT, 'Yo lo lleve asistida, hace examenes cada 2 semanas, lso examenes son bien pesados, no explica bien, da las clases como corriendo, pero es pasable'::TEXT, 4.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Deja trabajos largos']::TEXT[], '2026-12-01T00:00:00+00:00'::TIMESTAMPTZ, 'c8154ab4e058904ae2b14a0623bcadec9f4675b8c7b419d98bcc0583502dd24b'::TEXT, ARRAY[634]::BIGINT[]),
    (479::BIGINT, 'Es buena profesora pero muchas veces no se entiende lo que explica, ya que lo hace de forma rapida, si ya tiene conocimientos previos entonces es una buena opcion. Brinda horario de consulta y esta dispuesta a ayudar.'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Clases largas', 'Brinda apoyo']::TEXT[], '2026-06-07T00:00:00+00:00'::TIMESTAMPTZ, 'e978e35de889bb501400ca076046bbcf1e90d8de9cce805bcd4c2abbfe268991'::TEXT, ARRAY[563]::BIGINT[]),
    (479::BIGINT, 'Ninguno'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Respetado por los estudiantes', 'Inspirador', 'Brinda apoyo']::TEXT[], '2025-07-01T00:00:00+00:00'::TIMESTAMPTZ, '2d66a3f543b25e53ce9f02eb73bdc3fb0e887c7b52263490918844e2b92d5115'::TEXT, ARRAY[563]::BIGINT[]),
    (479::BIGINT, 'Las clases son un poco aburridas, virtual leía el folleto y hacía uno o dos ejercicios de la materia. Responde dudas y siempre está dispuesta a ayudar a los estudiantes.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Respetado por los estudiantes', 'Clases largas']::TEXT[], '2022-06-13T00:00:00+00:00'::TIMESTAMPTZ, '9c4e2a700f9bcabf3d4870a70f605bf6bf6273ded2ca65380c9ec03b8bb47d87'::TEXT, ARRAY[634]::BIGINT[]),
    (479::BIGINT, 'Recomiendo al 100% está profe, muy buena.'::TEXT, 8.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['La participación importa', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2021-07-14T00:00:00+00:00'::TIMESTAMPTZ, 'd2e13f0fdd5ec8789bc2a62418b9cd6e3b0b78c99e90bd4ab3acf53f532bb2d6'::TEXT, ARRAY[634]::BIGINT[]),
    (479::BIGINT, 'Explica muy bien y es muy amable. Muy recomendada para el curso virtual, nunca nos dejó solo con guías o folletos de la cátedra. Da mucho apoyo y es fácil comunicarse con ella. Los quices que hace son fáciles y bien planificados.'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Clases excelentes']::TEXT[], '2021-06-21T00:00:00+00:00'::TIMESTAMPTZ, '64ce81b3b7db250a1b8d527517173298ab4a34d9234b97233d19db7912e107ac'::TEXT, ARRAY[634]::BIGINT[]),
    (479::BIGINT, 'Buena profe, estricta con los conceptos, quices faciles,'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2020-08-26T00:00:00+00:00'::TIMESTAMPTZ, '823aceb2a6bc67498d6271158dc8cdefd95d0cc94daddbe4fb7659e42b67963a'::TEXT, ARRAY[923]::BIGINT[]),
    (479::BIGINT, 'Si deben de llevar el curso de forma virtual se la recomiendo, nunca nos dejó solos, da mucha ayuda y motiva a seguir.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2020-07-29T00:00:00+00:00'::TIMESTAMPTZ, 'd9871b530eb388e44815c4ea140abdbabbfe8d778e39a49059d4b8266ffe0a47'::TEXT, ARRAY[634]::BIGINT[]),
    (479::BIGINT, 'Se enreda mucho al explicar, califica duro. Pero no es tan mala profe, si usted sabe lo que ella está explicando, le va a lograr entender'::TEXT, 4.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2020-02-03T00:00:00+00:00'::TIMESTAMPTZ, '1fc8c34ce89e3b036f98d43a9feb89f0d753d44560dcf726e16342607f224760'::TEXT, ARRAY[634]::BIGINT[])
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

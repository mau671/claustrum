-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=531
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:27:11.852214+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (531::BIGINT, 'El mae es muy buena nota y quiere que todos pasen pero es tan desordenado que prestarle atención o hacer apuntes es imposible, regala los quices y la última semana si se puso las pilas explicando. Si ud es autodidacta ni lo piense pero si necesite alguien que le ayude a aprender matricule con Johnny'::TEXT, 4.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-12-08T00:00:00+00:00'::TIMESTAMPTZ, 'ae09fd40be044915c8ff34f14ce6565991b4c151221f47ecf6c83b789fd0c7f7'::TEXT, ARRAY[2737]::BIGINT[]),
    (531::BIGINT, 'Allen de verdad tiene las mejores intenciones pero simplemente no se le da explicar, si usted es autodidacta matricúlelo y aprovecha consultas, pero si no uno siente que pierde tiempo en sus clases... Dependerá de su método de aprendizaje'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, 'f9658c1d3e5ec800f66c4f4f04a24efc54a07bc4f8106c58364fc1be1923888c'::TEXT, ARRAY[2737]::BIGINT[]),
    (531::BIGINT, 'No explica un culo, gasta todas las clases en lo mas basico y dandole vueltas a lo mismo. El hace los examenes y se pone a inventar y hace cosas muy dificles o normales. Casi todos los quices para la casa eso si, y solo como la ultima clase explico ALGO. LLevelo si no le molesta ser autodidacta'::TEXT, 6.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Brinda apoyo']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '163acb196b8a5317b1de6a8a51973888083fa02b4772641b6369c5c7d763e46c'::TEXT, ARRAY[2737]::BIGINT[]),
    (531::BIGINT, 'Un profesor demasiado bueno, si usted no sabe nada, puede preguntar sin problema, muy paciente y explica muy bien. Muy buena persona, si tiene la oportunidad de matricular con el HAGALO no se va a arrepentir. De lo mejor.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Brinda apoyo']::TEXT[], '2026-01-16T00:00:00+00:00'::TIMESTAMPTZ, 'f45a4b302a1223428a13e02b83cf3d349d97e34ba27cf0eb8d4ab0dff940bd29'::TEXT, ARRAY[567, 2813]::BIGINT[])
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

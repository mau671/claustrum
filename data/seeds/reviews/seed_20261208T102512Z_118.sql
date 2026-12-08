-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=118
-- TEC-DATA-META years=2023,2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:25:29.852794+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (118::BIGINT, 'Me encanta esta profe, solo que dura mucho en subir las notas al final del semestre'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, 'c2e8616e1cf1d232fac036bd8cb1a85a3cc44ced5f6adeff065261cfb4cabd3a'::TEXT, ARRAY[628]::BIGINT[]),
    (118::BIGINT, 'Ta bien.'::TEXT, 10.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Clase fácil']::TEXT[], '2026-07-16T00:00:00+00:00'::TIMESTAMPTZ, 'd8764b0b0e8494a253e233fa64c72b0ca14efb60f7e48f3a57b1f079d2e74d7f'::TEXT, ARRAY[628]::BIGINT[]),
    (118::BIGINT, 'Profesora excelente, bastantes trabajos y todos en grupo, pero el curso es bastante llevadero y la profesora simplemente increíble. Full recomendada'::TEXT, 8.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Muchos proyectos grupales', 'Tomaría su clase nuevamente']::TEXT[], '2025-12-17T00:00:00+00:00'::TIMESTAMPTZ, '53bac39c70fd0ca8fe947386713c125cd7deba0c5796091040c4177c2c6bac40'::TEXT, ARRAY[628]::BIGINT[]),
    (118::BIGINT, 'Simplemente muy buena'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2025-07-04T00:00:00+00:00'::TIMESTAMPTZ, '44a495e6590a43c3406e7e2dd806982091212cfb20b0ace7c7a538a23997d6d7'::TEXT, ARRAY[1004]::BIGINT[]),
    (118::BIGINT, '0 quejas de esta profe, se asegura de que el curso no sea muy pesado y consuma tiempo, la mayoria de trabajos se hacen en clase y son sencillos, y las clases son interesantes'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Clases excelentes', 'Muchos proyectos grupales']::TEXT[], '2025-06-26T00:00:00+00:00'::TIMESTAMPTZ, '7ef388f67c7b64ea168932864b1ddf8473a2740bd5a239700d39076115f71f88'::TEXT, ARRAY[1004]::BIGINT[]),
    (118::BIGINT, 'Una profesora excelente! Sabe bastante del tema y hace las clases muy amenas. Es muy ordenada con las asignaciones y las rúbricas a evaluar. Si puede llevar cualquier curso con ella, no lo dude! 100% recomendada!'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Asistencia obligatoria', 'Clases excelentes']::TEXT[], '2025-01-30T00:00:00+00:00'::TIMESTAMPTZ, 'e01bda38f1969956d06ed9cf79f1fb69eba748d0e32abdef38627294e41d2d6d'::TEXT, ARRAY[1004]::BIGINT[]),
    (118::BIGINT, 'Regala el curso, con asistir a clase, no quedarse dormido se pasa. A todo le pone 100. No falte con eso si es dolor'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-23T00:00:00+00:00'::TIMESTAMPTZ, '3aea47ffd2a1d3fadfb4e5f155bfa5a74200bdb60851da229aa5a485b97c7222'::TEXT, ARRAY[1004]::BIGINT[]),
    (118::BIGINT, 'El curso como tal es aburrido, pero la profe intenta hacerlo llevadero, todos los trabajos son en grupo y se escoge desde el primer día. Pero si son organizados es super sencillo y califica suave. Solo tiene que saber citar en APA'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'La participación importa', 'Aspectos de calificación claros']::TEXT[], '2024-06-19T00:00:00+00:00'::TIMESTAMPTZ, 'b06879659c80860100641d8ae8481a7917606fd6ebc6a0776b3182d53544ea75'::TEXT, ARRAY[628]::BIGINT[]),
    (118::BIGINT, 'Mientras usted haga los trabajos como vienen en las indicaciones le va a ir super bien, hace el curso super llevadero'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Pocos exámenes', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2023-06-21T00:00:00+00:00'::TIMESTAMPTZ, '3d93f25ae52f9d0f45ae76d4655b8d3bb90a6d0f2a1dc7bceab1443ea4675a04'::TEXT, ARRAY[628]::BIGINT[]),
    (118::BIGINT, 'Hace las clases amenas, los trabajos son faciles, no es un curso que requiera mucha inversion de tiempo'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Aspectos de calificación claros']::TEXT[], '2023-06-19T00:00:00+00:00'::TIMESTAMPTZ, '22be97766a9d6f29fb5e8a6ab78894106cca347ea7a22fa7ec6a4f17ad93677c'::TEXT, ARRAY[1004]::BIGINT[])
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

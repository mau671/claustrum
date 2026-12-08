-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=198
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:25:48.290149+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (198::BIGINT, 'califica demasiado duro ósea si usted da la respuesta correcta pero con una cifra significativa de más se lo pone malo. Explica de una forma relativamente buena pero si comparamos con lo que quiere que uno sepa queda mal .Si usted quiere pasar se tiene que hacer TODOS Y CADA UNO DE LOS EJERCICIOS.'::TEXT, 2.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('50','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'La participación importa']::TEXT[], '2026-12-06T00:00:00+00:00'::TIMESTAMPTZ, '4be98ff736d320f96819468811e2f66badcc1962475c9325342f236f11db97c4'::TEXT, ARRAY[604]::BIGINT[]),
    (198::BIGINT, 'El profe no sería tan molesto si no tuviera reglas tan sin sentido como usar solo hojas blancas, sin rayones ni marcas de lapiz borrado. Enseña bien, pero incumple mucho: llega MUY tarde o cancela la clase a 2 min de que empieze, si lo busca para consultas no aparece, etc...'::TEXT, 6.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2026-06-03T00:00:00+00:00'::TIMESTAMPTZ, '6d6ab164fd2b83b7733eb2a3c78dbd25e510e81f97fb4ec62981df6f2500ced8'::TEXT, ARRAY[604, 630]::BIGINT[])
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

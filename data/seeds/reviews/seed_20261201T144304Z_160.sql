-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=160
-- TEC-DATA-META years=2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:43:29.496280+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (160::BIGINT, 'No es mal profesor, pero no ayuda mucho a las personas que no son buenas en inglés, hay que exponer casi que todas las semanas, y a veces es improvisado, a las personas que les cuesta más, no lo recomiendo. Solo se guía en si hay algunas personas buenas en inglés, ya la clase se centra en ellos'::TEXT, 6.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-11-30T00:00:00+00:00'::TIMESTAMPTZ, '7d861bc4bfc8b40f88baea9d8a76311f4a1236591ecb1ce62e42aa3ccfed0582'::TEXT, ARRAY[625]::BIGINT[]),
    (160::BIGINT, 'El mejor profe de inglés, matriculen con el si tienen la oportunidad, clases divertidas y es muy comprensivo'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Inspirador']::TEXT[], '2025-05-31T00:00:00+00:00'::TIMESTAMPTZ, '552b92f69011766091e219b05d051bff57a044a1d038e97f833cb10ffeaa3395'::TEXT, ARRAY[545]::BIGINT[]),
    (160::BIGINT, 'Genera un ambiente de confianza y también muy divertido, hace muchas actividades y hace que casi no parezca una clase de lo interesante'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Respetado por los estudiantes', 'Brinda apoyo']::TEXT[], '2025-01-30T00:00:00+00:00'::TIMESTAMPTZ, '54d3a58c5dffa258e6e622d7b9716638e8881253a046d22fb7f708ca33294330'::TEXT, ARRAY[545]::BIGINT[]),
    (160::BIGINT, 'Un profe muy divertido, clases entretenidas, muy comprensivo'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Inspirador', 'Clases excelentes']::TEXT[], '2024-06-04T00:00:00+00:00'::TIMESTAMPTZ, 'c0c25c21be78b454eaec9df03624d1d4270ed1c58c715ce45066390895401141'::TEXT, ARRAY[545]::BIGINT[]),
    (160::BIGINT, 'El mae es una teja, se pasa fácil, las clases se disfrutan mucho y el profe ayuda mucho'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-01T00:00:00+00:00'::TIMESTAMPTZ, 'b534369fd17bd6828f37cf21fcd9c6c540ab0fe3d92fb97d1b6650d3743ad5da'::TEXT, ARRAY[625]::BIGINT[]),
    (160::BIGINT, 'De los mejores profes que he tenido, llevé los dos cursos de inglés con él y si hubiera un tercero lo haría de nuevo, hace juegos de rol, competencias y demás formas o juegos que lo hacen a uno practicar y usar el inglés de forma más natural y practica, excelente profesor y un friki top, tipazo.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-08-04T00:00:00+00:00'::TIMESTAMPTZ, '10388490e5dabde03c883ad8e71c521800a59136bc7f7b84c68867e2cec910c4'::TEXT, ARRAY[625]::BIGINT[]),
    (160::BIGINT, 'Super buen profe, el mae enseña con diferentes juegos en lso que involucra a toda la clase, las evaluciones son super fáciles, principalmente juegos de rol, las clases son muy amenas y divertidas, si tienen la oportunidad de llevar con el, lleven con el'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'La participación importa', 'Clases excelentes']::TEXT[], '2026-07-31T00:00:00+00:00'::TIMESTAMPTZ, 'e9844baf24c7178d72249eb0af2c07e6b08a58a421c9a7036616f1c046407e6f'::TEXT, ARRAY[545]::BIGINT[]),
    (160::BIGINT, 'Excelente profesor, muy divertido y dinámico en la enseñanza, pide (para bien) exagerada cantidad de participación y debemos de hablar demasiado, realmente si le interesa aprender y practicar es su profe por excelencia, se centra realmente en la enseñanza y la hace divertida'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-04-04T00:00:00+00:00'::TIMESTAMPTZ, '6f32809e7e423f25f42158810db956165ab313242488bb240a64fb31d4b179c4'::TEXT, ARRAY[545]::BIGINT[]),
    (160::BIGINT, 'Excelente profesor. Lo volveria a llevar con gusto.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Asistencia obligatoria']::TEXT[], '2026-02-10T00:00:00+00:00'::TIMESTAMPTZ, '3c0f59daa91be43dbe1555498bffad7abdf88db32dcb7921e242e9262242e1c7'::TEXT, ARRAY[625]::BIGINT[])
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

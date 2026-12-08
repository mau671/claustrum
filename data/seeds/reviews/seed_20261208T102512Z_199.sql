-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=199
-- TEC-DATA-META years=2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:25:49.468082+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (199::BIGINT, 'Tiene una pasión increíble por la física. En cada clase comparte algún dato interesante acerca del espacio. Personalmente, no le entendía muy bien durante las clases; sin embargo, no es estricto al calificar y las evaluaciones específicas son grupales y súper fáciles. Recomendado si estudia bastante'::TEXT, 10.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Pocos exámenes']::TEXT[], '2026-12-07T00:00:00+00:00'::TIMESTAMPTZ, '4671218879b9276a96e0c104c18add02f144c61859600f94969c147d0d80c838'::TEXT, ARRAY[604]::BIGINT[]),
    (199::BIGINT, 'El mejro profe de fisica para pasar el cruso, explica todo desde la raíz y eso ayuda mucho, califica justo, es muy comico en clase y le gusta tirar dtos curiosos (sobre todo de el espacio exterior y eso jajaj), de vez en cuando lelleva galletas a los estudiantes'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Clases excelentes']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '72527341833c4725448162ec28821ec2a9d2a0fdc0b0f753c605277a131a84a9'::TEXT, ARRAY[604]::BIGINT[]),
    (199::BIGINT, 'Es demasiado bueno en física. Es súper amable, el ambiente en la clase es bonito y ayuda si ud se lo pide. Uno se puede perder, sí, pero estudiando con los ejercios del libro que él deja se logra. También hace muchos ejercicios en clase, ent si ud los copia va a tener muchos ejemplos en el cuaderno.'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Respetado por los estudiantes', 'Brinda apoyo']::TEXT[], '2026-07-05T00:00:00+00:00'::TIMESTAMPTZ, '552d9e4878e224610e126651465b642cb69208d6106cc4ccd90e8531a7624803'::TEXT, ARRAY[3257]::BIGINT[]),
    (199::BIGINT, 'El profe es muy buena persona, se le nota la pasión por el curso y eso motiva. Sus explicaciones son claras aunque a veces se emociona y explica súper rápido o se desvía del tema, si usted le dice él vuelve a explicar. Califica muy suave, me salvó de repetir el curso.'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Inspirador']::TEXT[], '2026-06-21T00:00:00+00:00'::TIMESTAMPTZ, '1bf6c383c83bf2ea42d02e8a44b59f90fe4c24f19c2bb6e2faf9d9c9ceb1f7ed'::TEXT, ARRAY[604]::BIGINT[]),
    (199::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Brinda apoyo']::TEXT[], '2026-03-12T00:00:00+00:00'::TIMESTAMPTZ, '21247d05fc82b5061ad81b2f79a5337badeb8c9f648f5b0214be6843654fb41e'::TEXT, ARRAY[3257]::BIGINT[]),
    (199::BIGINT, 'Es todo buena nota pero si es bastante disperso, se la pasa más de media clase hablando cosas que no importan tanto, sin embargo hace muchos ejercicios de práctica y le ayuda en todo lo que ud ocupe.'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Asistencia obligatoria']::TEXT[], '2025-12-25T00:00:00+00:00'::TIMESTAMPTZ, '104610c1f2ae73e756b4c62d52777bc82ae4f05b99a478cb69d14cedc397dbeb'::TEXT, ARRAY[604]::BIGINT[]),
    (199::BIGINT, 'Es una excelente opcion de profe siempre y cuando usted agarre rápido la materia porque él se emociona entonces va rapido y se desvia un poco con datos curiosos pero es muy divertido. No hace quices sino proyectos grupales, califica bastante suave y siempre esta dispuesto a ayudar.'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico']::TEXT[], '2025-12-04T00:00:00+00:00'::TIMESTAMPTZ, '2412e0873d0713da51e089c4f9d3294c61fb5ec0c67e513c6c10124c11a98ba9'::TEXT, ARRAY[604]::BIGINT[]),
    (199::BIGINT, 'Es bastante gracioso, pero se desvía mucho del tema. Explica haciendo muchos ejercicios. Califica bastante suave y hasta da puntos al final si los necesita. Para nada es un mal profe pero yo no lo recomendaría ya que siento que hay otros profes más buenos. Una palabra: Fregado'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico']::TEXT[], '2025-12-04T00:00:00+00:00'::TIMESTAMPTZ, 'c612e4b2ce086e872945af196312700e55f3b4c55753389b30ff663cd9f8b4f2'::TEXT, ARRAY[604]::BIGINT[]),
    (199::BIGINT, 'Es un excelente profesor, si tienen la oportunidad de matricular con el háganlo. Explica muy bien y hace que sus clases sean interesantes'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2025-06-30T00:00:00+00:00'::TIMESTAMPTZ, '99ce02bac9bf4fa6c17d47325b1f6e9e9837a97cabff8b4f4fa5b5517d41530e'::TEXT, ARRAY[604]::BIGINT[])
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

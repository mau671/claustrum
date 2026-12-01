-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=599
-- TEC-DATA-META years=2017,2021,2023,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:44:15.433826+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (599::BIGINT, 'Irresponsable siempre entra tarde, no avisa cuando se va tardar. Siempre falla la otra persona o el dispositivo, nunca él'::TEXT, 6.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-11-26T00:00:00+00:00'::TIMESTAMPTZ, '0d8ae6864b7c802b562d77ec2a574ec4d1591d30a6bbba7aae35fbaa8e2d874b'::TEXT, ARRAY[3429]::BIGINT[]),
    (599::BIGINT, 'Estoy en semana 2 he podido notar el ego que tiene, no se da por menos. Siempre que le sale algo más tiene una justificación inventada del por qué jaja'::TEXT, 4.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Asistencia obligatoria', 'Clases largas']::TEXT[], '2026-08-13T00:00:00+00:00'::TIMESTAMPTZ, '9f2e32005463b8741d3071d44e15db61ee47cb8a32abdb655ffff13bee2c27ad'::TEXT, ARRAY[3429]::BIGINT[]),
    (599::BIGINT, 'IMPORTANTE LEER: Lo primero es, si le toco él RETIRE, quisiera haber hecho caso a eso cuando leí eso de él !El profesor es muy muy malo! Invierte gran parte de la lección exponiendo tareas que apenas y vienen al tema, luego corre, y no se le entiende nada. Es muy cuadrado y no acepta propuestas...'::TEXT, 4.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchas tareas', 'Asistencia obligatoria']::TEXT[], '2023-08-26T00:00:00+00:00'::TIMESTAMPTZ, 'e572df85a1ff53267dc2f8d9f081ffa139dd5cb03cdf8a9a9601df8157d946b7'::TEXT, ARRAY[212]::BIGINT[]),
    (599::BIGINT, 'El profesor es malo! Divaga mucho sobre temas que NO son importantes y luego pregunta otra cosa en los exámenes Nada práctico y muy cerrado'::TEXT, 6.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Asistencia obligatoria', 'Muchos exámenes']::TEXT[], '2021-07-17T00:00:00+00:00'::TIMESTAMPTZ, '97378b796bf8946ea6837aeeadd0d11a1f09eb673195ef39fd6283460ce6b612'::TEXT, ARRAY[212]::BIGINT[]),
    (599::BIGINT, 'Eviten tener clases con él a toda costa! Es increiblemente confuso para explicar. Si llevan cursos con él dediquen el tiempo a leer el libro para aprender algo en el curso, si se basan solo en las clases van a perder el tiempo.'::TEXT, 6.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Requiere mucha lectura']::TEXT[], '2021-05-06T00:00:00+00:00'::TIMESTAMPTZ, '422bfefedf81bb599638067c351a6c71ab5960b26fb496a543a0efd31b1bccf8'::TEXT, ARRAY[212]::BIGINT[]),
    (599::BIGINT, 'Es pésimo, literalmente es una mae bien vestido que no sabe nada'::TEXT, 6.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2017-11-08T00:00:00+00:00'::TIMESTAMPTZ, '22442aaccf7ad3d8c6ad39178aea5e896ae78212fb4b63fa5c15e13f114e1fd3'::TEXT, ARRAY[2394]::BIGINT[]),
    (599::BIGINT, 'Se hace mucho enredo explicando, los exámenes son fáciles son los mismos ejercicios que hace en clase los quices son pocos y fáciles, el proyecto es relax'::TEXT, 10.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2017-06-29T00:00:00+00:00'::TIMESTAMPTZ, 'f6938b73bd8b7dccafe0533ced76b16dfd82039589d8d34f0ede93f78040319b'::TEXT, ARRAY[2394, 294, 2429, 2395]::BIGINT[]),
    (599::BIGINT, 'El profesor es bueno sabe bastante pero se enreda mucho, exámenes fáciles, si usted hace las práctica que le deja, explica con Excel, lo que implica que costará entenderle a la primera, califica suave, si quiere pasar el curso debe hacer todo lo que le deje, y realizar las prácticas.'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Respetado por los estudiantes']::TEXT[], '2017-06-15T00:00:00+00:00'::TIMESTAMPTZ, 'c3dfcf46fa3b4b685239f18c452436ef344a5e4f9e38d800de3ab76ef0ccdcf5'::TEXT, ARRAY[2394]::BIGINT[])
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

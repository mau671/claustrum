-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=11
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:25:13.958619+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (11::BIGINT, 'Manrique es un muy buen profesor que motiva al estudiante a finalizar su proyecto de graduación dando herramientas para que el estudiante se sienta apoyado.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Respetado por los estudiantes', 'Brinda apoyo']::TEXT[], '2026-12-08T00:00:00+00:00'::TIMESTAMPTZ, 'ef03b76f354ebd5987c1430c550e7d8e816993e4d4bb1670de0989e235256b4c'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'El profe desde el día 1 nos ha dado material de apoyo de sobra para la confeccion del proyecto, ademas la disponibilidad y disposición para aglarar dudas y realizar feedbaks es escelente'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Aspectos de calificación claros', 'Brinda apoyo']::TEXT[], '2026-12-08T00:00:00+00:00'::TIMESTAMPTZ, '88922a6a0ac4a3c54929fb5133e4ac0928395e92f6ae97b4221c4b7303ea8006'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Inspirador', 'Aspectos de calificación claros']::TEXT[], '2026-12-08T00:00:00+00:00'::TIMESTAMPTZ, '91096e928b7fd84f1ca3ea72db4d0ced7761fad06fc90817bdff7bb79fa95ce8'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Respetado por los estudiantes', 'Clases excelentes']::TEXT[], '2026-12-08T00:00:00+00:00'::TIMESTAMPTZ, '3faf4de32384201adb1bff99ee296357a270edf3a94cd38ffda3455e739ce16c'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Inspirador', 'Brinda apoyo']::TEXT[], '2026-12-07T00:00:00+00:00'::TIMESTAMPTZ, '777abba25a4b4197e141efdf97cce2db80b9da5d46623ebec0b2dd7bdda4c8ef'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'Es de los mejores profes que tiene el TEC sin duda, explicaciones super claras, muy comprensivo y hace que el curso ni se sienta de lo bueno que lo plantea en el semestre'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-06T00:00:00+00:00'::TIMESTAMPTZ, '9f229453bb98a58dd07913b321fc096c4223254ef2db7f6bedb8a14106d415a3'::TEXT, ARRAY[1298]::BIGINT[]),
    (11::BIGINT, 'Excelente profesor y profesional.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2026-12-06T00:00:00+00:00'::TIMESTAMPTZ, 'd2488a1ac817f2833d631b99ca124ea0cf83f68bc1cbbb29eec31cc73de69132'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'Tiene demasiada experiencia, ama lo que hace, es pro activo, brinda mucha asesoría, es una persona que inspira profesionalmente, se preocupa darse a entender'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, '653d9180068d134164eed3bca66277340078488f365aa4deda4991d0d181f27e'::TEXT, ARRAY[4422]::BIGINT[]),
    (11::BIGINT, 'Explica de forma excelente la materia que es compleja, tiene muchísimo conocimiento, brinda herramientas que sirven para la vida profesional... y he aprendido mucho.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Brinda apoyo', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, '16072339ee991c408dc630abc0d9ea16ab38cfc76cda3228666d9f8427539615'::TEXT, ARRAY[1530]::BIGINT[]),
    (11::BIGINT, 'buen profe, todo es bastante claro, un poco flexible con entregas, el proyecto no le dio seguimiento, como pedir avances, entonces solo debes tenerlo y entregarlo, fácil pasarlo con él, un poco aburrido a veces.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['La participación importa', 'Asistencia obligatoria', 'Respetado por los estudiantes']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '4c161907c914a11fb841f9abc54044310b000afdf0be2bbdfb36f0190e66a2bf'::TEXT, ARRAY[1298]::BIGINT[]),
    (11::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Inspirador', 'Brinda apoyo']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, '8a34091ce40d3257a5db24f2109e291b932611c2078314bd4db6602b44dfdf32'::TEXT, ARRAY[293]::BIGINT[]),
    (11::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, '0543b59e23c3f881a887fb1b2b4d598a10f1bb32d3858072c211ed0e175e9964'::TEXT, ARRAY[293]::BIGINT[]),
    (11::BIGINT, 'Ninguno'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, '4f9a44d9676c6252a0e80a87a462494323618a93efb354264e838d9424c1bacd'::TEXT, ARRAY[293]::BIGINT[]),
    (11::BIGINT, 'Muy buen profesor. Da retroalimentación y explica con calma para que los estudiantes comprendan la materia.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Inspirador', 'Clases excelentes']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, 'f00dbc4f9e5da481eb3e0500b8d32e8563b268f716a8c0aaa5497fdbdbce099e'::TEXT, ARRAY[293]::BIGINT[]),
    (11::BIGINT, 'Súper bueno, ojalá más como él en el TEC'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Inspirador', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, '00e4046d527f039f3d370c089c3088c56ec963e268475499e335fa86d4469114'::TEXT, ARRAY[293]::BIGINT[]),
    (11::BIGINT, 'Se ve que el profesor conoce mucho de la materia además de que le gusta el tema. Es apasionado por enseñar, escribir y leer. Excelente!'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Inspirador', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, 'bb0c7a1f61a7e97de51a655f5a5757c194593830a2a155e33717f47df13b5ea8'::TEXT, ARRAY[293]::BIGINT[]),
    (11::BIGINT, 'Es un excelente profesor, la forma en que explica los temas es muy clara y atiende todas las consultas que uno tenga, lo recomiendo mucho!'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Respetado por los estudiantes', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2026-12-02T00:00:00+00:00'::TIMESTAMPTZ, '5402ae7b7acac80dcfcbc5208c6c644978e3c232654b0c205b3213ad33e4e735'::TEXT, ARRAY[293]::BIGINT[])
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

-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=359
-- TEC-DATA-META years=2016,2019,2021,2022,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:27.384800+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (359::BIGINT, 'El curso tiene muchos informes, pero el profesor brinda las herramientas para poder hacerlos. Básicamente brinda la plantilla de código en R, es cuestión de cambiar los datos y otras cosas. Los informes son largos.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchas tareas', 'Asistencia obligatoria']::TEXT[], '2026-12-03T00:00:00+00:00'::TIMESTAMPTZ, '368e8a8a71cfd022e10c90aebb70938d1e4fcfe7ff37b215bf3f644051a00cc8'::TEXT, ARRAY[1220]::BIGINT[]),
    (359::BIGINT, 'Muy pura vida, dispuesto a enseñar, eso si, si es su primera experiencia programando si va a tener que ponerle bastantillo. Poner atencion en clase es clave. Los ejercicios de los examenes son muy similares a las prácticas que sube al tec digital.'::TEXT, 4.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria', 'Tomaría su clase nuevamente']::TEXT[], '2022-11-29T00:00:00+00:00'::TIMESTAMPTZ, 'b280baad85e98ec8697d87779b141698af5412effac035989f656f9854277167'::TEXT, ARRAY[1184]::BIGINT[]),
    (359::BIGINT, 'El mae va espantado. Para ser un curso introductorio. Quiere hacer tantos ejemplos que uno se queda botado. Los proyectos son volados. El mae es tuanis pero el curso no es bonito'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2022-06-16T00:00:00+00:00'::TIMESTAMPTZ, 'ba3fcdde438c1a11a8ea61bf969e92facb1a2079808578f8888803812dd12982'::TEXT, ARRAY[1184, 1228, 1185]::BIGINT[]),
    (359::BIGINT, 'Tiene una forma complicada de calificar, lo hace su manera. Pretende que uno haga los ejercicios igual al él aunque diga que "Todo mundo trabaja distinto"'::TEXT, 4.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria', 'Exámenes retadores']::TEXT[], '2021-11-07T00:00:00+00:00'::TIMESTAMPTZ, '3a1437be447c30d617774d81f12cc6885893f59f28183403fbc80b7276135133'::TEXT, ARRAY[1184]::BIGINT[]),
    (359::BIGINT, 'Creo que el mae sabe un monton, pero no cae en cuenta de que este es un curso inductorio, califica demasiado duro, aunque uno haga las funciones que pide bien, le baja puntos si no son como el las pide exactas, asi que si usted no sabe nada de progra, mejor busque otra opcion'::TEXT, 2.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchos exámenes', 'Exámenes retadores']::TEXT[], '2021-10-13T00:00:00+00:00'::TIMESTAMPTZ, 'cfac426b20d0985f537cff22e19c79ce8895715fc674133e4e47ebea68b759cd'::TEXT, ARRAY[1184]::BIGINT[]),
    (359::BIGINT, 'Muy buen profe, explica bien y hace las clases cortas. Lo complicado del curos son los informes cada semana que son largos porque se usa Latex y R Studio'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación']::TEXT[], '2021-07-18T00:00:00+00:00'::TIMESTAMPTZ, 'f5c8370a3743d0ac0d882b8a6867827271a8f1c0fcc5f978a5bd67bc6c690029'::TEXT, ARRAY[1220]::BIGINT[]),
    (359::BIGINT, 'Excelente profe'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria', 'Clases excelentes']::TEXT[], '2021-06-26T00:00:00+00:00'::TIMESTAMPTZ, 'b1dddf8615ae5956b00311c31e28ce43614579498588fcec69c3269b9e6b61b3'::TEXT, ARRAY[1184]::BIGINT[]),
    (359::BIGINT, 'Ninguno'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Da buena retroalimentación', 'Deja trabajos largos']::TEXT[], '2019-11-21T00:00:00+00:00'::TIMESTAMPTZ, 'a4461812b8a1dccc8ed9a902440cc65c66d6067cc59d2ce6a7b7d02c267f2af2'::TEXT, ARRAY[1220]::BIGINT[]),
    (359::BIGINT, 'Hay que ser crítico con él, enseña varias cosas más allá del curso como progra y estadística. Atiende bien las consultas y los exámenes no son difíciles. Hay que tener un compañero de informes responsable, que le ponga y que no esté tan ocupado.'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2016-07-01T00:00:00+00:00'::TIMESTAMPTZ, 'cd0e2768213ef66a4bd4977b415812a82ebdbcc27030349a4fa6aa71c44bd930'::TEXT, ARRAY[1220]::BIGINT[])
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

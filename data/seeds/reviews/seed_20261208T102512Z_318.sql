-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=318
-- TEC-DATA-META years=2015,2016,2023,2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:16.500714+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (318::BIGINT, 'Muy buen profe, podría decir que es uno de lo mejores de computación. Es duro, los proyecto se usan muchas tecnologías y es mucha información pero realmente se aprende, es un curso muy interesante y el profe explica casi con manzanas entonces se entiende muy bien. Hay que tener un muy buen equipo.'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Brinda apoyo', 'Deja trabajos largos']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, '583f16d236b2b2a85d87ff83b6a97e99d09221f16cf24c970ab9b2aed68facc4'::TEXT, ARRAY[1043]::BIGINT[]),
    (318::BIGINT, 'Excelente profe. Bastantes trabajos pero haciendo el proyecto extra se pasa facil... Recomendado.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2025-12-05T00:00:00+00:00'::TIMESTAMPTZ, '4fc2e9658760e2f58b6a04ca0df8004d6ae67ebe193ee0263207b04bfba047fc'::TEXT, ARRAY[1163]::BIGINT[]),
    (318::BIGINT, 'Este profesor es sencillamente de los mejores que hay en el Tec, si no el mejor. Las clases son extremadamente útiles. No hay palabra que diga que no sea importante para la formación del estudiante, tanto así que tengo casi 200 páginas de notas de puro texto. El profesor sabe demasiado. Los trabajos'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-21T00:00:00+00:00'::TIMESTAMPTZ, 'e263d688c48a5bfe03c6da61a6729677ebe50bb81539a25f19626a9285120991'::TEXT, ARRAY[1043]::BIGINT[]),
    (318::BIGINT, 'El profe es muy bueno explicando y utiliza herrramientas que se ven en la calle. No lo dude y haga el proyecto opcional, comience los proyectos con tiempo y no tenga miedo de preguntarle. Nereo ayuda mucho y trata de que uno entienda los temas. Hay lecturas cada cierto tiempo y hay que ser apuntador'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Respetado por los estudiantes', 'Deja trabajos largos']::TEXT[], '2024-06-12T00:00:00+00:00'::TIMESTAMPTZ, '4a3a8519a80fa55b4e88ec0c8d799768351f909723a9dfccdbbc803d8089752f'::TEXT, ARRAY[1043]::BIGINT[]),
    (318::BIGINT, 'Rudísimo el curso y los proyectos. EL MEJOR PROFE, es un chuzo y ayuda demasiado. Matriculen con el si tienen la oportunidad.'::TEXT, 2.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-11T00:00:00+00:00'::TIMESTAMPTZ, '3082f0d356a094720d86ae6f9ad78b83e80e9d145e6821abd7a067f95086cf6a'::TEXT, ARRAY[1163]::BIGINT[]),
    (318::BIGINT, 'Deja un proyecto opcional al inicio; HÁGALO, es un 15% extra. Explica super bien y siempre está disponible para consultas. Es un profe de calidad, pero los proyectos son durillos, tiene que investigar mucho. Da puntos extras y no jode con la asistencia. No califica duro, siempre reconoce el esfuerzo'::TEXT, 4.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Requiere mucha lectura', 'Da crédito extra']::TEXT[], '2024-06-08T00:00:00+00:00'::TIMESTAMPTZ, '2eb6e2c9d51ad782ba008aea3a3b1755a9ffe9478c8eb81e34395a2ddbfb04f3'::TEXT, ARRAY[1163]::BIGINT[]),
    (318::BIGINT, 'Un profesor muy actualizado y preparado para enseñar tecnologías y técnicas que se utilizan actualmente en el ambiente de las bases de datos. Brinda apoyo y tiene alta disponibilidad para consultas. La materia se vuelve algo compleja por la novedad de las tecnologías.'::TEXT, 4.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2023-06-28T00:00:00+00:00'::TIMESTAMPTZ, 'ac4c736f88eb75319b8323e626a8dfec9df2aee65f1fb956b1ba59fa6a84e5af'::TEXT, ARRAY[1043]::BIGINT[]),
    (318::BIGINT, 'Profesor excelente, la mayoría del tiempo está disponible para responder dudas y ayuda mucho. Se aprende mucho de tecnologías que si se usan realmente. La carga académica si se siente.'::TEXT, 4.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Brinda apoyo', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2023-06-27T00:00:00+00:00'::TIMESTAMPTZ, '3b503c63a1c6b7124170e810819c55fe5fba1f78bc2309d2042032fa34f5ee2c'::TEXT, ARRAY[1043]::BIGINT[]),
    (318::BIGINT, 'Hay muchas evaluaciones pero siempre esta dispuesto a responder preguntas. Se enfoca mucho en tecnologías modernas entonces los proyectos son muy volados. Para él son sencillos pero cuando algo no funciona uno no tiene idea de porque y hay que leer mucha documentación.'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Requiere mucha lectura', 'Deja trabajos largos']::TEXT[], '2023-01-31T00:00:00+00:00'::TIMESTAMPTZ, '56e355af89309026e719f8b6de8d28aa2c584e6893202baeee4dd82905360865'::TEXT, ARRAY[1043]::BIGINT[]),
    (318::BIGINT, 'Nereo es un profesor sumamente devoto al aprendizaje de sus estudiantes. Está disponible para ellos 24/7 y se puede contar con él para lo que sea. Le gustan las cosas bien hechas, pero aún así tiene compasión de proyectos puretones.'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Requiere mucha lectura', 'Respetado por los estudiantes']::TEXT[], '2016-06-29T00:00:00+00:00'::TIMESTAMPTZ, 'f6078bdc3c80a578d5214657e61b98fc61d3c9085fe0b4f307b077de217b5ae9'::TEXT, ARRAY[2962, 1031]::BIGINT[]),
    (318::BIGINT, 'Un profesor que le gustan las cosas bien hechas , lo considero rayando lo difícil pero se aprende mucho con el , si usted quiere aprender a programar y que no sea un "queque" del todo que usted sepa que sabe hacer las cosas , recomendado'::TEXT, 4.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2016-01-25T00:00:00+00:00'::TIMESTAMPTZ, '89000125720c5b8e2a73d69cdb3eb191437cb5947d123e15e1e855f5bef200ac'::TEXT, ARRAY[1037]::BIGINT[]),
    (318::BIGINT, 'Excelente profesor, se aprende mucho con él.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2015-06-25T00:00:00+00:00'::TIMESTAMPTZ, 'c1983bce3e41d0c8e313753a98da3582cf55c5df468216d4beb6f5be46a1ec44'::TEXT, ARRAY[1043]::BIGINT[])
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

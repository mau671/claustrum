-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=818
-- TEC-DATA-META years=2023,2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:27:27.799489+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (818::BIGINT, 'Ninguno'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('60','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchas tareas', 'Exámenes retadores']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, 'c358dee0ecdc80d2e594e02d6193c7a0d62b24a8d6b1dc1c0be0bedabf861abd'::TEXT, ARRAY[613, 567]::BIGINT[]),
    (818::BIGINT, 'Ninguno'::TEXT, 2.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('65','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2026-11-22T00:00:00+00:00'::TIMESTAMPTZ, 'a1a7a952c4ebcd1b6e148066547e11edc9598b96801dab6b8f31c6202628755b'::TEXT, ARRAY[613, 567]::BIGINT[]),
    (818::BIGINT, 'Johana es una profe muy estricta que califica muy duro, no tiene le importa los problemas que tenga el estudiante. Par pasar el curso tienes que estudiar mucho las practicas antes de realizarlas y tener un dominio bastante alto de la materia para que ella te ayude, de lo contrario solo te humillara.'::TEXT, 4.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria']::TEXT[], '2026-09-11T00:00:00+00:00'::TIMESTAMPTZ, '6848c1adc5a5ef951c5247d7d16e0288482061f67dbbd570e90242a10095c668'::TEXT, ARRAY[613, 1433]::BIGINT[]),
    (818::BIGINT, 'Una mierda de profesora, le encanta humillar a todos, y pasarles por encima, no lleves con ella almenos que sea la ultima opcion.'::TEXT, 2.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('60','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2025-11-18T00:00:00+00:00'::TIMESTAMPTZ, 'e2a74f497b30aeddc7f0e72880803d47503a6086a510d6aa7e6f48c8c3314d04'::TEXT, ARRAY[567, 613]::BIGINT[]),
    (818::BIGINT, 'Ninguno'::TEXT, 2.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('40','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Requiere mucha lectura', 'Deja trabajos largos']::TEXT[], '2025-08-04T00:00:00+00:00'::TIMESTAMPTZ, 'aa05883370d7b8d5ebf79b6d94e0ac203ef945e5e99c048ca8a5d8f7eb31c259'::TEXT, ARRAY[567]::BIGINT[]),
    (818::BIGINT, 'Es una muy buena profe pero a como se enseña exige. Ayuda muchísimo en hora consulta, usted puede pedirle que le revise el informe y ella le dirá las correcciones. La libreta la califica como debe ser y los quiz se basan en lo que usted escribió en la libreta y de lo que verán ese día en el lab.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Da buena retroalimentación', 'Brinda apoyo']::TEXT[], '2024-06-24T00:00:00+00:00'::TIMESTAMPTZ, 'cc82d27a37c73ee2271a917d9bea96c4cbbab954402086e78faf2894d67a1c87'::TEXT, ARRAY[613, 567]::BIGINT[]),
    (818::BIGINT, 'Es una profesora que le gusta humillar a sus estudiantes, tiene un aire de superioridad, con ella simplemente no se puede hablar, un trato de indiferencia si usted simplemente le cayó mal, un curso de un crédito hace que valga cuatro, NO matricular con ella.'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-08T00:00:00+00:00'::TIMESTAMPTZ, 'cccdcf2d110b07095dffd9d193c65daed32e4d4b9cd06f6671f76680d6401e5f'::TEXT, ARRAY[567, 613]::BIGINT[]),
    (818::BIGINT, 'Johanna Villalobos es de esos profesores que forjan carácter al estudiante, es muy estricta y militar, exige a nivel universitario con ella se aprende bastante, sin embargo, muchas veces se le va la mano y tiende a humillar a los estudiantes, en consulta es recomendable ir antes bien estudiado.'::TEXT, 2.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2023-11-01T00:00:00+00:00'::TIMESTAMPTZ, 'bdbf16970cf65e0cb16af9c242a39f2105af85d77a4bb9feaba4179ca1467b06'::TEXT, ARRAY[567]::BIGINT[]),
    (818::BIGINT, 'Es buena profe, pero hace que el curso de un crédito se convierta en uno de cuatro. No recomiendo matricular con ella. Es muy exigente y hace que pasar el curso sea muy difícil.'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Da buena retroalimentación', 'Exámenes retadores']::TEXT[], '2023-10-14T00:00:00+00:00'::TIMESTAMPTZ, '38af4a13c3be656c78ea8172858b75ebe62729b19c266ab20086ac353be250d3'::TEXT, ARRAY[613, 1433]::BIGINT[]),
    (818::BIGINT, 'La profesora explica todo antes de y en la hora estudiante te ayuda, pero igual necesitas leer y entender la practica antes de hacerlo. Los quices es lo que se lee de la practica y es muy estricta en cuanto a la libreta.'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Da buena retroalimentación', 'Requiere mucha lectura']::TEXT[], '2023-06-16T00:00:00+00:00'::TIMESTAMPTZ, 'c62ed3a6a3182ab30fd0a87632fce3980178995be11d71342481a4fc408f6173'::TEXT, ARRAY[567, 613]::BIGINT[])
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

-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=549
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:27:16.897107+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (549::BIGINT, 'Es cierto que los informes se entregan casi siempre el mismo día, aún así la profe da chance de llevarlos adelantados y si puede, prácticamente completos con solo ver el video. Eso sí, es un amor y en clases ayuda muchísimo, pero no quita que pueda calificar un poco duro a veces.'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-05T00:00:00+00:00'::TIMESTAMPTZ, 'fa012daebfaa1ff1f70bef9a967fdfc42f3438d29bb674e54d9f3674c6ff3e1f'::TEXT, ARRAY[613]::BIGINT[]),
    (549::BIGINT, 'Muy buena profe pero si califica a como debe ser, como persona es un amor, deja llevar los informes casi listos entonces ayuda mucho pero si hay que entregarlos el mismo día casi siempre'::TEXT, 10.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Da crédito extra', 'Clases excelentes', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, 'b8e67546075830542629c517a6707b851e184988f0f266ff4c5d1dba65a64297'::TEXT, ARRAY[613, 3167, 3169]::BIGINT[]),
    (549::BIGINT, 'califica demasiado duro, se esfuerza en restar puntos por cualquier minimo detalle, no vuelvo a matricular con ella, y los informes se entregan en clase en casi nada, asi que tiene que llevarlos casi hechos'::TEXT, 2.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2026-10-08T00:00:00+00:00'::TIMESTAMPTZ, 'afb826b8c4d6d294c20864c79aa758e5f99ebc6ed7b8a56824ce3c1492ed93ad'::TEXT, ARRAY[613]::BIGINT[]),
    (549::BIGINT, 'demasiado mala la verdad, califica durísimo, quita puntos por todo y por nada. Parece que lo quiere quedar a uno más bien. Piensen bien antes me matricular con ella'::TEXT, 4.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor']::TEXT[], '2026-10-07T00:00:00+00:00'::TIMESTAMPTZ, '27cb747eb7fddfa00da4532c0831815c97ea297f56379c0b19a738b3d7ee5ed6'::TEXT, ARRAY[613]::BIGINT[]),
    (549::BIGINT, 'La profe es un amor. Es cierto que a veces se confunde, sin embargo, se nota que quiere hacer bien su trabajo haciendo presentaciones muy bonitas y kahoots. A veces nos invitó a café en las clases. Super Recomendada.'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Tomaría su clase nuevamente']::TEXT[], '2026-09-02T00:00:00+00:00'::TIMESTAMPTZ, '191c8c236502591ad58c3d227961a40e1c02a49e87e4b533d621a2c13a33f685'::TEXT, ARRAY[568]::BIGINT[]),
    (549::BIGINT, 'Se me dificultó tener interes en la clase y terminé haciendo la mayoría autodidacta. Pero no recomiendo faltar muy seguido ya que nunca sabe cuando hará quiz.'::TEXT, 6.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Clases largas', 'Muchos exámenes']::TEXT[], '2026-08-06T00:00:00+00:00'::TIMESTAMPTZ, 'f1fe12f6a8efc279b55c4136c5438c12a138df90ccacad453c69d8097e05f60b'::TEXT, ARRAY[568]::BIGINT[]),
    (549::BIGINT, 'Había escuchado mucho que la profe era mala, y estuve todo el semestre a la expectativa de entender porque la gente decía eso, terminé el curso y sigo sin entender. Me gustó mucho como explica y la confianza que llega a generar con el estudiante, es verdad que califica duro, sobretodo la exposicion'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-07-14T00:00:00+00:00'::TIMESTAMPTZ, '664a020e154610ec5e8573e5e8053b37cff70da1789526a1c313e9621999d0ae'::TEXT, ARRAY[3166, 3168]::BIGINT[]),
    (549::BIGINT, 'Como estudiante que reviso las calificaciones de MisProfes previo a la matricula, considero que no son acertadas con respecto a la docente y personalmente no recomendaría llevar cursos con ella ya que en ocasiones hasta se confunde sola al dar materia.'::TEXT, 4.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Clases largas']::TEXT[], '2026-06-03T00:00:00+00:00'::TIMESTAMPTZ, '1d56f4892f3d0a7976e7665f198dcb1a05ec812356aa13ebfc28eaef788c1380'::TEXT, ARRAY[568]::BIGINT[]),
    (549::BIGINT, 'Calificaciones duras, en exposición casi que valida según su estricto criterio. Presentación clara, pero sin respuestas mas que las dadas en clase.'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'La participación importa']::TEXT[], '2026-01-02T00:00:00+00:00'::TIMESTAMPTZ, 'b892180f780297f4b6c72a13465d87504ac9345eb332b24727a64682acaefdf2'::TEXT, ARRAY[3168, 3166]::BIGINT[])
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

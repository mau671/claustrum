-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=125
-- TEC-DATA-META years=2023,2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:43:18.583817+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (125::BIGINT, 'Lo peor que hay'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('60','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-11-30T00:00:00+00:00'::TIMESTAMPTZ, '4c7b207b5b34f8b144aa9044667ea5b8999de26ab9b7188beaf2825c6bddb0f0'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Pésimo. Dio materia el primer día y el resto del semestre nosotros hicimos presentaciones explicando todo, que ninguna contó en la nota final, en todo el semestre. No le dice en dónde falló porque ni lee los trabajos, da la nota en semana 16 no con la rúbrica sino que usa turnitin y te pone 0.'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('65','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria', 'Deja trabajos largos']::TEXT[], '2026-08-21T00:00:00+00:00'::TIMESTAMPTZ, 'cd06bcba5ec8aa14c4184bfa14c56fe876a0a860eea93f34d6014c312ffd438c'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Da un buen curso dentro de lo que cabe, explica bien la filosofía y deja que uno desarrolle cierta crítica al respecto. Lo malo de él es que califica hasta lo último y cree 100% en los detectores de IA, yo fuí a todas sus clases y entregué todo y aún así me dejó, al final perdí mi tiempo.'::TEXT, 6.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('60','')::SMALLINT, NULL::SMALLINT, ARRAY['Muchas tareas', 'Clases largas', 'Muchos proyectos grupales']::TEXT[], '2026-07-22T00:00:00+00:00'::TIMESTAMPTZ, 'a67cee8bfe8328eb7a56f012eaed292fabff1026df41a04ed5d5baee00753241'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Un crack. La verdad entré con 0 expectativas del curso pero el profesor hace las clases muy amenas e interesantes. Matriculen con el sin miedo.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Muchas tareas', 'La participación importa']::TEXT[], '2025-11-14T00:00:00+00:00'::TIMESTAMPTZ, '3437e5efe4dfcaf185235eeb7cdfa46155750c0497270d45e5518876a5fb605f'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'El profesor no da nada de retroalimentación. Uno entrega los trabajos y simplemente recibe la nota, sin saber en qué se falló ni cómo mejorar. Además, las calificaciones las entrega hasta el final del curso, así que durante el semestre uno no tiene idea de cómo va. Además califica duro.'::TEXT, 2.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('65','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Requiere mucha lectura', 'Clases largas']::TEXT[], '2025-07-20T00:00:00+00:00'::TIMESTAMPTZ, 'af565a801c1c1b1e08bc557246db80802fb9dd0117e6b38095205208fc148c2a'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Procure no matricular con él. Deja trabajos sumamente pesados y minuciosos con poca antelación, no hay rúbricas claras. No revisa los trabajos ni da retroalimentación, el estudiante se entera de su promedio hasta la entrega de actas sin un desglose de la evaluación.'::TEXT, 6.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Clases largas', 'Deja trabajos largos']::TEXT[], '2024-06-21T00:00:00+00:00'::TIMESTAMPTZ, '9b99cfcd138da0dd60554e766c84b9205466f3cba83d9c8e6504c084cb9f2d2d'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Evite matricular con él. Las indicaciones de los trabajos son confusas y los trabajos muy pesados. No revisa ningún trabajo hasta el final del curso, literalmente hasta el día antes de la entrega de actas, por lo que nunca da retroalimentación, llega tarde a las clases y no tiene interés en ellas.'::TEXT, 4.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Requiere mucha lectura', 'Asistencia obligatoria', 'Deja trabajos largos']::TEXT[], '2024-06-21T00:00:00+00:00'::TIMESTAMPTZ, '4218917da9cd3501fab9a71c555932a9262e9a21d426648eec65cb850b0540f4'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Preferiría hacer un backflip del el tercer piso del D3 antes que volver a llevar con él. Hace que un curso de 1 crédito se sienta de 4, revisa todo el día antes de entrega de actas y da menos de una semana para entregar trabajos larguísimos. La peor opción para llevar seminarios.'::TEXT, 2.0::NUMERIC(3,1), 5.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2024-06-20T00:00:00+00:00'::TIMESTAMPTZ, 'c967e00c73acfe289cc8139fed33cb1b5a68e7517987f7d95026cd28f5b7857d'::TEXT, ARRAY[980]::BIGINT[]),
    (125::BIGINT, 'No sabe transmitir su conocimiento, ralito como profe, hace que el curso se sienta de más créditos, trabajos muy largos, con indicaciones super confusas, no se sabe lo que pide. Califica un par de evaluaciones al inicio y luego el 90% restante lo deja para el día de entrega de actas sin retroaliment'::TEXT, 4.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Requiere mucha lectura', 'La participación importa']::TEXT[], '2023-11-30T00:00:00+00:00'::TIMESTAMPTZ, '4366dff7425d8d3e61492b8280e38d9f2d12d1505cd5d46283a78324e4c8551c'::TEXT, ARRAY[981]::BIGINT[]),
    (125::BIGINT, 'Clases pesadas pero el curso es muy asequible, consígase un buen grupo y pasa sobrado, sino consigue un grupo decente se le va a hacer muy tedioso hacer todo solos.'::TEXT, 6.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchas tareas', 'Requiere mucha lectura']::TEXT[], '2023-11-30T00:00:00+00:00'::TIMESTAMPTZ, 'a2e66aebfa787abdc119f5b4fb60007bd3356539aa6fd5150e8ee58ffe81e3d6'::TEXT, ARRAY[981]::BIGINT[])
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

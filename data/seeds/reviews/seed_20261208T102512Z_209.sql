-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=209
-- TEC-DATA-META years=2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:25:54.821273+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (209::BIGINT, 'Explica mal, pero la materia es facil y las evaluaciones que hace (26% de la nota) son regaladas. No califica mal, pero si de verdad quiere aprender en clases, esta no es la opcion. No pasa lista.'::TEXT, 8.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '738fad2646e8cc3bed8a9bcf6f35bc5e5450ceb2edef2250785f437c09d4ae7f'::TEXT, ARRAY[630]::BIGINT[]),
    (209::BIGINT, 'Definitivamente hay peores. Honestamente, no le entendí nada nunca. Las evaluaciones que él hace son sencillas, aunque por culpa del nuevo coordinador, los parciales tienden a ser más "creativos", por lo que el curso no es tan fácil como antes. Nunca pasó lista.'::TEXT, 6.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-11-13T00:00:00+00:00'::TIMESTAMPTZ, '1c968a6d916b192e292260fc23fc9c73f754b7e96bdf707bc92cd80c5411ef72'::TEXT, ARRAY[922]::BIGINT[]),
    (209::BIGINT, 'Muy respetuoso y amable, intenta enseñar con funfacts. Tarda muchísimo en subir las notas de cualquier cosa, pero cuando califica es demasiado comprensivo. Siempre atiende dudas y no hace sentir que son tontas'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-07-28T00:00:00+00:00'::TIMESTAMPTZ, '95d56aeda0df1ac9085cb51c9f35d1f60663982b1fc6139a78a68815cd854951'::TEXT, ARRAY[3257]::BIGINT[]),
    (209::BIGINT, 'A ver... El profe como ser humano es un tejon, legal que si. Sin embargo, sus explicaciones suelen ser un tanto confusas ya que el se suele trabar mucho. Hace muchos ejercicios del libro, sin embargo repito, se suele trabajr mucho. Califica super suave. En general, recomendadisimo.'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-07-24T00:00:00+00:00'::TIMESTAMPTZ, '9186d6eeba9b77300e74eb447f78a777d1de455bd0dfbdef5173460860f1dcdf'::TEXT, ARRAY[630]::BIGINT[]),
    (209::BIGINT, 'La verdad matricule con el con un poco de miedo pero me pareció un buen profe, no es el mejor explicando (casi ninguno de la escuela de física), es amable, busca que la clase sea entretenida los quices son en el GAAP y ayuda mucho en consulta, estudie con exámenes viejos y le va bien.'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Brinda apoyo', 'Tomaría su clase nuevamente']::TEXT[], '2026-07-21T00:00:00+00:00'::TIMESTAMPTZ, 'a34de0f5e7d4e4dc68920140eb83533b5f8d343cba3206415e221126c27ba1fb'::TEXT, ARRAY[922]::BIGINT[]),
    (209::BIGINT, 'El profe explica bien la materia. Lo único que al resolver integrales no las explica entonces tiene que andar bien de integrales para entender algunas cosas, pero si usted tiene una duda el se la reponde de los mas bien. Los quizzes los deja para la casa y son marque con x.'::TEXT, 8.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2026-07-09T00:00:00+00:00'::TIMESTAMPTZ, 'e54e608ca583c6ab77f0daf6e3d902d2ab49e569cbb8a47e0d05c0daedc1ce23'::TEXT, ARRAY[922]::BIGINT[]),
    (209::BIGINT, 'El profe tarda demasiado en calificar los trabajos y tiende a no responder los mensajes o correos'::TEXT, 4.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria']::TEXT[], '2026-06-30T00:00:00+00:00'::TIMESTAMPTZ, '18b9a998f0353dbedd406c33015aeb0a7bf23058369816e7690f6a5af256931a'::TEXT, ARRAY[630]::BIGINT[]),
    (209::BIGINT, 'Clases regulares, califica suave, no hay mucho que decir, si se quedo sin opciones esta no es mala opcion, puede tomarla y seguramente no se arrepienta.'::TEXT, 4.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Aspectos de calificación claros', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2026-06-30T00:00:00+00:00'::TIMESTAMPTZ, '66a4e59ad528fa50ff353582819ae0a9a3c12c7f8eb8df6e6a1d345cd33f41b8'::TEXT, ARRAY[630, 3021]::BIGINT[]),
    (209::BIGINT, 'El profe no explica muy bien, pero la materia es sencilla, si hace ejercicios y lleva la materia al día lo pasa super fácil, practique con examenes viejos y explique su procedimiento en todo momento, y si usted sabe que está malo, solo explique él por qué y puede que le de puntos, califica suave.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'La participación importa', 'Tomaría su clase nuevamente']::TEXT[], '2026-06-21T00:00:00+00:00'::TIMESTAMPTZ, 'ffe9317de6e360a0582f6502874cf5fede6e78555a7971b1f720c3436761a0d9'::TEXT, ARRAY[630]::BIGINT[]),
    (209::BIGINT, 'Si uno le pone de fijo pasa porque explica bien (aunque el mae se enreda un montón en las clases de las mañanas, OJO). Califica súper suave, hasta da puntos si uno se equivoca en procedimiento pero explicas el porqué sabes que está malo. Dura mil años calificando y subiendo evaluaciones extras.'::TEXT, 10.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2025-12-13T00:00:00+00:00'::TIMESTAMPTZ, '332dabb2c02fa954b4494765517b34bd189906e96fc9e8c123c470ca7a814094'::TEXT, ARRAY[922]::BIGINT[])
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

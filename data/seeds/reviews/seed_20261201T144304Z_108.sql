-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=108
-- TEC-DATA-META years=2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-01T14:43:13.695656+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (108::BIGINT, 'Clases larga, pero da receso como de 20 minutos. Todos los trabajos fueron en grupos de 3, así que ojalá matricule con sus amigos, o escoja buena gente para trabajar. Hay posibilidad de eximirse en el ultimo examen. Y para los quices y examenes use varias ia, con solo una le va a fallar.'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Clases largas', 'Deja trabajos largos']::TEXT[], '2026-11-28T00:00:00+00:00'::TIMESTAMPTZ, '4768658ea53fb7f25d49705f9e212ae377e0d7ee23c3ea2b90430cca0066a957'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Es una persona difícil de tratar, no le gusta que le lleven la contraria ni que le cuestionen nada. El curso es sencillo de pasar, pero se vuelve pesado si no sabe ignorar las actitudes de la profesora. Si usted tiene participaciones de valor y demuestra interés en el curso le va bien.'::TEXT, 8.0::NUMERIC(3,1), 4.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'La participación importa', 'Clases largas']::TEXT[], '2026-07-17T00:00:00+00:00'::TIMESTAMPTZ, 'f76dd0f353c0bae1a97559c47d70fa1cd1afabc190183d3e8184a22d8f3a6d2d'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Es una profe estricta, pero cumple con su rol, de enseñar y que el estudiante entienda el tema'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Requiere mucha lectura', 'La participación importa']::TEXT[], '2026-02-02T00:00:00+00:00'::TIMESTAMPTZ, '31f8093fec66842cdd603fb8c40b10f75a09f37738e43e7c9ae7da09ad80dc65'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Hace que un curso de 2 créditos te genere más problemas que el sobrepeso de la misma docente.'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('5','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clase fácil']::TEXT[], '2025-12-12T00:00:00+00:00'::TIMESTAMPTZ, 'cde7655d7d73b37f118f6f8d29bd83704261872f47ad4aa5ee48a2313397e03d'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Se puede ganar el curso porque es demasiado fácil, pero la profesora es necia, repugnante y se enreda sola, si tiene la posibilidad de matricular con alguien más hágalo, si no igual lo puede llevar pero no le haga mucho caso a la señora.'::TEXT, 10.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2025-11-25T00:00:00+00:00'::TIMESTAMPTZ, '3410b6c6c6aaac1da56f6c8e179213bc6375f0e80f42425d394f8731a5846894'::TEXT, ARRAY[629]::BIGINT[]),
    (108::BIGINT, 'Las clases son super largas y aburridas, califica como a ella se le ocurre, no se meta con ella porque lo agarra entre ojos, trate de llevarlo virtual y apuntar los ejemplos que da en clases porque hace preguntas de eso en los exámenes que suelen ser difíciles, no la recomiendo.'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases largas', 'Exámenes retadores']::TEXT[], '2025-11-20T00:00:00+00:00'::TIMESTAMPTZ, '99a93c037a4be8798cccd1e5d11ba99ca64b57414e89fe9590793463a0efb78c'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Las clases son pésimas, aburridas y pesadas. En clases de 2 créditos parece que fueran de 4. Pasa cancelando clases. Los exámenes contienen muchas cosas que ella no explica y califica como si diera las clases bien. Si pueden mejor no la matriculen, sería un error enorme.'::TEXT, 4.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Requiere mucha lectura']::TEXT[], '2025-10-31T00:00:00+00:00'::TIMESTAMPTZ, 'fee3f2e2c754f21d907f942e8ea4a2a2b44ada748c96d3e106d1e3c8f8416595'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Las clases súper largas y aburridas. Los trabajos y tareas los califica como le da la gana, le encanta bajar puntos por todo. Como persona no me pareció tan insoportable como dicen, pero como profesora es terrible.'::TEXT, 6.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases largas', 'Deja trabajos largos']::TEXT[], '2025-06-26T00:00:00+00:00'::TIMESTAMPTZ, '71226b62658b11ed2999fe5957c4c75fb0ff94797b1fd146bed633671cb281e4'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Su forma de enseñar están mala que resulta tan ridículo como su apellido. Además sus clases parecen dignas de un performer humorístico, ya que cada clase es un remate más malo y decadente que la anterior, de ahí el motivo de la etiqueta "muy cómico" del comentario acotado por mi persona.'::TEXT, 2.0::NUMERIC(3,1), 2.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clase fácil', 'Muy cómico']::TEXT[], '2025-03-10T00:00:00+00:00'::TIMESTAMPTZ, '7424e20f251e3a284bd6bd2f2d8b26d2ce71eb909e595ba63a6ec0ebf0038898'::TEXT, ARRAY[2445]::BIGINT[]),
    (108::BIGINT, 'Los que la critican es que todavía no han caído a la realidad y la magnitud de la institución a la cual perteneces, bienvenidos al nivel de exigencia que se espera en cualquier curso del ITCR, aquí nadie le va a regalar nada y tiene que estudiar para cualquier curso .'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Respetado por los estudiantes', 'Inspirador', 'Da crédito extra']::TEXT[], '2025-02-22T00:00:00+00:00'::TIMESTAMPTZ, 'b723f3696162fa2d0d3ad1281376fa9496664fc8a724b2f761e5ade2a33be998'::TEXT, ARRAY[2456]::BIGINT[])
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

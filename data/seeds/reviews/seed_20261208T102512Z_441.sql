-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=441
-- TEC-DATA-META years=2023,2024,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:37.127327+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (441::BIGINT, 'Explica bien, cumple con el cronograma, el día que se entrega tareas ese día se hace la evaluación, por lo que ya uno ha estudiado'::TEXT, 4.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Brinda apoyo', 'Deja trabajos largos', 'Tomaría su clase nuevamente']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '7e51914eaf1d45d8753881007d8d7874060a9547c4644ee6f968e36f9a843d43'::TEXT, ARRAY[1763]::BIGINT[]),
    (441::BIGINT, 'Es un curso que si requiere darle su tiempo, el profesor sabe pero no tiene mucha profundidad. Todas las evaluaciones son largas y demandantes. Si se aprende, si es responsable y tiene buen grupo se pasa tranquilo'::TEXT, 6.0::NUMERIC(3,1), 6.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Muchas tareas', 'Clases largas']::TEXT[], '2026-07-02T00:00:00+00:00'::TIMESTAMPTZ, 'cddfbae718a864e72f53a38be398fa2182583b1864e314bce7356f144c4485ec'::TEXT, ARRAY[1763]::BIGINT[]),
    (441::BIGINT, 'Es bueno, de hecho sabe mucho y es muy justo. El curso es super pasable pero hay que prestar mucha atención y seguirlo al pie de la letra a cómo el quiere. El califica justo y es muy buen profe. Muy buen profe y curso pasable.'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases largas', 'Deja trabajos largos']::TEXT[], '2026-06-26T00:00:00+00:00'::TIMESTAMPTZ, '55cd43a5831458fcef967c62fd111e4b986887773675d2d5b9e8a5d044b2334b'::TEXT, ARRAY[1739]::BIGINT[]),
    (441::BIGINT, 'Si quiere que le regalen el curso, busque otro profe. Pero con Balaam se aprende bastante, el curso es útil para la carrera y para la vida. Las tareas y los exámenes son bastante largos (de 3 a 4 horas). Personalmente considero que este curso debería ser asistido por computadora'::TEXT, 8.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Clases largas', 'Deja trabajos largos']::TEXT[], '2025-12-11T00:00:00+00:00'::TIMESTAMPTZ, '7c758a1b93c1680b39072aaaaacac924779fa9af5dcb266b0198843a6bed36a6'::TEXT, ARRAY[1763]::BIGINT[]),
    (441::BIGINT, 'El profe es muy bueno para este curso, es totalmente lo contrario a computación industrial. En este curso uno en verdad aprende, también hay que ser autodidacta con los ejercicios que él deja, pero brinda bastante ayuda y es muy bueno. Métalo sin miedo'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['La participación importa', 'Respetado por los estudiantes', 'Exámenes retadores']::TEXT[], '2025-07-17T00:00:00+00:00'::TIMESTAMPTZ, '30fbb6fdbe4f48468b211c32adc112451bce8d1a78b9fcd795bae0b14030b8ce'::TEXT, ARRAY[1763]::BIGINT[]),
    (441::BIGINT, 'La dificultad de exámenes y tareas esta muy por encima de lo visto en clase, eso lo obliga a usted a estudiar por su cuenta, pero se aprende bastante'::TEXT, 4.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY['Clases largas', 'Deja trabajos largos', 'Exámenes retadores']::TEXT[], '2025-06-27T00:00:00+00:00'::TIMESTAMPTZ, '29d80e27b9b766448fb83dad08c9adc692441888a688f61ddc35db8dad3bb632'::TEXT, ARRAY[1739]::BIGINT[]),
    (441::BIGINT, 'Si quieren pasar el curso no matriculen con él. No sabe explicar su materia y deja evaluaciones sumamente complicadas que son totalmente diferentes a lo visto en clases. Es un curso de Access que al día de hoy es una herramienta totalmente obsoleta.'::TEXT, 2.0::NUMERIC(3,1), 3.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('70','')::SMALLINT, NULL::SMALLINT, ARRAY['Califica con rigor', 'Asistencia obligatoria', 'Deja trabajos largos']::TEXT[], '2024-10-22T00:00:00+00:00'::TIMESTAMPTZ, '57e4af9b8e60a8e8c707ed2a5fe0e5129f8814c2a3ce21f966b9e8a0ebf98b05'::TEXT, ARRAY[1739]::BIGINT[]),
    (441::BIGINT, 'Si usted quiere aprender lleve con él, eso sí, va a pasar luchando todo el semestre. Los examenes son duros. Vaya a todas las clases, aproveche consulta y una vez el profe deje las tareas, pongase a hacerlas ese mismo día, para que quedar burnout por una semana.'::TEXT, 4.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Deja trabajos largos', 'Exámenes retadores']::TEXT[], '2024-01-15T00:00:00+00:00'::TIMESTAMPTZ, '20ea9b9153a6ff4eaf579cae7ddc5556fcbeda8638f8aeb56d1c43633130e9d4'::TEXT, ARRAY[1739]::BIGINT[]),
    (441::BIGINT, 'Si lo lleva con el va a aprender demasiado, tanto el uso de la herramienta como su aplicacion. Es un curso que se siente de 5 creditos pero lo vale, si le interesa la parte de soluciones informaticas metalo con el, si no ahorrese pasar toda la noche haciendo un examen de 12 horas'::TEXT, 2.0::NUMERIC(3,1), 8.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('75','')::SMALLINT, NULL::SMALLINT, ARRAY['La participación importa', 'Asistencia obligatoria', 'Exámenes retadores']::TEXT[], '2023-11-24T00:00:00+00:00'::TIMESTAMPTZ, 'b2dfe2c27e853dbf667e4bf5876165b1f70136761e857166021ea877f7ebbd73'::TEXT, ARRAY[1739]::BIGINT[])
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

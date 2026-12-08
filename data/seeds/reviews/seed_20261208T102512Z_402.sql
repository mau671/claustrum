-- ============================================================================
-- REVIEWS DELTA SEED
-- ============================================================================
-- TEC-DATA-META scope=reviews
-- TEC-DATA-META professor_id=402
-- TEC-DATA-META years=2020,2025,2026
-- TEC-DATA-META term_external_keys=
-- TEC-DATA-META generated_at_utc=2026-12-08T10:26:34.708179+00:00

BEGIN;
SET LOCAL search_path = public;

WITH review_input (
  professor_id, comment, ease_score, quality_score, clarity_score, fairness_score,
  attendance_required, grade_received, engagement_level, tags, created_at, import_key, course_ids
) AS (
  VALUES 
    (402::BIGINT, 'El profe en general es bastante chill, aunque a veces parece que no quiere estar en clase, dependiendo del día. El curso si es bastante pesado, muchos proyectos pero lograble. Tengan cuidado con el 4to proyecto ya que sí es bastante pesado. Hay un examen final de diseño pero no es la gran cosa.'::TEXT, 8.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Muchas tareas', 'Respetado por los estudiantes']::TEXT[], '2026-12-04T00:00:00+00:00'::TIMESTAMPTZ, '8c3ed5dce61326dccbd58f5f93887f826f8ec32a6e8e6b713f160888b3c7be4c'::TEXT, ARRAY[2971]::BIGINT[]),
    (402::BIGINT, 'No hay mucho que decir, es solo llegar y realizar la practica. Siempre está dispuesto a ayudar en caso de que las mediciones no coincidan con la teoría. Los examenes son simples y el proyecto también'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF(NULL,'')::SMALLINT, NULL::SMALLINT, ARRAY['Asistencia obligatoria', 'Brinda apoyo']::TEXT[], '2025-12-15T00:00:00+00:00'::TIMESTAMPTZ, '7284d6f3c0f24857d3f2a3e979ebc86b85fd64a079b89ae5b4b56909375a5581'::TEXT, ARRAY[2968]::BIGINT[]),
    (402::BIGINT, 'Muy buen profesor, explica cualquier duda que uno tenga, le sabe a cualquier tema. Lo único son las rubricas que se saca pero por lo general es buen profe, no califa duro y el curso con él se pasa fácil.'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('80','')::SMALLINT, NULL::SMALLINT, ARRAY[]::TEXT[], '2025-12-11T00:00:00+00:00'::TIMESTAMPTZ, 'a3b5126ca2ee1966fccb8e5fdd768b560b33651d39e5010748537cd695ee3b42'::TEXT, ARRAY[2971]::BIGINT[]),
    (402::BIGINT, 'Excelente tanto como profesor como persona, el que no aprende es porque no quiere, deja asignaciones de puntos extras para el que lo necesite'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Da crédito extra', 'Clases excelentes']::TEXT[], '2025-12-02T00:00:00+00:00'::TIMESTAMPTZ, 'afc1609874ae0195de06bb5c174f7ba85206444537210f379bc0a261599a2da4'::TEXT, ARRAY[2973]::BIGINT[]),
    (402::BIGINT, 'Es un gran profesor, explica algo rápido pero bastante claro y trata de que todos entiendan. Es un poco estricto con las calificaciones, pero realmente no es para nada difícil.'::TEXT, 6.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Aspectos de calificación claros', 'Brinda apoyo', 'Clases excelentes']::TEXT[], '2025-07-21T00:00:00+00:00'::TIMESTAMPTZ, '0c87716fbea5aab88d57eeeb14f1d43400583a6c6e4b1b5755a7aa0c491f2fc2'::TEXT, ARRAY[2973]::BIGINT[]),
    (402::BIGINT, 'Excelente profesor. No lo logré conocer antes de que se fuera, pero que dicha que logre tenerlo como profe después de que volviera. Explica muy bien, ayuda bastante a los estudiantes, y los exámenes y proyectos son acorde a lo que ha enseñado. Además de eso, un amor como persona.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('85','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Aspectos de calificación claros', 'Tomaría su clase nuevamente']::TEXT[], '2025-07-01T00:00:00+00:00'::TIMESTAMPTZ, '6f5409c99032a4764495c3d9902a3d55102bf32875a70b6f22385d656130a039'::TEXT, ARRAY[2973]::BIGINT[]),
    (402::BIGINT, 'Llegó a mitad del semestre, pero se ve que le sabe bastante, explica algo rápido y enredado, no tiene problema con ayudar, tal vez solo necesita un poco de tiempo para adaptarse y ver como esta la situación en la carrera porque lleva un tiempo sin dar clases'::TEXT, 6.0::NUMERIC(3,1), 7.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Deja trabajos largos']::TEXT[], '2025-06-26T00:00:00+00:00'::TIMESTAMPTZ, 'f48f4585e156b0e032e7c0d93a2c7362f47d4b727d486cdae5e7bdbf4c2bbc05'::TEXT, ARRAY[2973]::BIGINT[]),
    (402::BIGINT, 'El profe es super bueno, domina totalmente el tema, además ayuda muchísimo y responde a dudas super rápido, matricularía con el otra vez sin dudarlo'::TEXT, 10.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('100','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Da buena retroalimentación', 'Respetado por los estudiantes']::TEXT[], '2025-06-23T00:00:00+00:00'::TIMESTAMPTZ, 'a7939680fd691aa25facdb71d5228ee34adfed06c3317b7b8b31cf877645d87a'::TEXT, ARRAY[2971]::BIGINT[]),
    (402::BIGINT, 'Es un profesor muy bueno. Los proyectos y talleres son muy interesantes. Explica mucho de como se están usando los temas vistos en la industria. Las explicaciones algunas veces son enredadas por lo que hay que ver los videos de la clase para repasar.'::TEXT, 6.0::NUMERIC(3,1), 9.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), FALSE::BOOLEAN, NULLIF('90','')::SMALLINT, NULL::SMALLINT, ARRAY['Muy cómico', 'Inspirador', 'Tomaría su clase nuevamente']::TEXT[], '2020-08-16T00:00:00+00:00'::TIMESTAMPTZ, 'cbba82a75db03a65a04785ed82dcce059ee5aba6c0deafb58c3e388e9ea6ce60'::TEXT, ARRAY[2985]::BIGINT[]),
    (402::BIGINT, 'Buen profe que conoce bastante de su clase. Aunque algunas veces las clases se hacen un poco tediosos no son tan largos y hace talleres para ayudarle a uno en ciertos proyectos o tareas, algo que me he enterado que no todos lo hacen.'::TEXT, 8.0::NUMERIC(3,1), 10.0::NUMERIC(3,1), NULL::NUMERIC(3,1), NULL::NUMERIC(3,1), TRUE::BOOLEAN, NULLIF('95','')::SMALLINT, NULL::SMALLINT, ARRAY['Da buena retroalimentación', 'Aspectos de calificación claros', 'Brinda apoyo']::TEXT[], '2020-02-03T00:00:00+00:00'::TIMESTAMPTZ, 'c322bd1118bab6b0df25764110875347e8d4abb7a822eff500537ab72812e668'::TEXT, ARRAY[2971]::BIGINT[])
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

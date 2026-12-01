-- ============================================================================
-- TEC-DATA DELTA SEED
-- ============================================================================
-- TEC-DATA-META schema_revision=0806af3d0e829109f340f212fb0d3eddc770348f72b0c6a0059573d68982a596
-- TEC-DATA-META environment_id=127.0.0.1|postgres
-- TEC-DATA-META scope=offering
-- TEC-DATA-META years=2026
-- TEC-DATA-META term_external_keys=2026_A_1,2026_B_1,2026_B_2,2026_B_3,2026_B_4,2026_B_5,2026_B_6,2026_B_7,2026_C_1,2026_C_2,2026_C_3,2026_H_1,2026_H_2,2026_H_3,2026_H_4,2026_H_5,2026_H_6,2026_I_1,2026_I_2,2026_M_1,2026_M_10,2026_M_11,2026_M_12,2026_M_2,2026_M_3,2026_M_4,2026_M_5,2026_M_6,2026_M_7,2026_M_8,2026_M_9,2026_N_1,2026_S_1,2026_S_2,2026_T_1,2026_T_2,2026_T_3,2026_T_4,2026_V_1
-- TEC-DATA-META data_fingerprint=9f4806729f262350095026cfca533b51a3d9ac8361435c833cdcf9643d6ae119
-- TEC-DATA-META generated_at_utc=2026-12-01T13:51:49.089393+00:00

BEGIN;
SET LOCAL TIME ZONE 'UTC';

-- table: professor
INSERT INTO public.professor
  (id, full_name)
VALUES
  (1350, E'DEGRACIA NUÑEZ CARLOS ALBERTO')
ON CONFLICT (full_name) DO UPDATE SET is_active = TRUE, deactivated_at = NULL, updated_at = NOW();

-- table: group_type
UPDATE public.group_type AS t
SET
  name = nv.name::TEXT,
  is_active = TRUE,
  updated_at = NOW()
FROM (VALUES
  (E'RN', E'Rn'),
  (E'TUTORIA', E'Tutoria')
) AS nv (code, name)
WHERE t.code = nv.code;

-- table: course_type
UPDATE public.course_type AS t
SET
  name = nv.name::TEXT,
  is_active = TRUE,
  updated_at = NOW()
FROM (VALUES
  (E'CENTROS DE FORMACION', E'Centros De Formacion'),
  (E'CURSO COMUN', E'Curso Comun'),
  (E'CURSO UNICO', E'Curso Unico'),
  (E'ELECTIVA COMUN', E'Electiva Comun'),
  (E'ELECTIVA UNICA', E'Electiva Unica'),
  (E'LABORATORIO COMUN', E'Laboratorio Comun'),
  (E'LABORATORIO UNICO', E'Laboratorio Unico'),
  (E'OPTATIVO UNICO', E'Optativo Unico'),
  (E'TRABAJO FINAL DE GRADUACION', E'Trabajo Final De Graduacion')
) AS nv (code, name)
WHERE t.code = nv.code;

-- table: room
INSERT INTO public.room
  (campus_id, building, number)
VALUES
  (1, E'SIC', 1)
ON CONFLICT (campus_id, building, number) DO UPDATE SET updated_at = NOW();

-- table: course_offering
INSERT INTO public.course_offering
  (id, course_id, campus_id, academic_unit_id, academic_term_id, credits_snapshot, weekly_hours_snapshot, course_type)
VALUES
  (11245, 1323, 1, 12, 117, 4, 11, E'CURSO UNICO'),
  (11246, 833, 3, 17, 45, 0, 2, E'CENTROS DE FORMACION'),
  (11247, 871, 3, 17, 45, 0, 2, E'CENTROS DE FORMACION'),
  (11248, 404, 3, 25, 27, 6, 46, E'CURSO UNICO'),
  (11249, 394, 3, 25, 27, 6, 46, E'CURSO UNICO'),
  (11250, 4154, 3, 67, 102, 8, 24, E'TRABAJO FINAL DE GRADUACION'),
  (11251, 1288, 19, 12, 117, 3, 11, E'CURSO UNICO')
ON CONFLICT (course_id, campus_id, academic_unit_id, academic_term_id) DO UPDATE SET credits_snapshot = EXCLUDED.credits_snapshot, weekly_hours_snapshot = EXCLUDED.weekly_hours_snapshot, course_type = EXCLUDED.course_type, is_active = TRUE, deactivated_at = NULL, updated_at = NOW();
UPDATE public.course_offering AS t
SET
  weekly_hours_snapshot = nv.weekly_hours_snapshot::INTEGER,
  is_active = TRUE,
  deactivated_at = NULL,
  updated_at = NOW()
FROM (VALUES
  (7481, 6)
) AS nv (id, weekly_hours_snapshot)
WHERE t.id = nv.id::BIGINT;
UPDATE public.course_offering SET is_active = FALSE, deactivated_at = NOW(), updated_at = NOW() WHERE id = ANY(ARRAY[11031]::BIGINT[]) AND academic_term_id = ANY(ARRAY[3, 6, 21, 22, 23, 24, 25, 26, 27, 40, 41, 42, 43, 44, 45, 52, 53, 54, 59, 60, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 101, 102, 111, 112, 113, 114, 117]::BIGINT[]);

-- table: course_offering_group
INSERT INTO public.course_offering_group
  (id, course_offering_id, group_code, group_type, capacity)
VALUES
  (18296, 11245, 20, E'SEMIPRESENCIAL', 25),
  (18297, 7349, 3, E'TUTORIA', 3),
  (18298, 11246, 1, E'VIRTUAL', 42),
  (18299, 11247, 1, E'VIRTUAL', 40),
  (18300, 11248, 1, E'VIRTUAL', 32),
  (18301, 11249, 1, E'VIRTUAL', 32),
  (18302, 11250, 1, E'REGULAR', 20),
  (18303, 11251, 50, E'SEMIPRESENCIAL', 30)
ON CONFLICT (course_offering_id, group_code) DO UPDATE SET group_type = EXCLUDED.group_type, capacity = EXCLUDED.capacity, is_active = TRUE, deactivated_at = NULL, updated_at = NOW();
UPDATE public.course_offering_group AS t
SET
  capacity = nv.capacity::INTEGER,
  is_active = TRUE,
  deactivated_at = NULL,
  updated_at = NOW()
FROM (VALUES
  (17919, 43),
  (17921, 29),
  (17922, 39),
  (17952, 20),
  (17956, 29),
  (17957, 28),
  (17958, 24),
  (17959, 18),
  (17961, 21),
  (17980, 18),
  (17981, 20),
  (17982, 15),
  (17983, 22),
  (17984, 17),
  (5166, 33),
  (17992, 31),
  (17993, 30),
  (17994, 29),
  (17995, 31),
  (17996, 26),
  (18286, 30),
  (18112, 37),
  (18119, 39),
  (18125, 27),
  (18126, 39),
  (18127, 37),
  (18130, 39),
  (18131, 23),
  (18151, 31),
  (18176, 24),
  (18182, 32),
  (18187, 23),
  (17710, 29),
  (18219, 22),
  (18245, 30),
  (18246, 29),
  (18288, 19),
  (18257, 30),
  (18261, 41),
  (18264, 39),
  (18268, 32),
  (18269, 37),
  (18270, 38),
  (18271, 37)
) AS nv (id, capacity)
WHERE t.id = nv.id::BIGINT;
UPDATE public.course_offering_group AS t
SET
  group_type = nv.group_type::TEXT,
  capacity = nv.capacity::INTEGER,
  is_active = TRUE,
  deactivated_at = NULL,
  updated_at = NOW()
FROM (VALUES
  (18180, E'VIRTUAL', 32)
) AS nv (id, group_type, capacity)
WHERE t.id = nv.id::BIGINT;
UPDATE public.course_offering_group AS t
SET
  group_type = nv.group_type::TEXT,
  is_active = TRUE,
  deactivated_at = NULL,
  updated_at = NOW()
FROM (VALUES
  (18204, E'SEMIPRESENCIAL')
) AS nv (id, group_type)
WHERE t.id = nv.id::BIGINT;
UPDATE public.course_offering_group g SET is_active = FALSE, deactivated_at = NOW(), updated_at = NOW() WHERE g.id = ANY(ARRAY[18053]::BIGINT[]) AND EXISTS (SELECT 1 FROM public.course_offering co WHERE co.id = g.course_offering_id AND co.academic_term_id = ANY(ARRAY[3, 6, 21, 22, 23, 24, 25, 26, 27, 40, 41, 42, 43, 44, 45, 52, 53, 54, 59, 60, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 101, 102, 111, 112, 113, 114, 117]::BIGINT[]));

-- table: course_offering_group_professor
INSERT INTO public.course_offering_group_professor
  (id, course_offering_group_id, professor_id)
VALUES
  (19225, 18296, 384),
  (19226, 17867, 186),
  (19227, 12287, 998),
  (19228, 18297, 375),
  (19229, 18298, 152),
  (19230, 18299, 163),
  (19231, 6437, 213),
  (19232, 6397, 1130),
  (19233, 2914, 1130),
  (19234, 2939, 1130),
  (19235, 2152, 1130),
  (19236, 7315, 1130),
  (19237, 1114, 205),
  (19238, 18300, 71),
  (19239, 18301, 71),
  (19240, 18302, 220),
  (19241, 18151, 256),
  (19242, 6712, 1350),
  (19243, 11977, 719),
  (19244, 17671, 538),
  (19245, 12021, 553),
  (19246, 12717, 120),
  (19247, 12736, 890),
  (19248, 18303, 422),
  (19249, 12421, 770),
  (19250, 12765, 600),
  (19251, 12441, 292)
ON CONFLICT (course_offering_group_id, professor_id) DO UPDATE SET is_active = TRUE, deactivated_at = NULL, updated_at = NOW();
UPDATE public.course_offering_group_professor gp SET is_active = FALSE, deactivated_at = NOW(), updated_at = NOW() WHERE gp.id = ANY(ARRAY[4893, 5188, 8120, 8883, 11095, 11200, 12074, 12502, 12577, 12578, 12721, 12790, 12807, 13080, 13095, 13135, 18249, 18669, 18673, 18718, 18778, 18947, 19055]::BIGINT[]) AND EXISTS (SELECT 1 FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = gp.course_offering_group_id AND co.academic_term_id = ANY(ARRAY[3, 6, 21, 22, 23, 24, 25, 26, 27, 40, 41, 42, 43, 44, 45, 52, 53, 54, 59, 60, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 101, 102, 111, 112, 113, 114, 117]::BIGINT[]));

-- table: course_offering_meeting
INSERT INTO public.course_offering_meeting
  (id, course_offering_group_id, weekday, starts_at, ends_at, classroom, room_id)
VALUES
  (25637, 18296, 1, '07:00:00', '10:50:00', E'UTN-601', (SELECT r.id FROM public.room r WHERE r.building = 'UTN' AND r.number = 601 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18296))),
  (25638, 18296, 2, '07:00:00', '10:50:00', E'UTN-601', (SELECT r.id FROM public.room r WHERE r.building = 'UTN' AND r.number = 601 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18296))),
  (25639, 18296, 3, '07:00:00', '09:50:00', E'UTN-601', (SELECT r.id FROM public.room r WHERE r.building = 'UTN' AND r.number = 601 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18296))),
  (24946, 17996, 1, '07:30:00', '11:20:00', E'F9-007', (SELECT r.id FROM public.room r WHERE r.building = 'F9' AND r.number = 7 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17996))),
  (24947, 17996, 3, '07:30:00', '11:20:00', E'F9-007', (SELECT r.id FROM public.room r WHERE r.building = 'F9' AND r.number = 7 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17996))),
  (25640, 18297, 3, '18:00:00', '20:50:00', E'F1-004', (SELECT r.id FROM public.room r WHERE r.building = 'F1' AND r.number = 4 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18297))),
  (25641, 18298, 1, '09:30:00', '12:20:00', NULL, NULL),
  (25642, 18299, 4, '13:00:00', '15:50:00', NULL, NULL),
  (25643, 18300, 2, '17:00:00', '20:50:00', NULL, NULL),
  (25644, 18300, 4, '17:00:00', '20:50:00', NULL, NULL),
  (25645, 18301, 2, '17:00:00', '20:50:00', NULL, NULL),
  (25646, 18301, 4, '17:00:00', '20:50:00', NULL, NULL),
  (25647, 18302, 3, '18:00:00', '20:50:00', E'F1-004', (SELECT r.id FROM public.room r WHERE r.building = 'F1' AND r.number = 4 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18302))),
  (25648, 18303, 2, '10:40:00', '15:10:00', E'A-006', (SELECT r.id FROM public.room r WHERE r.building = 'A' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18303))),
  (25649, 18303, 3, '08:50:00', '16:05:00', E'A-006', (SELECT r.id FROM public.room r WHERE r.building = 'A' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18303))),
  (25650, 18303, 4, '08:50:00', '16:05:00', E'A-006', (SELECT r.id FROM public.room r WHERE r.building = 'A' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18303)))
ON CONFLICT (course_offering_group_id, weekday, starts_at, ends_at) DO UPDATE SET classroom = EXCLUDED.classroom, room_id = EXCLUDED.room_id, is_active = TRUE, deactivated_at = NULL, updated_at = NOW();
UPDATE public.course_offering_meeting AS t
SET
  classroom = nv.classroom::TEXT,
  room_id = nv.room_id::BIGINT,
  is_active = TRUE,
  deactivated_at = NULL,
  updated_at = NOW()
FROM (VALUES
  (24761, E'SIA-006', (SELECT r.id FROM public.room r WHERE r.building = 'SIA' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17920))),
  (24762, E'SIA-006', (SELECT r.id FROM public.room r WHERE r.building = 'SIA' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17920))),
  (24763, E'SIA-006', (SELECT r.id FROM public.room r WHERE r.building = 'SIA' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17920))),
  (24764, E'SIA-006', (SELECT r.id FROM public.room r WHERE r.building = 'SIA' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17921))),
  (24765, E'SIA-006', (SELECT r.id FROM public.room r WHERE r.building = 'SIA' AND r.number = 6 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17921))),
  (24766, E'SIC-001', (SELECT r.id FROM public.room r WHERE r.building = 'SIC' AND r.number = 1 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17921))),
  (24767, E'SIC-021', (SELECT r.id FROM public.room r WHERE r.building = 'SIC' AND r.number = 21 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17922))),
  (24768, E'SIC-021', (SELECT r.id FROM public.room r WHERE r.building = 'SIC' AND r.number = 21 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17922))),
  (24769, E'SIC-021', (SELECT r.id FROM public.room r WHERE r.building = 'SIC' AND r.number = 21 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 17922))),
  (25004, E'D3-012', (SELECT r.id FROM public.room r WHERE r.building = 'D3' AND r.number = 12 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18029))),
  (25005, E'D3-012', (SELECT r.id FROM public.room r WHERE r.building = 'D3' AND r.number = 12 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18029))),
  (25006, E'D3-012', (SELECT r.id FROM public.room r WHERE r.building = 'D3' AND r.number = 12 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18029))),
  (25601, E'J08-103', (SELECT r.id FROM public.room r WHERE r.building = 'J08' AND r.number = 103 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18288))),
  (25602, E'J08-103', (SELECT r.id FROM public.room r WHERE r.building = 'J08' AND r.number = 103 AND r.campus_id = (SELECT co.campus_id FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = 18288)))
) AS nv (id, classroom, room_id)
WHERE t.id = nv.id::BIGINT;
UPDATE public.course_offering_meeting m SET is_active = FALSE, deactivated_at = NOW(), updated_at = NOW() WHERE m.id = ANY(ARRAY[25044, 25582, 25583]::BIGINT[]) AND EXISTS (SELECT 1 FROM public.course_offering_group g JOIN public.course_offering co ON co.id = g.course_offering_id WHERE g.id = m.course_offering_group_id AND co.academic_term_id = ANY(ARRAY[3, 6, 21, 22, 23, 24, 25, 26, 27, 40, 41, 42, 43, 44, 45, 52, 53, 54, 59, 60, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 101, 102, 111, 112, 113, 114, 117]::BIGINT[]));

COMMIT;

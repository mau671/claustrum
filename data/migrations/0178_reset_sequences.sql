-- 0178_reset_sequences.sql
-- Repair identity sequences that fell behind after imports inserted explicit ids.
--
-- Bulk catalog imports wrote course_offering, course_offering_group,
-- course_offering_group_professor and professor rows without advancing their
-- sequences, so the next insert reused an existing primary key. Keep this
-- idempotent: set each sequence to max(id) + 1 and mark it ready for nextval.

BEGIN;

SET LOCAL lock_timeout = '5s';

SELECT setval(
  pg_get_serial_sequence('public.course_offering', 'id'),
  COALESCE((SELECT max(id) FROM public.course_offering), 0) + 1,
  false
);

SELECT setval(
  pg_get_serial_sequence('public.course_offering_group', 'id'),
  COALESCE((SELECT max(id) FROM public.course_offering_group), 0) + 1,
  false
);

SELECT setval(
  pg_get_serial_sequence('public.course_offering_group_professor', 'id'),
  COALESCE((SELECT max(id) FROM public.course_offering_group_professor), 0) + 1,
  false
);

SELECT setval(
  pg_get_serial_sequence('public.professor', 'id'),
  COALESCE((SELECT max(id) FROM public.professor), 0) + 1,
  false
);

COMMIT;

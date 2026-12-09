-- 0180_repair_active_children.sql
-- One-time data repairs approved for the existing production state.
--
-- 1. Professors that still have active group links but whose entity row was
--    deactivated by an earlier sync/seed are reactivated. Historical links
--    are preserved; no junction is deleted.
-- 2. Meetings that are active under an inactive group or offering are
--    soft-deleted. They are not exposed by current reads, but the invariant
--    must be restored before the API parent guards are relied upon.
--
-- Study-plan campus junctions and MIL-1304 are repaired by the catalog
-- publisher after the junction-active flag fix; this migration does not
-- touch them. Idempotent and deletes no data.

BEGIN;

SET LOCAL lock_timeout = '5s';

UPDATE public.professor p
SET is_active = TRUE,
    deactivated_at = NULL
WHERE p.is_active = FALSE
  AND EXISTS (
    SELECT 1
    FROM public.course_offering_group_professor gp
    WHERE gp.professor_id = p.id
      AND gp.is_active = TRUE
  );

UPDATE public.course_offering_meeting m
SET is_active = FALSE,
    deactivated_at = NOW()
FROM public.course_offering_group g
JOIN public.course_offering co ON co.id = g.course_offering_id
WHERE m.course_offering_group_id = g.id
  AND m.is_active = TRUE
  AND (g.is_active = FALSE OR co.is_active = FALSE);

COMMIT;

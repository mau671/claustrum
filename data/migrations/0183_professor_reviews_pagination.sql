-- 0183_professor_reviews_pagination.sql
-- Optimizes public.get_professor_reviews_public so pagination happens before
-- the expensive per-review work.
--
-- Before: every approved review of the professor went through the courses
-- jsonb_agg lateral, the course filter, the reaction grouping and the total
-- count, and only then LIMIT/OFFSET sliced ~10 rows. A professor with hundreds
-- of reviews paid for all of them on every page.
--
-- After: the filtered set is ordered and paginated first, and the courses JSON
-- and reaction counts are computed only for the page that is returned.
--
-- It also casts the parameter instead of the column
-- (professor_id = $1::bigint instead of professor_id::text = $1) so the
-- (professor_id, created_at DESC) index can be used. Same behavior for
-- non-numeric ids: the CASE yields NULL and the function returns no rows.

BEGIN;

SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE FUNCTION public.get_professor_reviews_public(
  p_professor_id TEXT,
  p_limit INTEGER DEFAULT 10,
  p_offset INTEGER DEFAULT 0,
  p_user_id UUID DEFAULT NULL,
  p_course_ids INTEGER[] DEFAULT NULL
)
RETURNS TABLE (
  review_id BIGINT,
  professor_id TEXT,
  courses JSONB,
  comment TEXT,
  ease_score NUMERIC,
  quality_score NUMERIC,
  clarity_score NUMERIC,
  fairness_score NUMERIC,
  attendance_required BOOLEAN,
  grade_received TEXT,
  engagement_level SMALLINT,
  tags TEXT[],
  status public.professor_review_status,
  created_at TIMESTAMPTZ,
  like_count BIGINT,
  dislike_count BIGINT,
  my_reaction TEXT,
  total_count BIGINT
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  WITH filtered AS (
    SELECT
      pr.id AS review_id,
      pr.professor_id::text AS professor_id,
      pr.comment,
      pr.ease_score,
      pr.quality_score,
      pr.clarity_score,
      pr.fairness_score,
      pr.attendance_required,
      pr.grade_received,
      pr.engagement_level,
      pr.tags,
      pr.status,
      pr.created_at
    FROM public.professor_review pr
    WHERE pr.professor_id = CASE
        WHEN p_professor_id ~ '^[0-9]+$' THEN p_professor_id::BIGINT
        ELSE NULL
      END
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
      AND (
        p_course_ids IS NULL
        OR EXISTS (
          SELECT 1
          FROM public.professor_review_course prc
          WHERE prc.review_id = pr.id
            AND prc.course_id = ANY(p_course_ids)
        )
      )
  ),
  page AS (
    SELECT *
    FROM filtered
    ORDER BY created_at DESC, review_id DESC
    LIMIT LEAST(GREATEST(p_limit, 1), 100)
    OFFSET GREATEST(p_offset, 0)
  ),
  total AS (
    SELECT COUNT(*)::BIGINT AS total_count
    FROM filtered
  ),
  page_courses AS (
    SELECT
      p.review_id,
      COALESCE(
        jsonb_agg(
          jsonb_build_object('id', c.id, 'code', c.code, 'name', c.name)
          ORDER BY c.code, c.name, c.id
        ) FILTER (WHERE c.id IS NOT NULL),
        '[]'::jsonb
      ) AS courses
    FROM page p
    LEFT JOIN public.professor_review_course prc ON prc.review_id = p.review_id
    LEFT JOIN public.course c ON c.id = prc.course_id
    GROUP BY p.review_id
  ),
  page_reactions AS (
    SELECT
      prr.review_id,
      COUNT(*) FILTER (WHERE prr.reaction = 'like')::BIGINT AS like_count,
      COUNT(*) FILTER (WHERE prr.reaction = 'dislike')::BIGINT AS dislike_count
    FROM public.professor_review_reaction prr
    JOIN page p ON p.review_id = prr.review_id
    GROUP BY prr.review_id
  )
  SELECT
    p.review_id,
    p.professor_id,
    COALESCE(pc.courses, '[]'::jsonb) AS courses,
    p.comment,
    p.ease_score,
    p.quality_score,
    p.clarity_score,
    p.fairness_score,
    p.attendance_required,
    p.grade_received,
    p.engagement_level,
    p.tags,
    p.status,
    p.created_at,
    COALESCE(pr.like_count, 0)::BIGINT AS like_count,
    COALESCE(pr.dislike_count, 0)::BIGINT AS dislike_count,
    mr.reaction AS my_reaction,
    t.total_count
  FROM page p
  CROSS JOIN total t
  LEFT JOIN page_courses pc ON pc.review_id = p.review_id
  LEFT JOIN page_reactions pr ON pr.review_id = p.review_id
  LEFT JOIN public.professor_review_reaction mr
    ON mr.review_id = p.review_id
   AND p_user_id IS NOT NULL
   AND mr.user_id = p_user_id
  ORDER BY p.created_at DESC, p.review_id DESC;
$$;

COMMIT;

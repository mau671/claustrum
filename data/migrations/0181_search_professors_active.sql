-- 0181_search_professors_active.sql
-- Public professor search must not expose soft-deleted professors.
-- Replaces the 0177 function with the same signature and an is_active filter
-- on the professor entity. Review/stat filters are unchanged.
--
-- No data is modified.

BEGIN;

CREATE OR REPLACE FUNCTION public.search_professor_review_stats(
  p_query TEXT DEFAULT NULL,
  p_min_avg_score NUMERIC DEFAULT NULL,
  p_min_review_count INTEGER DEFAULT 0,
  p_academic_unit_id INTEGER DEFAULT NULL,
  p_only_with_approved_reviews BOOLEAN DEFAULT false,
  p_sort_by TEXT DEFAULT 'reviews',
  p_sort_desc BOOLEAN DEFAULT true,
  p_limit INTEGER DEFAULT 25,
  p_offset INTEGER DEFAULT 0
)
RETURNS TABLE (
  professor_id TEXT,
  professor_name TEXT,
  approved_review_count BIGINT,
  average_overall_score NUMERIC,
  average_ease_score NUMERIC,
  average_quality_score NUMERIC,
  average_clarity_score NUMERIC,
  courses_reviewed_count BIGINT,
  last_approved_review_at TIMESTAMPTZ,
  search_rank REAL,
  academic_unit TEXT,
  total_count BIGINT
)
LANGUAGE SQL
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
  WITH query_words AS (
    SELECT public.immutable_unaccent(w) AS word
    FROM unnest(regexp_split_to_array(trim(COALESCE(p_query, '')), '\s+')) AS w
    WHERE trim(w) <> ''
  ),
  filtered AS (
    SELECT
      p.id::TEXT AS professor_id,
      p.full_name AS professor_name,
      ps.approved_review_count,
      ps.average_overall_score,
      ps.average_ease_score,
      ps.average_quality_score,
      ps.average_clarity_score,
      ps.courses_reviewed_count,
      ps.last_approved_review_at,
      CASE
        WHEN NOT EXISTS (SELECT 1 FROM query_words) THEN 0::REAL
        ELSE 1::REAL
      END AS search_rank,
      ps.academic_unit
    FROM public.professor_stats ps
    JOIN public.professor p ON p.id = ps.professor_id
    WHERE p.is_active = TRUE
      AND (
        NOT EXISTS (SELECT 1 FROM query_words)
        OR NOT EXISTS (
          SELECT 1 
          FROM query_words qw
          WHERE ps.unaccent_full_name NOT ILIKE '%' || qw.word || '%'
        )
      )
      AND (
        p_only_with_approved_reviews = false
        OR EXISTS (
          SELECT 1
          FROM public.professor_review pr
          WHERE pr.professor_id = ps.professor_id
            AND pr.status = 'approved'
            AND pr.is_active = TRUE
        )
      )
      AND ps.approved_review_count >= GREATEST(COALESCE(p_min_review_count, 0), 0)
      AND (
        p_min_avg_score IS NULL
        OR ps.average_overall_score >= p_min_avg_score
      )
      AND (
        p_academic_unit_id IS NULL
        OR ps.academic_unit_id = p_academic_unit_id
      )
  )
  SELECT
    f.professor_id,
    f.professor_name,
    f.approved_review_count,
    f.average_overall_score,
    f.average_ease_score,
    f.average_quality_score,
    f.average_clarity_score,
    f.courses_reviewed_count,
    f.last_approved_review_at,
    f.search_rank,
    f.academic_unit,
    COUNT(*) OVER ()::BIGINT AS total_count
  FROM filtered f
  ORDER BY
    f.search_rank DESC,
    CASE WHEN p_sort_by = 'reviews' AND p_sort_desc THEN f.approved_review_count END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'reviews' AND NOT p_sort_desc THEN f.approved_review_count END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'score' AND p_sort_desc THEN f.average_overall_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'score' AND NOT p_sort_desc THEN f.average_overall_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'ease' AND p_sort_desc THEN f.average_ease_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'ease' AND NOT p_sort_desc THEN f.average_ease_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'quality' AND p_sort_desc THEN f.average_quality_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'quality' AND NOT p_sort_desc THEN f.average_quality_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'clarity' AND p_sort_desc THEN f.average_clarity_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'clarity' AND NOT p_sort_desc THEN f.average_clarity_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'name' AND p_sort_desc THEN f.professor_name END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'name' AND NOT p_sort_desc THEN f.professor_name END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'date' AND p_sort_desc THEN f.last_approved_review_at END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'date' AND NOT p_sort_desc THEN f.last_approved_review_at END ASC NULLS LAST,
    f.approved_review_count DESC,
    f.professor_name ASC
  LIMIT LEAST(GREATEST(p_limit, 1), 200)
  OFFSET GREATEST(p_offset, 0);
$$;

COMMIT;

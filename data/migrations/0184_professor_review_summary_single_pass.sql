-- 0184_professor_review_summary_single_pass.sql
-- Rewrites public.get_professor_review_summary to remove the correlated
-- subquery that computed the per-review overall score.
--
-- Before, for every approved review the function ran:
--   (SELECT AVG(score_value) FROM (VALUES (ease),(quality),(clarity),(fairness)) …)
-- i.e. one correlated aggregate per row. The same value is the sum of the
-- non-null scores divided by how many of them are non-null, which is a plain
-- expression and can be evaluated in a single pass.
--
-- Results are identical (AVG ignores NULLs, and the denominator counts the
-- non-null scores), tags/would-take-again are unchanged.

BEGIN;

SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE FUNCTION public.get_professor_review_summary(p_professor_id text)
 RETURNS TABLE(professor_id text, approved_review_count bigint, average_overall_score numeric, average_ease_score numeric, average_quality_score numeric, average_clarity_score numeric, average_fairness_score numeric, would_take_again_percentage numeric, tag_counts jsonb)
 LANGUAGE sql
 STABLE
 SET search_path TO 'public'
AS $$
  WITH approved AS (
    SELECT pr.*
    FROM public.professor_review pr
    WHERE pr.professor_id = CASE WHEN p_professor_id ~ '^[0-9]+$' THEN p_professor_id::BIGINT ELSE NULL END
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
  ),
  review_scores AS (
    SELECT
      a.*,
      (
        COALESCE(a.ease_score, 0)
        + COALESCE(a.quality_score, 0)
        + COALESCE(a.clarity_score, 0)
        + COALESCE(a.fairness_score, 0)
      ) / NULLIF(
        (CASE WHEN a.ease_score IS NOT NULL THEN 1 ELSE 0 END)
        + (CASE WHEN a.quality_score IS NOT NULL THEN 1 ELSE 0 END)
        + (CASE WHEN a.clarity_score IS NOT NULL THEN 1 ELSE 0 END)
        + (CASE WHEN a.fairness_score IS NOT NULL THEN 1 ELSE 0 END),
        0
      ) AS overall_score
    FROM approved a
  ),
  tag_agg AS (
    SELECT
      tag,
      COUNT(*)::BIGINT AS count
    FROM approved a,
    LATERAL unnest(a.tags) AS tag
    GROUP BY tag
  )
  SELECT
    p_professor_id AS professor_id,
    COUNT(*)::BIGINT AS approved_review_count,
    ROUND(AVG(rs.overall_score)::NUMERIC, 2) AS average_overall_score,
    ROUND(AVG(rs.ease_score)::NUMERIC, 2) AS average_ease_score,
    ROUND(AVG(rs.quality_score)::NUMERIC, 2) AS average_quality_score,
    ROUND(AVG(rs.clarity_score)::NUMERIC, 2) AS average_clarity_score,
    ROUND(AVG(rs.fairness_score)::NUMERIC, 2) AS average_fairness_score,
    ROUND(
      AVG(
        CASE
          WHEN 'Tomaría su clase nuevamente' = ANY(rs.tags)
            OR 'Tomaria su clase nuevamente' = ANY(rs.tags)
            THEN 1
          ELSE 0
        END
      )::NUMERIC * 100,
      2
    ) AS would_take_again_percentage,
    COALESCE(
      (
        SELECT jsonb_agg(jsonb_build_object('tag', t.tag, 'count', t.count) ORDER BY t.count DESC, t.tag ASC)
        FROM tag_agg t
      ),
      '[]'::jsonb
    ) AS tag_counts
  FROM review_scores rs;
$$;

COMMIT;

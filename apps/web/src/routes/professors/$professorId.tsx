import { createFileRoute } from "@tanstack/react-router";

import {
  getProfessorById,
  getProfessorReviewsPublic,
  getProfessorReviewSummary,
  getProfessorTeachingHistory,
} from "@/lib/professor-reviews/api";
import { buildSeoMeta, INDEXABLE_ROBOTS, NOINDEX_ROBOTS } from "@/lib/seo";

type ProfessorDetailSearchInput = Record<string, unknown>;

export interface ProfessorDetailSearch {
  page?: number;
  courseIds?: number[];
}

function normalizeCourseIds(value: unknown): number[] | undefined {
  if (value === undefined || value === null) return undefined;
  const list = Array.isArray(value) ? value : [value];
  const ids = list.map(Number).filter((n) => Number.isInteger(n) && n > 0);
  return ids.length > 0 ? ids : undefined;
}

export const Route = createFileRoute("/professors/$professorId")({
  validateSearch: (search: ProfessorDetailSearchInput): ProfessorDetailSearch => {
    return {
      page: search.page !== undefined ? Number(search.page) : undefined,
      courseIds: normalizeCourseIds(search.courseIds),
    };
  },
  loaderDeps: ({ search }) => ({
    page: search.page,
    courseIds: search.courseIds,
  }),
  loader: async ({ context: { queryClient }, params: { professorId }, deps }) => {
    if (!/^\d+$/.test(professorId)) return null;
    const pageIndex = deps.page ? Math.max(0, deps.page - 1) : 0;
    const courseIds = deps.courseIds && deps.courseIds.length > 0 ? deps.courseIds : null;

    const [professor, summary, reviews, history] = await Promise.all([
      queryClient
        .ensureQueryData({
          queryKey: ["professorById", professorId],
          queryFn: () => getProfessorById(professorId),
        })
        .catch(() => null),
      queryClient
        .ensureQueryData({
          queryKey: ["professorReviewSummary", professorId],
          queryFn: () => getProfessorReviewSummary(professorId),
        })
        .catch(() => null),
      queryClient
        .ensureQueryData({
          queryKey: ["professorReviewsPublic", professorId, pageIndex, 10, courseIds],
          queryFn: () => getProfessorReviewsPublic(professorId, 10, pageIndex * 10, courseIds),
        })
        .catch(() => null),
      queryClient
        .ensureQueryData({
          queryKey: ["professorTeachingHistory", professorId],
          queryFn: () => getProfessorTeachingHistory(professorId),
        })
        .catch(() => null),
    ]);

    return {
      professor,
      summary,
      reviews,
      history,
    };
  },
  head: (ctx) => {
    const data = ctx.loaderData;
    const professor = data?.professor;
    const summary = data?.summary;
    const reviews = data?.reviews;
    const history = data?.history;

    const rawName = professor?.full_name ?? "Profesor";
    const name = rawName.replace(
      /\w\S*/g,
      (txt) => txt.charAt(0).toUpperCase() + txt.slice(1).toLowerCase(),
    );

    const reviewCount = summary?.approved_review_count ?? 0;
    const avgScore =
      summary?.average_overall_score !== null && summary?.average_overall_score !== undefined
        ? summary.average_overall_score.toFixed(1)
        : null;

    let description: string;
    if (reviewCount > 0 && avgScore !== null) {
      const reviewWord = reviewCount === 1 ? "reseña" : "reseñas";
      description = `Calificación promedio de ${avgScore}/10 basada en ${reviewCount} ${reviewWord} de estudiantes del TEC. Consulta el nivel de dificultad, metodología y recomendaciones sobre sus cursos.`;
    } else {
      description = `Historial docente y cursos impartidos en el TEC. Consulta grupos, horarios y experiencias de estudiantes en Claustrum.`;
    }

    const hasReviews = reviewCount > 0;
    const hasHistory = Array.isArray(history) && history.length > 0;
    const isIndexable = !!professor && (hasReviews || hasHistory);
    const robots = isIndexable ? INDEXABLE_ROBOTS : NOINDEX_ROBOTS;

    const jsonLd: Record<string, unknown>[] = [];

    const personSchema: Record<string, unknown> = {
      "@context": "https://schema.org",
      "@type": "Person",
      name,
      jobTitle: "Docente universitario",
      worksFor: {
        "@type": "EducationalOrganization",
        name: "Instituto Tecnológico de Costa Rica",
        alternateName: ["TEC", "ITCR"],
        url: "https://www.tec.ac.cr",
      },
    };

    if (reviewCount > 0 && avgScore !== null) {
      personSchema.aggregateRating = {
        "@type": "AggregateRating",
        ratingValue: avgScore,
        bestRating: "10",
        worstRating: "0",
        ratingCount: reviewCount,
      };

      if (reviews && reviews.length > 0) {
        personSchema.review = reviews.slice(0, 5).map((r) => ({
          "@type": "Review",
          reviewBody: r.comment,
          datePublished: r.created_at,
          author: {
            "@type": "Person",
            name: "Estudiante anónimo",
          },
          ...(r.quality_score !== null
            ? {
                reviewRating: {
                  "@type": "Rating",
                  ratingValue: r.quality_score.toFixed(1),
                  bestRating: "10",
                  worstRating: "0",
                },
              }
            : {}),
        }));
      }
    }

    jsonLd.push(personSchema);

    return buildSeoMeta({
      title: `Opiniones sobre ${name} | Claustrum`,
      description,
      breadcrumbName: name,
      urlPath: `/professors/${ctx.params.professorId}`,
      image: `/og/professor/${ctx.params.professorId}`,
      ogType: "profile",
      robots,
      jsonLd,
    });
  },
});

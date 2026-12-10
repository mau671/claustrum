import { createFileRoute, redirect } from "@tanstack/react-router";

import { appStateQueryOptions, universitiesQueryOptions } from "@/lib/hooks/use-queries";
import { searchProfessorReviewStats } from "@/lib/professor-reviews/api";
import { buildSeoMeta } from "@/lib/seo";
import { resolveDefaultUniversityId } from "@/lib/university-context";

import {
  hasLegacyProfessorsSearchParams,
  parseProfessorsSearch,
  toProfessorsUrlSearch,
} from "./-professors-search";

const PAGE_SIZE = 25;

export const Route = createFileRoute("/professors/")({
  validateSearch: parseProfessorsSearch,
  search: {
    middlewares: [
      ({ search, next }) => toProfessorsUrlSearch(next(search)) as unknown as typeof search,
    ],
  },
  beforeLoad: ({ search, location }) => {
    if (hasLegacyProfessorsSearchParams(location.searchStr)) {
      throw redirect({
        to: "/professors",
        search: toProfessorsUrlSearch({
          ...search,
          university: search.university,
        }) as unknown as typeof search,
        replace: true,
      });
    }
  },
  loaderDeps: ({ search }) => ({
    university: search.university,
    q: search.q,
    ms: search.ms,
    mr: search.mr,
    r: search.r,
    sortBy: search.sortBy,
    sortDesc: search.sortDesc,
    page: search.page,
  }),
  loader: async ({ context: { queryClient }, deps }) => {
    const universities = await queryClient.ensureQueryData(universitiesQueryOptions());
    const appState = queryClient.getQueryData(appStateQueryOptions().queryKey);
    const defaultUniversityId = resolveDefaultUniversityId(
      appState?.profileContext ?? null,
      universities,
      {
        email: appState?.user?.email ?? null,
        fallbackToFirst: true,
      },
    );
    const universityId = deps.university ?? defaultUniversityId;
    const university = universities.find((item) => item.id === universityId) ?? null;

    const page = deps.page ? Math.max(0, deps.page - 1) : 0;
    const minAverageScore = deps.ms !== undefined && deps.ms.trim() !== "" ? Number(deps.ms) : null;
    const minReviewCount =
      deps.mr !== undefined && Number.isFinite(Number(deps.mr)) ? Number(deps.mr) : 0;
    const sortBy = deps.sortBy ?? "reviews";
    const activeSortBy = sortBy === "none" ? null : sortBy;
    const sortDesc = deps.sortDesc ?? true;

    const params = {
      query: (deps.q ?? "").trim(),
      minAverageScore,
      minReviewCount,
      academicUnitId: deps.r ?? null,
      universityId: universityId ?? null,
      onlyWithApprovedReviews: false,
      sortBy: activeSortBy,
      sortDesc,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    };

    await queryClient.ensureQueryData({
      queryKey: ["professorReviewStats", params],
      queryFn: () => searchProfessorReviewStats(params),
    });

    return {
      universityId: universityId ?? null,
      universityName: university?.name ?? null,
      universityShortName: university?.short_name ?? null,
    };
  },
  head: (ctx) => {
    const shortName = ctx.loaderData?.universityShortName;
    const universityName = ctx.loaderData?.universityName;
    const place = shortName
      ? ` - ${shortName}`
      : universityName
        ? ` - ${universityName}`
        : " en Costa Rica";
    return buildSeoMeta({
      title: `Reseñas y opiniones de profesores${place} | Claustrum`,
      description: `Explora calificaciones, opiniones y evaluaciones de profesores${place === " en Costa Rica" ? " en Costa Rica" : ` de ${universityName ?? shortName}`} para planificar tu matrícula y horario.`,
      breadcrumbName: "Profesores",
      urlPath: "/professors",
      image: "/og/og-professors.png",
    });
  },
});

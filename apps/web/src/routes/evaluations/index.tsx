import { createFileRoute, redirect } from "@tanstack/react-router";

import { getEvaluationCourses } from "@/lib/evaluations/api";
import { appStateQueryOptions, universitiesQueryOptions } from "@/lib/hooks/use-queries";
import { buildSeoMeta } from "@/lib/seo";
import { resolveDefaultUniversityId } from "@/lib/university-context";

import {
  hasLegacyEvaluationsSearchParams,
  parseEvaluationsSearch,
  toEvaluationsUrlSearch,
} from "./-evaluations-search";

export const Route = createFileRoute("/evaluations/")({
  validateSearch: parseEvaluationsSearch,
  search: {
    middlewares: [
      ({ search, next }) => toEvaluationsUrlSearch(next(search)) as unknown as typeof search,
    ],
  },
  beforeLoad: ({ search, location }) => {
    if (hasLegacyEvaluationsSearchParams(location.searchStr)) {
      throw redirect({
        to: "/evaluations",
        search: toEvaluationsUrlSearch({
          ...search,
          university: search.university,
        }) as unknown as typeof search,
        replace: true,
      });
    }
  },
  loaderDeps: ({ search }) => ({ university: search.university, q: search.q, types: search.types }),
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
    const params = {
      q: deps.q?.trim() || undefined,
      types: deps.types,
      universityId: universityId ?? null,
    };

    await queryClient.ensureQueryData({
      queryKey: ["evaluationCourses", params],
      queryFn: () => getEvaluationCourses(params),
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
      ? ` en ${shortName}`
      : universityName
        ? ` en ${universityName}`
        : " en Costa Rica";
    return buildSeoMeta({
      title: `Evaluaciones y exámenes${place} | Claustrum`,
      description: `Explora exámenes y evaluaciones subidos por estudiantes${place === " en Costa Rica" ? " en Costa Rica" : ` de ${universityName ?? shortName}`}, organizados por curso.`,
      breadcrumbName: "Evaluaciones",
      urlPath: "/evaluations",
      image: "/og/og-evaluations.png",
    });
  },
});

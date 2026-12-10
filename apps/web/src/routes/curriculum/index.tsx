import { createFileRoute, redirect } from "@tanstack/react-router";

import {
  universitiesQueryOptions,
  campusesQueryOptions,
  academicUnitsQueryOptions,
  studyPlansQueryOptions,
  studyPlanDetailQueryOptions,
  appStateQueryOptions,
} from "@/lib/hooks/use-queries";
import { buildSeoMeta } from "@/lib/seo";
import { resolveDefaultUniversityId } from "@/lib/university-context";

import {
  hasLegacyCurriculumSearchParams,
  parseCurriculumSearch,
  toCurriculumUrlSearch,
} from "./-curriculum-search";

export const Route = createFileRoute("/curriculum/")({
  validateSearch: parseCurriculumSearch,
  search: {
    middlewares: [
      ({ search, next }) => toCurriculumUrlSearch(next(search)) as unknown as typeof search,
    ],
  },
  beforeLoad: ({ search, location }) => {
    if (hasLegacyCurriculumSearchParams(location.searchStr)) {
      throw redirect({
        to: "/curriculum",
        search: toCurriculumUrlSearch({
          ...search,
          university: search.university,
        }) as unknown as typeof search,
        replace: true,
      });
    }
  },
  loaderDeps: ({ search }) => ({
    university: search.university,
    campus: search.campus,
    career: search.career,
    plan: search.plan,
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
    const u = deps.university ?? defaultUniversityId;
    const university = universities.find((item) => item.id === u) ?? null;
    const promises: Promise<unknown>[] = [];

    if (u) promises.push(queryClient.ensureQueryData(campusesQueryOptions(u)));
    if (deps.campus) {
      promises.push(queryClient.ensureQueryData(academicUnitsQueryOptions(deps.campus)));
    }
    if (deps.career) {
      promises.push(queryClient.ensureQueryData(studyPlansQueryOptions(deps.career)));
    }
    if (deps.plan) {
      promises.push(queryClient.ensureQueryData(studyPlanDetailQueryOptions(deps.plan)));
    }

    await Promise.all(promises);
    return {
      universityId: u ?? null,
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
      title: `Mallas curriculares y planes de estudio${place} | Claustrum`,
      description: `Explora de forma interactiva la malla curricular de tu carrera${place}. Revisa los requisitos, créditos y cursos de los planes de estudio.`,
      breadcrumbName: "Planes de Estudio",
      urlPath: "/curriculum",
      image: "/og/og-curriculum.png",
    });
  },
});

import { createFileRoute, redirect } from "@tanstack/react-router";

import {
  universitiesQueryOptions,
  campusesQueryOptions,
  academicUnitsQueryOptions,
  studyPlansQueryOptions,
  academicTermsQueryOptions,
  scheduleCoursesQueryOptions,
  appStateQueryOptions,
} from "@/lib/hooks/use-queries";
import { buildSeoMeta } from "@/lib/seo";
import { resolveDefaultUniversityId } from "@/lib/university-context";

import {
  hasLegacyPaddedGroupNumbers,
  hasLegacyScheduleSearchParams,
  parseScheduleSearch,
  toScheduleUrlSearch,
} from "./-schedule-search";

export const Route = createFileRoute("/schedule/")({
  validateSearch: parseScheduleSearch,
  search: {
    middlewares: [
      ({ search, next }) => toScheduleUrlSearch(next(search)) as unknown as typeof search,
    ],
  },
  beforeLoad: ({ search, location, context: { queryClient } }) => {
    const needsSearchNormalization =
      hasLegacyScheduleSearchParams(location.searchStr) ||
      hasLegacyPaddedGroupNumbers(location.searchStr);

    if (needsSearchNormalization) {
      throw redirect({
        to: "/schedule",
        search: {
          ...search,
          university: search.university,
        },
        replace: true,
      });
    }

    const hasMeaningfulSearch =
      !!search.campus || !!search.career || !!search.plan || !!search.term;
    if (!hasMeaningfulSearch && search.university === undefined) {
      const appState = queryClient.getQueryData(appStateQueryOptions().queryKey);
      const profile = appState?.profileContext;

      if (profile && profile.study_plan_id) {
        throw redirect({
          to: "/schedule",
          search: {
            ...search,
            university:
              profile.defaultUniversityId ??
              profile.default_university_id ??
              profile.university_id ??
              undefined,
            campus: profile.campus_id ?? undefined,
            career: profile.academic_unit_id ?? undefined,
            plan: profile.study_plan_id ?? undefined,
            term: profile.term_id ? Number(profile.term_id) : undefined,
          },
          replace: true,
        });
      }
    }
  },
  loaderDeps: ({ search }) => ({
    university: search.university,
    campus: search.campus,
    career: search.career,
    plan: search.plan,
    term: search.term,
    otherCampuses: search.otherCampuses,
    showAll: search.showAll,
  }),
  loader: async ({ context: { queryClient }, deps }) => {
    const universities = await queryClient.ensureQueryData(universitiesQueryOptions());
    const appState = queryClient.getQueryData(appStateQueryOptions().queryKey);
    const profile = appState?.profileContext ?? null;
    const defaultUniversityId = resolveDefaultUniversityId(profile, universities, {
      email: appState?.user?.email ?? null,
      fallbackToFirst: true,
    });
    const u = deps.university ?? defaultUniversityId;
    const university = universities.find((item) => item.id === u) ?? null;
    const promises: Promise<unknown>[] = [];

    if (u) {
      promises.push(queryClient.ensureQueryData(campusesQueryOptions(u)));
    }
    if (deps.campus) {
      promises.push(queryClient.ensureQueryData(academicUnitsQueryOptions(deps.campus)));
    }
    if (deps.career) {
      promises.push(queryClient.ensureQueryData(studyPlansQueryOptions(deps.career)));
    }
    if (deps.campus) {
      promises.push(
        queryClient.ensureQueryData(
          academicTermsQueryOptions(u ?? null, deps.campus, deps.plan ?? null),
        ),
      );
    }

    if (
      deps.campus &&
      deps.term &&
      deps.showAll !== undefined &&
      deps.otherCampuses !== undefined
    ) {
      const userId = appState?.user?.id ?? null;
      promises.push(
        queryClient.ensureQueryData(
          scheduleCoursesQueryOptions({
            termId: deps.term,
            campusId: deps.campus,
            careerId: deps.career ?? null,
            planId: deps.plan ?? null,
            includeOtherCampuses: deps.otherCampuses,
            showAllCourses: deps.showAll,
            userId,
          }),
        ),
      );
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
      title: `Generador de horarios${place} | Claustrum`,
      description: `Creador de horarios interactivo${place}. Arma tu semestre, compara opciones de cursos y planifica tu matrícula.`,
      breadcrumbName: "Horarios",
      urlPath: "/schedule",
      image: "/og/og-schedule.png",
    });
  },
});

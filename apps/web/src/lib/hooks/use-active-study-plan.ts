import { useStore } from "@tanstack/react-store";
import { useMemo } from "react";

import { localStudyPlanStore } from "../store/local-study-plan";
import { useAuthUser, useProfileContext, useUserStudyPlan } from "./use-queries";

export function useActiveStudyPlan(contextUniversityId?: number | null) {
  const { data: authUser, isLoading: isAuthLoading } = useAuthUser();
  const { data: userStudyPlan, isLoading: isUserStudyPlanLoading } = useUserStudyPlan(
    authUser?.id ?? null,
    contextUniversityId ?? undefined,
  );
  const { data: profileContext } = useProfileContext(authUser?.id ?? null);

  const localPlan = useStore(localStudyPlanStore);

  const isLoading = isAuthLoading || isUserStudyPlanLoading;

  const activePlan = useMemo(() => {
    if (authUser) {
      return {
        universityId:
          userStudyPlan?.universityId ??
          contextUniversityId ??
          profileContext?.defaultUniversityId ??
          profileContext?.default_university_id ??
          null,
        campusId: userStudyPlan?.campusId ?? null,
        academicUnitId: userStudyPlan?.academicUnitId ?? null,
        studyPlanId: userStudyPlan?.studyPlanId ?? null,
        termId: userStudyPlan?.termId ?? null,
        carnet: userStudyPlan?.carnet ?? null,
        entryYear: userStudyPlan?.entryYear ?? null,
      };
    }
    if (contextUniversityId !== null && contextUniversityId !== undefined) {
      return {
        ...localPlan,
        universityId:
          localPlan.universityId === contextUniversityId
            ? localPlan.universityId
            : contextUniversityId,
        campusId: localPlan.universityId === contextUniversityId ? localPlan.campusId : null,
        academicUnitId:
          localPlan.universityId === contextUniversityId ? localPlan.academicUnitId : null,
        studyPlanId: localPlan.universityId === contextUniversityId ? localPlan.studyPlanId : null,
        termId: localPlan.universityId === contextUniversityId ? localPlan.termId : null,
        carnet: null as string | null,
        entryYear: null as number | null,
      };
    }
    return { ...localPlan, carnet: null as string | null, entryYear: null as number | null };
  }, [authUser, userStudyPlan, localPlan, contextUniversityId, profileContext]);

  return {
    activePlan,
    isLoading,
    isAuthenticated: !!authUser,
    authUser,
    isAuthLoading,
  };
}

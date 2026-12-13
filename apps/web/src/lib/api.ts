import type {
  CatalogUniversity,
  CatalogCampus,
  CatalogCareerProgram,
  CatalogStudyPlan,
  StudyPlanCoursesResponse,
  CoursePrerequisitesResponse,
  UserStudyPlanContext,
} from "@/lib/types";

import { apiClient, ApiError } from "@/lib/api/client";
import { getSession } from "@/lib/auth/client";
import { filterUiUniversities, sortStudyPlansByExternalIdDesc } from "@/lib/university-context";

export type { UserStudyPlanContext };

export type StudyPlanCourseRelation = {
  fromCourseId: number;
  toCourseId: number;
  relationType: "PREREQUISITE" | "COREQUISITE" | "EQUIVALENT";
};

export async function getCurrentUser() {
  const { data } = await getSession();
  return data?.user ?? null;
}

export async function getUserStudyPlan(): Promise<UserStudyPlanContext | null> {
  try {
    return await apiClient<UserStudyPlanContext>("/users/me");
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 404)) {
      return null;
    }
    throw error;
  }
}

export async function getAcademicUnitsWithProfessors(): Promise<CatalogCareerProgram[]> {
  return apiClient<CatalogCareerProgram[]>("/academicunits?withProfessors=true");
}

export async function getAcademicUnitsForCampus(campusId: number): Promise<CatalogCareerProgram[]> {
  return apiClient<CatalogCareerProgram[]>(`/academicunits?campusId=${campusId}`);
}

export async function getStudyPlansForAcademicUnit(
  academicUnitId: number,
): Promise<CatalogStudyPlan[]> {
  const plans = await apiClient<CatalogStudyPlan[]>(`/studyplans?academicUnitId=${academicUnitId}`);
  return sortStudyPlansByExternalIdDesc(plans ?? []);
}

export async function getUniversities(): Promise<CatalogUniversity[]> {
  const data = await apiClient<CatalogUniversity[]>("/universities");
  return filterUiUniversities(data ?? []);
}

export async function getCampuses(universityId?: number): Promise<CatalogCampus[]> {
  return apiClient<CatalogCampus[]>(
    universityId ? `/campuses?universityId=${universityId}` : "/campuses",
  );
}

export async function getStudyPlans(academicUnitId?: number): Promise<CatalogStudyPlan[]> {
  const plans = await apiClient<CatalogStudyPlan[]>(
    academicUnitId ? `/studyplans?academicUnitId=${academicUnitId}` : "/studyplans",
  );
  return sortStudyPlansByExternalIdDesc(plans ?? []);
}

export async function getStudyPlanCourses(planId: number): Promise<StudyPlanCoursesResponse> {
  const data = await apiClient<any>(`/studyplans/${planId}/courses`);
  const courses = Array.isArray(data) ? data : (data?.courses ?? []);
  return { courses };
}

export async function getStudyPlanCourseRelations(
  planId: number,
): Promise<StudyPlanCourseRelation[]> {
  return apiClient<StudyPlanCourseRelation[]>(`/studyplans/${planId}/relations`);
}

export async function getCoursePrerequisites(
  courseId: number,
  planId: number,
): Promise<CoursePrerequisitesResponse> {
  return apiClient<CoursePrerequisitesResponse>(
    `/studyplans/${planId}/relations?courseId=${courseId}`,
  );
}

import type {
  EvaluationCourseItem,
  EvaluationRow,
  EvaluationModerationRow,
  EvaluationSearchRow,
  EvaluationStatus,
  EvaluationTermItem,
  EvaluationType,
  UploadEvaluationPayload,
} from "@/lib/evaluations/types";

import { mapTermSummary } from "@/lib/academic-terms";
import { apiClient, getApiV1Url } from "@/lib/api/client";

type RawEvaluationRow<T> = Omit<T, "term"> & { term?: unknown };

function mapEvaluationRow<T>(row: RawEvaluationRow<T>): T {
  return {
    ...row,
    term: mapTermSummary(row.term),
  } as T;
}

function mapEvaluationRows<T>(rows: RawEvaluationRow<T>[] | null | undefined): T[] {
  return (rows ?? []).map(mapEvaluationRow);
}

async function sha256File(file: File): Promise<string> {
  const buffer = await file.arrayBuffer();
  const hashBuffer = await crypto.subtle.digest("SHA-256", buffer);
  const hashArray = Array.from(new Uint8Array(hashBuffer));
  return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function getCourseEvaluations(
  courseId: number,
  studyPlanId?: number | null,
): Promise<EvaluationRow[]> {
  const query = studyPlanId
    ? `/evaluations?courseId=${courseId}&studyPlanId=${studyPlanId}`
    : `/evaluations?courseId=${courseId}`;
  const data = await apiClient<RawEvaluationRow<EvaluationRow>[]>(query);
  return mapEvaluationRows(data);
}

export interface EvaluationSearchParams {
  q?: string;
  type?: EvaluationType;
  universityId?: number | null;
  limit?: number;
  offset?: number;
}

export async function searchEvaluations(
  params: EvaluationSearchParams,
): Promise<EvaluationSearchRow[]> {
  const query = new URLSearchParams();
  if (params.q?.trim()) query.set("q", params.q.trim());
  if (params.type) query.set("type", params.type);
  if (params.universityId !== null && params.universityId !== undefined) {
    query.set("universityId", String(params.universityId));
  }
  query.set("limit", String(params.limit ?? 25));
  query.set("offset", String(params.offset ?? 0));

  const data = await apiClient<RawEvaluationRow<EvaluationSearchRow>[]>(
    `/evaluations/search?${query.toString()}`,
  );
  return mapEvaluationRows(data);
}

export interface BrowseEvaluationsParams {
  q?: string;
  types?: EvaluationType[];
  universityId?: number | null;
}

export type CourseSearchOption = {
  id: number;
  code: string;
  name: string;
};

export async function searchCourses(
  query: string,
  universityId: number | null,
): Promise<CourseSearchOption[]> {
  const trimmed = query.trim();
  if (trimmed.length < 2) return [];

  const params = new URLSearchParams({ search: trimmed, withOfferings: "true" });
  if (universityId !== null && universityId !== undefined) {
    params.set("universityId", String(universityId));
  }
  const data = await apiClient<CourseSearchOption[]>(`/courses?${params.toString()}`);
  return data ?? [];
}

function browseQuery(params: BrowseEvaluationsParams): string {
  const query = new URLSearchParams();
  if (params.q?.trim()) query.set("q", params.q.trim());
  if (params.types && params.types.length > 0) query.set("types", params.types.join(","));
  if (params.universityId !== null && params.universityId !== undefined) {
    query.set("universityId", String(params.universityId));
  }
  return query.toString();
}

export async function getEvaluationCourses(
  params: BrowseEvaluationsParams,
): Promise<EvaluationCourseItem[]> {
  const data = await apiClient<EvaluationCourseItem[]>(
    `/evaluations/courses?${browseQuery(params)}`,
  );
  return data ?? [];
}

export async function getEvaluationTerms(
  courseId: number,
  params: BrowseEvaluationsParams,
): Promise<EvaluationTermItem[]> {
  type RawEvaluationTermItem = {
    term?: unknown;
    term_id?: number | null;
    total_count?: number;
  } & Record<string, unknown>;
  const data = await apiClient<RawEvaluationTermItem[]>(
    `/evaluations/courses/${courseId}/terms?${browseQuery(params)}`,
  );
  return (data ?? []).map((row) => ({
    term: mapTermSummary(row.term) ?? mapTermSummary(row),
    total_count: Number(row.total_count ?? 0),
  }));
}

export async function getCourseTermEvaluations(
  courseId: number,
  termKey: string,
  params: BrowseEvaluationsParams,
): Promise<EvaluationRow[]> {
  const data = await apiClient<RawEvaluationRow<EvaluationRow>[]>(
    `/evaluations/courses/${courseId}/terms/${termKey}/evaluations?${browseQuery(params)}`,
  );
  return mapEvaluationRows(data);
}

export async function getEvaluationModerationQueue(
  status: EvaluationStatus,
  limit: number,
  offset: number,
): Promise<EvaluationModerationRow[]> {
  const data = await apiClient<RawEvaluationRow<EvaluationModerationRow>[]>(
    `/moderation/evaluations?status=${status}&limit=${limit}&offset=${offset}`,
  );
  return mapEvaluationRows(data);
}

export async function uploadEvaluation(payload: UploadEvaluationPayload): Promise<void> {
  const [fileSha256, answersFileSha256] = await Promise.all([
    sha256File(payload.evaluationFile),
    payload.answersFile ? sha256File(payload.answersFile) : Promise.resolve(""),
  ]);

  const formData = new FormData();
  formData.append("evaluationFile", payload.evaluationFile);
  if (payload.courseId) {
    formData.append("courseId", String(payload.courseId));
  }
  if (payload.answersFile) {
    formData.append("answersFile", payload.answersFile);
  }
  if (payload.termId) {
    formData.append("termId", String(payload.termId));
  }
  if (payload.professorId) {
    formData.append("professorId", String(payload.professorId));
  }
  formData.append("type", payload.type);
  if (payload.number) {
    formData.append("number", String(payload.number));
  }
  if (payload.name) {
    formData.append("name", payload.name);
  }
  formData.append("coordinated", String(payload.coordinated));
  formData.append("answersIncluded", String(payload.answersIncluded));
  formData.append("answersSeparate", String(payload.answersSeparate));
  formData.append("extraordinary", String(payload.extraordinary));
  if (payload.variant) {
    formData.append("variant", String(payload.variant));
  }
  formData.append("turnstileToken", payload.turnstileToken);
  formData.append("fileSha256", fileSha256);
  if (payload.answersFile) {
    formData.append("answersFileSha256", answersFileSha256);
  }

  await apiClient("/evaluations", {
    method: "POST",
    body: formData,
  });
}

export async function getEvaluationDocument(
  evaluationId: number,
): Promise<{ blob: Blob; fileName: string }> {
  const url = getApiV1Url(`/evaluations/${evaluationId}/file`);
  const response = await fetch(url, { credentials: "include" });

  if (!response.ok) {
    const body = await response.json().catch(() => ({ error: "Error desconocido" }));
    throw new Error(body.error ?? body.message ?? `Error ${response.status}`);
  }

  const blob = await response.blob();

  const disposition = response.headers.get("Content-Disposition");
  let fileName = `evaluacion-${evaluationId}.pdf`;
  if (disposition) {
    const nameMatch = disposition.match(/filename="?(.+?)"?$/);
    if (nameMatch) fileName = nameMatch[1];
  }

  return { blob, fileName };
}

export async function getEvaluationAnswersDocument(
  evaluationId: number,
): Promise<{ blob: Blob; fileName: string }> {
  const url = getApiV1Url(`/evaluations/${evaluationId}/answers`);
  const response = await fetch(url, { credentials: "include" });

  if (!response.ok) {
    const body = await response.json().catch(() => ({ error: "Error desconocido" }));
    throw new Error(body.error ?? body.message ?? `Error ${response.status}`);
  }

  const blob = await response.blob();

  const disposition = response.headers.get("Content-Disposition");
  let fileName = `evaluacion-${evaluationId}-respuestas.pdf`;
  if (disposition) {
    const nameMatch = disposition.match(/filename="?(.+?)"?$/);
    if (nameMatch) fileName = nameMatch[1];
  }

  return { blob, fileName };
}

export async function moderateEvaluation(
  evaluationId: number,
  status: "approved" | "rejected",
  note: string,
): Promise<void> {
  await apiClient(`/evaluations/${evaluationId}`, {
    method: "PATCH",
    body: JSON.stringify({
      status,
      note: note.trim() === "" ? null : note.trim(),
    }),
  });
}

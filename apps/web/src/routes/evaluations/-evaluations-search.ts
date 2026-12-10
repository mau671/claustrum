import { EVALUATION_TYPE_LABELS, type EvaluationType } from "@/lib/evaluations/types";

type SearchInput = Record<string, unknown>;

export interface EvaluationsSearch {
  university?: number;
  q?: string;
  types?: EvaluationType[];
}

export interface EvaluationsUrlSearch {
  u?: number;
  q?: string;
  types?: EvaluationType[];
}

const LEGACY_SEARCH_KEYS = ["universityId"];
const VALID_TYPES = Object.keys(EVALUATION_TYPE_LABELS) as EvaluationType[];

const parseNumber = (value: unknown): number | undefined => {
  if (value === undefined || value === null || value === "") return undefined;
  if (typeof value === "number") return Number.isFinite(value) ? value : undefined;
  if (typeof value === "string") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : undefined;
  }
  return undefined;
};

function parseTypes(value: unknown): EvaluationType[] | undefined {
  const raw = typeof value === "string" ? value.split(",") : Array.isArray(value) ? value : [];
  const types = raw.filter(
    (item): item is EvaluationType =>
      typeof item === "string" && VALID_TYPES.includes(item as EvaluationType),
  );
  return types.length > 0 ? types : undefined;
}

const getSearchValue = (search: SearchInput, longKey: string, shortKey: string) =>
  search[longKey] ?? search[shortKey];

export function parseEvaluationsSearch(search: SearchInput): EvaluationsSearch {
  return {
    university: parseNumber(getSearchValue(search, "university", "u")),
    q: typeof search.q === "string" && search.q.trim() !== "" ? search.q : undefined,
    types: parseTypes(search.types),
  };
}

export function normalizeEvaluationsUniversityId(
  universityId: number | null | undefined,
  defaultUniversityId?: number | null,
): number | undefined {
  if (universityId === undefined || universityId === null) return undefined;
  if (defaultUniversityId !== undefined && defaultUniversityId !== null) {
    return universityId === defaultUniversityId ? undefined : universityId;
  }
  return universityId;
}

export function hasLegacyEvaluationsSearchParams(searchString: string): boolean {
  const params = new URLSearchParams(searchString);
  return LEGACY_SEARCH_KEYS.some((key) => params.has(key));
}

export function isMeaningfulEvaluationsSearch(
  search: EvaluationsSearch,
  defaultUniversityId?: number | null,
): boolean {
  return (
    (search.university !== undefined && search.university !== defaultUniversityId) ||
    search.q !== undefined ||
    search.types !== undefined
  );
}

export function toEvaluationsUrlSearch(
  search: EvaluationsSearch,
  defaultUniversityId?: number | null,
): EvaluationsUrlSearch {
  return {
    u: normalizeEvaluationsUniversityId(search.university, defaultUniversityId),
    q: search.q,
    types: search.types,
  };
}

type SearchInput = Record<string, unknown>;

export interface ProfessorsSearch {
  university?: number;
  q?: string;
  ms?: string;
  mr?: string;
  r?: number;
  sortBy?: string;
  sortDesc?: boolean;
  page?: number;
}

export interface ProfessorsUrlSearch {
  u?: number;
  q?: ProfessorsSearch["q"];
  ms?: ProfessorsSearch["ms"];
  mr?: ProfessorsSearch["mr"];
  r?: ProfessorsSearch["r"];
  sortBy?: ProfessorsSearch["sortBy"];
  sortDesc?: ProfessorsSearch["sortDesc"];
  page?: ProfessorsSearch["page"];
}

const LEGACY_SEARCH_KEYS = ["universityId"];

const parseNumber = (value: unknown): number | undefined => {
  if (value === undefined || value === null || value === "") return undefined;
  if (typeof value === "number") return Number.isFinite(value) ? value : undefined;
  if (typeof value === "string") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : undefined;
  }
  return undefined;
};

const parseBoolean = (value: unknown): boolean | undefined => {
  if (typeof value === "boolean") return value;
  if (typeof value === "string") {
    const normalized = value.trim().toLowerCase();
    if (normalized === "true" || normalized === "1") return true;
    if (normalized === "false" || normalized === "0") return false;
  }
  return undefined;
};

const getSearchValue = (search: SearchInput, longKey: string, shortKey: string) =>
  search[longKey] ?? search[shortKey];

export function parseProfessorsSearch(search: SearchInput): ProfessorsSearch {
  return {
    university: parseNumber(getSearchValue(search, "university", "u")),
    q: typeof search.q === "string" ? search.q : undefined,
    ms: typeof search.ms === "string" ? search.ms : undefined,
    mr: typeof search.mr === "string" ? search.mr : undefined,
    r: search.r !== undefined && !isNaN(Number(search.r)) ? Number(search.r) : undefined,
    sortBy: typeof search.sortBy === "string" ? search.sortBy : undefined,
    sortDesc: parseBoolean(search.sortDesc),
    page: search.page !== undefined ? Number(search.page) : undefined,
  };
}

export function normalizeProfessorsUniversityId(
  universityId: number | null | undefined,
  defaultUniversityId?: number | null,
): number | undefined {
  if (universityId === undefined || universityId === null) return undefined;
  if (defaultUniversityId !== undefined && defaultUniversityId !== null) {
    return universityId === defaultUniversityId ? undefined : universityId;
  }
  return universityId;
}

export function hasLegacyProfessorsSearchParams(searchString: string): boolean {
  const params = new URLSearchParams(searchString);
  return LEGACY_SEARCH_KEYS.some((key) => params.has(key));
}

export function isMeaningfulProfessorsSearch(
  search: ProfessorsSearch,
  defaultUniversityId?: number | null,
): boolean {
  return (
    (search.university !== undefined && search.university !== defaultUniversityId) ||
    search.q !== undefined ||
    search.ms !== undefined ||
    search.mr !== undefined ||
    search.r !== undefined ||
    search.sortBy !== undefined ||
    search.sortDesc !== undefined ||
    search.page !== undefined
  );
}

export function toProfessorsUrlSearch(
  search: ProfessorsSearch,
  defaultUniversityId?: number | null,
): ProfessorsUrlSearch {
  return {
    u: normalizeProfessorsUniversityId(search.university, defaultUniversityId),
    q: search.q,
    ms: search.ms,
    mr: search.mr,
    r: search.r,
    sortBy: search.sortBy,
    sortDesc: search.sortDesc,
    page: search.page,
  };
}

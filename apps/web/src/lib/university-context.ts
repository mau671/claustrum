import type {
  CatalogUniversity,
  UniversityIdentityConfig,
  UserAffiliation,
  UserProfileContextRow,
} from "@/lib/types";

type RawRecord = Record<string, unknown>;

function asRecord(value: unknown): RawRecord | null {
  return value !== null && typeof value === "object" ? (value as RawRecord) : null;
}

function pick(record: RawRecord, ...keys: string[]): unknown {
  for (const key of keys) {
    if (record[key] !== undefined) return record[key];
  }
  return undefined;
}

function toNumberOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value !== "number" && typeof value !== "string") return null;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function toStringOrNull(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string" && typeof value !== "number" && typeof value !== "boolean") {
    return null;
  }
  const text = String(value).trim();
  return text ? text : null;
}

function toBoolean(value: unknown): boolean {
  return value === true || value === "true" || value === 1 || value === "1";
}

/**
 * Universities currently exposed in the UI. The API and data pipelines are
 * multi-university already; the UI intentionally shows only ITCR until the
 * other universities' data is published. Set to `null` to show all of them.
 */
export const UI_VISIBLE_UNIVERSITY_SLUGS: readonly string[] | null = ["itcr"];

export function filterUiUniversities<T extends { slug?: string | null; short_name?: string | null }>(
  universities: T[],
): T[] {
  if (!UI_VISIBLE_UNIVERSITY_SLUGS) return universities;
  const allowed = new Set(UI_VISIBLE_UNIVERSITY_SLUGS);
  return universities.filter((university) =>
    allowed.has((university.slug ?? university.short_name ?? "").toLowerCase()),
  );
}

export function normalizeAffiliation(
  rawValue: unknown,
  defaultUniversityId: number | null,
): UserAffiliation | null {
  const raw = asRecord(rawValue);
  if (!raw) return null;
  const universityId = toNumberOrNull(
    pick(raw, "university_id", "universityId", "universityID", "university.id"),
  );
  if (universityId === null) return null;

  const universityRecord = asRecord(raw.university);
  const isDefault =
    toBoolean(pick(raw, "is_default", "isDefault", "is_main", "isMain", "main", "is_principal")) ||
    (defaultUniversityId !== null && universityId === defaultUniversityId);

  return {
    university_id: universityId,
    university_name: toStringOrNull(
      pick(raw, "university_name", "universityName") ?? universityRecord?.name,
    ),
    university_short_name: toStringOrNull(
      pick(
        raw,
        "university_short_name",
        "universityShortName",
        "short_name",
        "shortName",
        "university_slug",
        "universitySlug",
      ) ??
        universityRecord?.short_name ??
        universityRecord?.shortName,
    ),
    campus_id: toNumberOrNull(pick(raw, "campus_id", "campusId")),
    campus_name: toStringOrNull(pick(raw, "campus_name", "campusName")),
    academic_unit_id: toNumberOrNull(pick(raw, "academic_unit_id", "academicUnitId")),
    academic_unit_name: toStringOrNull(pick(raw, "academic_unit_name", "academicUnitName")),
    study_plan_id: toNumberOrNull(pick(raw, "study_plan_id", "studyPlanId")),
    study_plan_name: toStringOrNull(pick(raw, "study_plan_name", "studyPlanName")),
    user_study_plan_id: toNumberOrNull(pick(raw, "user_study_plan_id", "userStudyPlanId", "id")),
    carnet: toStringOrNull(pick(raw, "carnet")),
    term_id: toNumberOrNull(pick(raw, "term_id", "termId")),
    is_default: isDefault,
    is_main: isDefault,
  };
}

export function normalizeProfileContext(rawValue: unknown): UserProfileContextRow | null {
  const raw = asRecord(rawValue);
  if (!raw) return null;

  const defaultUniversityId = toNumberOrNull(
    pick(raw, "default_university_id", "defaultUniversityId", "default_university.id"),
  );
  const inferredUniversityId = toNumberOrNull(
    pick(raw, "inferred_university_id", "inferredUniversityId", "suggested_university_id"),
  );

  const rawAffiliations = pick(raw, "affiliations", "memberships");
  const affiliations = (Array.isArray(rawAffiliations) ? rawAffiliations : [])
    .map((item) => normalizeAffiliation(item, defaultUniversityId))
    .filter((item): item is UserAffiliation => item !== null);

  const resolvedDefaultUniversityId =
    defaultUniversityId ??
    affiliations.find((item) => item.is_default || item.is_main)?.university_id ??
    null;

  if (resolvedDefaultUniversityId !== null) {
    for (const affiliation of affiliations) {
      const isDefault = affiliation.university_id === resolvedDefaultUniversityId;
      affiliation.is_default = isDefault;
      affiliation.is_main = isDefault;
    }
  }

  const defaultAffiliation =
    affiliations.find(
      (item) =>
        item.university_id === resolvedDefaultUniversityId || item.is_default || item.is_main,
    ) ??
    affiliations[0] ??
    null;

  const topUniversityId =
    defaultAffiliation?.university_id ?? toNumberOrNull(pick(raw, "university_id", "universityId"));

  if (affiliations.length === 0 && topUniversityId !== null) {
    affiliations.push({
      university_id: topUniversityId,
      university_name: toStringOrNull(pick(raw, "university_name", "universityName")),
      university_short_name: toStringOrNull(
        pick(raw, "university_short_name", "universityShortName"),
      ),
      campus_id: toNumberOrNull(pick(raw, "campus_id", "campusId")),
      campus_name: toStringOrNull(pick(raw, "campus_name", "campusName")),
      academic_unit_id: toNumberOrNull(pick(raw, "academic_unit_id", "academicUnitId")),
      academic_unit_name: toStringOrNull(pick(raw, "academic_unit_name", "academicUnitName")),
      study_plan_id: toNumberOrNull(pick(raw, "study_plan_id", "studyPlanId")),
      study_plan_name: toStringOrNull(pick(raw, "study_plan_name", "studyPlanName")),
      user_study_plan_id: toNumberOrNull(pick(raw, "user_study_plan_id", "userStudyPlanId")),
      carnet: toStringOrNull(pick(raw, "carnet")),
      term_id: toNumberOrNull(pick(raw, "term_id", "termId")),
      is_default: true,
      is_main: true,
    });
  }

  const effectiveDefaultUniversityId = resolvedDefaultUniversityId ?? topUniversityId;

  return {
    user_id: toStringOrNull(pick(raw, "user_id", "userId", "id")) ?? "",
    carnet: defaultAffiliation?.carnet ?? toStringOrNull(pick(raw, "carnet")),
    university_id: topUniversityId,
    university_name:
      defaultAffiliation?.university_name ??
      toStringOrNull(pick(raw, "university_name", "universityName")),
    university_short_name:
      defaultAffiliation?.university_short_name ??
      toStringOrNull(pick(raw, "university_short_name", "universityShortName")),
    campus_id: defaultAffiliation?.campus_id ?? toNumberOrNull(pick(raw, "campus_id", "campusId")),
    campus_name:
      defaultAffiliation?.campus_name ?? toStringOrNull(pick(raw, "campus_name", "campusName")),
    academic_unit_id:
      defaultAffiliation?.academic_unit_id ??
      toNumberOrNull(pick(raw, "academic_unit_id", "academicUnitId")),
    academic_unit_name:
      defaultAffiliation?.academic_unit_name ??
      toStringOrNull(pick(raw, "academic_unit_name", "academicUnitName")),
    study_plan_id:
      defaultAffiliation?.study_plan_id ??
      toNumberOrNull(pick(raw, "study_plan_id", "studyPlanId")),
    study_plan_name:
      defaultAffiliation?.study_plan_name ??
      toStringOrNull(pick(raw, "study_plan_name", "studyPlanName")),
    term_id: defaultAffiliation?.term_id ?? toNumberOrNull(pick(raw, "term_id", "termId")),
    default_university_id: effectiveDefaultUniversityId,
    defaultUniversityId: effectiveDefaultUniversityId,
    inferred_university_id: inferredUniversityId,
    affiliations,
  };
}

export function getUniversityDomains(university: CatalogUniversity): string[] {
  const record = university as unknown as RawRecord;
  const candidates = [
    record.domains,
    record.email_domains,
    record.emailDomains,
    record.institutional_domains,
    record.institutionalDomains,
  ];
  const domains = candidates.flatMap((value) =>
    Array.isArray(value) ? value.map((item) => String(item).trim().toLowerCase()) : [],
  );
  return Array.from(new Set(domains.filter(Boolean)));
}

export function inferUniversityIdByEmailDomain(
  email: string | null | undefined,
  universities: CatalogUniversity[],
): number | null {
  if (!email) return null;
  const domain = email.trim().toLowerCase().split("@")[1];
  if (!domain) return null;
  const match = universities.find((university) =>
    getUniversityDomains(university).includes(domain),
  );
  return match?.id ?? null;
}

export function resolveDefaultUniversityId(
  profile: UserProfileContextRow | null | undefined,
  universities: CatalogUniversity[],
  options: { email?: string | null; fallbackToFirst?: boolean } = {},
): number | null {
  if (profile) {
    const fromProfile =
      profile.defaultUniversityId ??
      profile.default_university_id ??
      profile.affiliations?.find((item) => item.is_default || item.is_main)?.university_id ??
      profile.university_id ??
      null;
    if (fromProfile !== null) return fromProfile;
    if (profile.inferred_university_id) return profile.inferred_university_id;
  }
  const inferred = inferUniversityIdByEmailDomain(options.email, universities);
  if (inferred !== null) return inferred;
  return options.fallbackToFirst ? (universities[0]?.id ?? null) : null;
}

export function resolveUniversityId(
  searchUniversityId: number | undefined | null,
  profile: UserProfileContextRow | null | undefined,
  universities: CatalogUniversity[],
  options: { email?: string | null } = {},
): number | null {
  if (searchUniversityId !== undefined && searchUniversityId !== null) return searchUniversityId;
  return resolveDefaultUniversityId(profile, universities, {
    ...options,
    fallbackToFirst: true,
  });
}

export function pickAffiliation(
  profile: UserProfileContextRow | null | undefined,
  universityId?: number | null,
): UserAffiliation | null {
  if (!profile) return null;
  const affiliations = profile.affiliations ?? [];
  if (universityId !== null && universityId !== undefined) {
    return affiliations.find((item) => item.university_id === universityId) ?? null;
  }
  return (
    affiliations.find((item) => item.is_default || item.is_main) ??
    affiliations.find(
      (item) => item.university_id === (profile.defaultUniversityId ?? profile.university_id),
    ) ??
    affiliations[0] ??
    null
  );
}

export function normalizeIdentityConfig(
  rawValue: unknown,
  shortName: string | null,
): UniversityIdentityConfig {
  const raw = asRecord(rawValue);
  const carnetRecord = asRecord(raw?.carnet);
  const label =
    toStringOrNull(
      pick(raw ?? {}, "studentIdLabel", "carnetLabel", "carnet_label", "label") ??
        carnetRecord?.label,
    ) ?? "Carnet";
  const example =
    toStringOrNull(
      pick(
        raw ?? {},
        "studentIdExample",
        "carnetExample",
        "carnet_example",
        "example",
        "placeholder",
      ) ??
        carnetRecord?.example ??
        carnetRecord?.placeholder,
    ) ?? null;
  const pattern =
    toStringOrNull(
      pick(
        raw ?? {},
        "studentIdPattern",
        "carnetPattern",
        "carnet_pattern",
        "pattern",
        "regex",
        "carnet_regex",
      ) ??
        carnetRecord?.pattern ??
        carnetRecord?.regex,
    ) ?? null;
  return {
    shortName:
      toStringOrNull(pick(raw ?? {}, "shortName", "short_name", "universityShortName")) ??
      shortName,
    label,
    example,
    pattern,
  };
}

export function compareStudyPlanExternalIdDesc(
  a: { external_plan_id: string; id: number },
  b: { external_plan_id: string; id: number },
): number {
  return (
    String(b.external_plan_id ?? "").localeCompare(String(a.external_plan_id ?? ""), undefined, {
      numeric: true,
    }) || b.id - a.id
  );
}

export function sortStudyPlansByExternalIdDesc<T extends { external_plan_id: string; id: number }>(
  plans: T[],
): T[] {
  return [...plans].sort(compareStudyPlanExternalIdDesc);
}

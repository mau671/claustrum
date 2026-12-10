/**
 * Common provider domains used only for typo suggestions. Institutional
 * domains are no longer hardcoded: callers may pass the domains returned
 * by GET /universities (see `getUniversityDomains`) so suggestions and the
 * disposable check can recognize them without a TEC-specific list.
 */
export const KNOWN_DOMAINS = [
  "gmail.com",
  "outlook.com",
  "hotmail.com",
  "yahoo.com",
  "icloud.com",
] as const;

const KNOWN_SET = new Set<string>(KNOWN_DOMAINS);

/**
 * Heuristic pattern for disposable/temporary email domains on the frontend.
 * The backend complements this with a full disposable-domain check.
 */
const DISPOSABLE_DOMAIN_PATTERN =
  /(^|\.)(temp|temp-mail|tempmail|tempimail|throwaway|disposable|burnermail|10minute|guerrillamail|mailinator|yopmail|repaut|fakeinbox)/i;

/**
 * Normalizes an email address.
 */
export function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

/**
 * Determines whether an email comes from a temporary/disposable provider.
 * Domains passed in `institutionalDomains` (e.g. from GET /universities)
 * are never considered disposable.
 */
export function isDisposableEmail(email: string, institutionalDomains?: Iterable<string>): boolean {
  if (!email || typeof email !== "string") return false;
  const normalized = normalizeEmail(email);
  const parts = normalized.split("@");
  if (parts.length !== 2) return false;

  const domain = parts[1];
  if (!domain) return false;

  if (institutionalDomains) {
    for (const known of institutionalDomains) {
      if (known.trim().toLowerCase() === domain) return false;
    }
  }

  return DISPOSABLE_DOMAIN_PATTERN.test(domain);
}

/**
 * Levenshtein distance between two strings.
 */
function levenshteinDistance(a: string, b: string): number {
  const m = a.length;
  const n = b.length;
  const dp: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));

  for (let i = 0; i <= m; i++) dp[i][0] = i;
  for (let j = 0; j <= n; j++) dp[0][j] = j;

  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost);
    }
  }

  return dp[m][n];
}

/**
 * Suggests a correction for a likely typo in the domain. `knownDomains`
 * extends the built-in providers (pass university domains from
 * GET /universities to also suggest institutional domains).
 */
export function suggestEmailCorrection(
  email: string,
  knownDomains?: Iterable<string>,
): string | null {
  if (!email || typeof email !== "string") return null;
  const normalized = normalizeEmail(email);
  const atIndex = normalized.lastIndexOf("@");
  if (atIndex <= 0 || atIndex === normalized.length - 1) return null;

  const localPart = normalized.slice(0, atIndex);
  const domain = normalized.slice(atIndex + 1);

  const known = Array.from(
    new Set([
      ...KNOWN_DOMAINS,
      ...Array.from(knownDomains ?? [])
        .map((item) => item.trim().toLowerCase())
        .filter(Boolean),
    ]),
  );

  if (KNOWN_SET.has(domain) || known.includes(domain)) {
    return null;
  }

  let bestMatch: string | null = null;
  let minDistance = Infinity;

  for (const candidate of known) {
    const dist = levenshteinDistance(domain, candidate);
    if (dist < minDistance && dist <= 2) {
      minDistance = dist;
      bestMatch = candidate;
    }
  }

  return bestMatch ? `${localPart}@${bestMatch}` : null;
}

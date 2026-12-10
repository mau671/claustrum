/**
 * Institutional email domains, derived from the `university_email_domain`
 * table (one row per domain per university) instead of a hardcoded list.
 * Cached in memory with a short TTL; `refreshInstitutionalDomains` is called
 * before signup validation so a cold cache is populated from the database,
 * and disposable checks keep working (via mailchecker heuristics) even when
 * the table is unreachable.
 */
const INSTITUTIONAL_DOMAINS_TTL_MS = 5 * 60 * 1000;

let institutionalDomainsCache: { domains: Set<string>; expiresAt: number } = {
  domains: new Set(),
  expiresAt: 0,
};

export interface DomainQueryExecutor {
  query: (text: string, values?: unknown[]) => Promise<{ rows: ReadonlyArray<{ domain: string }> }>;
}

export async function refreshInstitutionalDomains(
  executor: DomainQueryExecutor,
): Promise<Set<string>> {
  if (Date.now() < institutionalDomainsCache.expiresAt) {
    return institutionalDomainsCache.domains;
  }
  try {
    const result = await executor.query(
      "SELECT domain FROM public.university_email_domain WHERE is_active = TRUE",
    );
    const domains = new Set(result.rows.map((row) => row.domain.trim().toLowerCase()));
    institutionalDomainsCache = { domains, expiresAt: Date.now() + INSTITUTIONAL_DOMAINS_TTL_MS };
  } catch {
    // Keep the previous (possibly empty) cache; mailchecker heuristics below
    // still reject known disposable providers.
    institutionalDomainsCache = {
      domains: institutionalDomainsCache.domains,
      expiresAt: Date.now() + 30_000,
    };
  }
  return institutionalDomainsCache.domains;
}

export function getInstitutionalDomains(): ReadonlySet<string> {
  return institutionalDomainsCache.domains;
}

/**
 * Patrones de dominios desechables comunes no siempre indexados por listas estáticas
 */
const DISPOSABLE_DOMAIN_PATTERN =
  /(^|\.)(temp|temp-mail|tempmail|tempimail|throwaway|disposable|burnermail|10minute|guerrillamail|mailinator|yopmail|repaut|fakeinbox)/i;

/**
 * Normaliza una dirección de correo electrónico (elimina espacios en blanco y pasa a minúsculas)
 */
export function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

/**
 * Determina si un correo proviene de un proveedor de correo temporal/desechable
 */
export async function isDisposableEmail(email: string): Promise<boolean> {
  if (!email || typeof email !== "string") return false;
  const normalized = normalizeEmail(email);
  const parts = normalized.split("@");
  if (parts.length !== 2) return false;

  const domain = parts[1]?.toLowerCase();
  if (!domain) return false;

  // University institutional domains (from university_email_domain) are never disposable
  if (institutionalDomainsCache.domains.has(domain)) {
    return false;
  }

  // 1. Verificación primaria mediante mailchecker (55,000+ dominios).
  // Se carga en el primer registro para no arrastrar su lista al arranque.
  const MailChecker = (await import("mailchecker")).default;
  if (!MailChecker.isValid(normalized)) {
    return true;
  }

  // 2. Verificación secundaria por heurística de dominios temporales
  if (DISPOSABLE_DOMAIN_PATTERN.test(domain)) {
    return true;
  }

  return false;
}

import type { AcademicTerm, TermSummary } from "@/lib/types";

export function formatTermLabel(
  term: Pick<TermSummary, "modalityName" | "periodsPerYear" | "period">,
): string {
  const name = term.modalityName === "CENTROS FORMACION HUMANISTICA" ? "CFH" : term.modalityName;
  return term.periodsPerYear === 1 ? name : `${name} ${term.period}`;
}

export function formatTermLabelWithYear(term: TermSummary): string {
  return `${term.year}: ${formatTermLabel(term)}`;
}

export function groupTermsByYear<T extends { year: number }>(terms: T[]) {
  const byYear = new Map<number, T[]>();
  for (const term of terms) {
    const bucket = byYear.get(term.year);
    if (bucket) bucket.push(term);
    else byYear.set(term.year, [term]);
  }
  return [...byYear.entries()]
    .sort((a, b) => b[0] - a[0])
    .map(([year, items]) => ({ value: String(year), items }));
}

export function sortTermsLogical<T extends { year: number; modalityName: string; period: number }>(
  terms: T[],
): T[] {
  return [...terms].sort((a, b) => {
    if (a.year !== b.year) return b.year - a.year;

    const modalityCompare = a.modalityName.localeCompare(b.modalityName);
    if (modalityCompare !== 0) return modalityCompare;

    return b.period - a.period;
  });
}

function readNumber(record: Record<string, unknown>, ...keys: string[]): number | null {
  for (const key of keys) {
    const value = record[key];
    if (typeof value === "number" && Number.isFinite(value)) return value;
    if (typeof value === "string" && value.trim() !== "") {
      const parsed = Number(value);
      if (Number.isFinite(parsed)) return parsed;
    }
  }
  return null;
}

function readString(record: Record<string, unknown>, ...keys: string[]): string | null {
  for (const key of keys) {
    const value = record[key];
    if (typeof value === "string" && value.trim() !== "") return value;
  }
  return null;
}

export function mapTermSummary(raw: unknown): TermSummary | null {
  if (!raw || typeof raw !== "object") return null;
  const record = raw as Record<string, unknown>;
  const id = readNumber(record, "id", "term_id", "termId");
  const year = readNumber(record, "year");
  if (id === null || year === null) return null;

  const modality = readString(record, "modality") ?? "";
  const modalityName = readString(record, "modalityName", "modality_name") ?? modality;

  return {
    id,
    year,
    modality,
    modalityName,
    periodsPerYear: readNumber(record, "periodsPerYear", "periods_per_year") ?? 0,
    period: readNumber(record, "period", "period_number", "periodNumber") ?? 0,
  };
}

export function mapAcademicTerm(raw: unknown): AcademicTerm | null {
  const summary = mapTermSummary(raw);
  if (!summary || !raw || typeof raw !== "object") return null;
  const record = raw as Record<string, unknown>;
  const activeValue = record.active;
  return {
    ...summary,
    active: typeof activeValue === "boolean" ? activeValue : true,
  };
}

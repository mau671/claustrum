import { Effect } from "effect";

import type { TermSummary } from "../domain/Terms";
import type { SqlClient } from "../services/Database";

export interface TermSummaryRow {
  id: number | string;
  university_id?: number | string | null;
  year: number | string;
  modality: string;
  modality_name: string;
  periods_per_year: number | string;
  period_number: number | string;
}

export const toTermSummary = (row: TermSummaryRow): TermSummary => ({
  id: Number(row.id),
  universityId: Number(row.university_id ?? 0),
  year: Number(row.year),
  modality: row.modality,
  modalityName: row.modality_name,
  periodsPerYear: Number(row.periods_per_year),
  period: Number(row.period_number),
});

export const loadTermSummaries = (
  sql: SqlClient,
  ids: readonly number[],
): Effect.Effect<Map<number, TermSummary>, Error> =>
  Effect.gen(function* () {
    const uniqueIds = [...new Set(ids.filter((id) => Number.isFinite(id) && id > 0))];
    if (uniqueIds.length === 0) {
      return new Map<number, TermSummary>();
    }
    const rows = yield* sql.unsafe<TermSummaryRow>(
      `SELECT at.id, am.university_id, at.year, am.code AS modality, am.name AS modality_name,
              am.periods_per_year, at.period_number
       FROM public.academic_term at
       JOIN public.academic_modality am ON am.id = at.academic_modality_id
       WHERE at.id = ANY($1::bigint[])`,
      [uniqueIds],
    );
    return new Map(rows.map((row) => [Number(row.id), toTermSummary(row)]));
  });

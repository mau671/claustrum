/* eslint-disable no-console */
import fs from "node:fs";
import path from "node:path";
import pg from "pg";

import {
  classifyReviewComment,
  COMMENT_QUALITY_VERSION,
} from "../apps/api/src/domain/reviewQuality";
import { loadDatabaseEnv } from "./env";

const { Pool } = pg;

const DEFAULT_BATCH_SIZE = 500;
const DEFAULT_NOTE = "Sin aporte informativo (clasificador v1)";
const DEFAULT_IDS_FILE = "data/reviews-quality/low-value-review-ids.json";
const MAX_RETRIES = 5;

interface LowValueFile {
  readonly hide: number[];
  readonly allow: number[];
  readonly moderation: number[];
  readonly skip: number[];
  readonly counts: Record<string, number>;
}

interface ReviewRow {
  id: string;
  comment: string;
}

interface CandidateRow {
  id: string;
  status: string;
  is_active: boolean;
  comment: string;
}

interface Args {
  isProd: boolean;
  isDryRun: boolean;
  recalibrate: boolean;
  scoresOnly: boolean;
  batchSize: number;
  limit: number | undefined;
  note: string;
  idsFile: string;
}

function parseArgs(): Args {
  const args = process.argv.slice(2).filter((arg) => arg !== "--");
  const valueOf = (flag: string): string | undefined => {
    const index = args.indexOf(flag);
    return index >= 0 ? args[index + 1] : undefined;
  };
  const batchSize = Number(valueOf("--batch-size") ?? DEFAULT_BATCH_SIZE);
  const limitValue = valueOf("--limit");
  const limit = limitValue !== undefined ? Number(limitValue) : undefined;
  const idsFile = valueOf("--ids-file");
  return {
    isProd: args.includes("--prod"),
    isDryRun: args.includes("--dry-run"),
    recalibrate: args.includes("--recalibrate"),
    scoresOnly: args.includes("--scores-only"),
    batchSize:
      Number.isFinite(batchSize) && batchSize > 0 ? Math.floor(batchSize) : DEFAULT_BATCH_SIZE,
    limit:
      limit !== undefined && Number.isFinite(limit) && limit >= 0 ? Math.floor(limit) : undefined,
    note: valueOf("--note") ?? DEFAULT_NOTE,
    idsFile: idsFile
      ? path.resolve(process.cwd(), idsFile)
      : path.resolve(process.cwd(), DEFAULT_IDS_FILE),
  };
}

const chunk = <T>(values: readonly T[], size: number): T[][] => {
  const result: T[][] = [];
  for (let index = 0; index < values.length; index += size) {
    result.push(values.slice(index, index + size));
  }
  return result;
};

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const isRetryable = (error: unknown): boolean => {
  const code = (error as { code?: string } | null)?.code;
  return code === "55P03" || code === "40P01";
};

async function hasQualityColumns(pool: pg.Pool): Promise<boolean> {
  const result = await pool.query(
    `SELECT 1
       FROM information_schema.columns
      WHERE table_schema = 'public'
        AND table_name = 'professor_review'
        AND column_name = 'comment_quality_score'`,
  );
  return result.rowCount === 1;
}

async function runBackfillBatch(
  pool: pg.Pool,
  rows: ReviewRow[],
  values: Array<{ id: number; score: number; version: number }>,
  recalibrate: boolean,
): Promise<number> {
  const client = await pool.connect();
  try {
    for (let attempt = 1; attempt <= MAX_RETRIES; attempt += 1) {
      try {
        await client.query("BEGIN");
        await client.query("SELECT set_config('app.actor_source', 'backfill', true)");
        await client.query("SET LOCAL lock_timeout = '2s'");
        await client.query("SET LOCAL statement_timeout = '30s'");
        const result = await client.query(
          `UPDATE public.professor_review pr
              SET comment_quality_score = v.score,
                  comment_quality_version = v.version
             FROM (
               SELECT * FROM unnest($1::bigint[], $2::smallint[], $3::smallint[])
                 AS t(id, score, version)
             ) v
            WHERE pr.id = v.id
              AND ${
                recalibrate
                  ? "pr.comment_quality_version IS DISTINCT FROM $4"
                  : "pr.comment_quality_score IS NULL"
              }`,
          recalibrate
            ? [
                values.map((value) => value.id),
                values.map((value) => value.score),
                values.map((value) => value.version),
                COMMENT_QUALITY_VERSION,
              ]
            : [
                values.map((value) => value.id),
                values.map((value) => value.score),
                values.map((value) => value.version),
              ],
        );
        if (result.rowCount !== rows.length) {
          throw new Error(
            `Batch updated ${result.rowCount}/${rows.length} rows. ` +
              "Is DATABASE_URL a BYPASSRLS role?",
          );
        }
        await client.query("COMMIT");
        return result.rowCount;
      } catch (error) {
        await client.query("ROLLBACK").catch(() => undefined);
        if (attempt === MAX_RETRIES || !isRetryable(error)) throw error;
        await sleep(250 * 2 ** (attempt - 1));
      }
    }
    return 0;
  } finally {
    client.release();
  }
}

async function backfillScores(pool: pg.Pool, args: Args): Promise<void> {
  console.log("\nPhase 1/2: comment quality scores");
  const histogram = { "no-aporte": 0, "aporta-poco": 0, aporta: 0 };
  let scanned = 0;
  let updated = 0;
  let lastId = 0;
  const startedAt = Date.now();

  for (;;) {
    if (args.limit !== undefined && scanned >= args.limit) break;
    const remaining =
      args.limit === undefined ? args.batchSize : Math.min(args.batchSize, args.limit - scanned);
    if (remaining <= 0) break;

    const where = args.recalibrate
      ? "pr.comment_quality_version IS DISTINCT FROM $2"
      : "pr.comment_quality_score IS NULL";
    const limitPlaceholder = args.recalibrate ? "$3" : "$2";
    const queryParams = args.recalibrate
      ? [lastId, COMMENT_QUALITY_VERSION, remaining]
      : [lastId, remaining];

    const result = await pool.query<ReviewRow>(
      `SELECT pr.id, pr.comment
         FROM public.professor_review pr
        WHERE ${where}
          AND pr.id > $1
        ORDER BY pr.id
        LIMIT ${limitPlaceholder}`,
      queryParams,
    );
    if (result.rows.length === 0) break;

    const rows = result.rows;
    const values = rows.map((row) => {
      const quality = classifyReviewComment(row.comment);
      histogram[quality.tier] += 1;
      return { id: Number(row.id), score: quality.score, version: quality.version };
    });
    scanned += rows.length;
    lastId = Number(rows[rows.length - 1].id);

    if (!args.isDryRun) {
      const count = await runBackfillBatch(pool, rows, values, args.recalibrate);
      updated += count;
      console.log(
        `  batch ${rows[0].id}..${rows[rows.length - 1].id} | scored ${count} | ` +
          `total ${updated} | ${((Date.now() - startedAt) / 1000).toFixed(1)}s`,
      );
    } else if (scanned <= 10) {
      for (const row of rows.slice(0, 5)) {
        const quality = classifyReviewComment(row.comment);
        console.log(
          `  ${row.id} | ${quality.tier} | ${quality.score} | ${row.comment.slice(0, 80)}`,
        );
      }
    }
  }

  const remainingRows = await pool.query<{ count: number }>(
    args.recalibrate
      ? "SELECT count(*)::int AS count FROM public.professor_review WHERE comment_quality_version IS DISTINCT FROM $1"
      : "SELECT count(*)::int AS count FROM public.professor_review WHERE comment_quality_score IS NULL",
    args.recalibrate ? [COMMENT_QUALITY_VERSION] : [],
  );
  const versionRows = await pool.query<{ version: number | null; count: number }>(
    `SELECT comment_quality_version AS version, count(*)::int AS count
       FROM public.professor_review
      GROUP BY comment_quality_version
      ORDER BY comment_quality_version NULLS LAST`,
  );

  console.log(`  scored this run: ${updated}${args.isDryRun ? " (dry run)" : ""}`);
  console.log(`  tiers: ${JSON.stringify(histogram)}`);
  console.log(`  remaining unscored: ${remainingRows.rows[0]?.count ?? 0}`);
  console.log(`  versions: ${JSON.stringify(versionRows.rows)}`);
  console.log(`  elapsed: ${((Date.now() - startedAt) / 1000).toFixed(1)}s`);

  if (!args.isDryRun && args.limit === undefined && (remainingRows.rows[0]?.count ?? 0) > 0) {
    process.exitCode = 1;
  }
}

async function moderateReviews(pool: pg.Pool, args: Args, file: LowValueFile): Promise<void> {
  console.log("\nPhase 2/2: reject approved no-aporte reviews");
  const ids = file.hide.slice(0, args.limit ?? file.hide.length);
  if (ids.length === 0) {
    console.log("  no review ids selected");
    return;
  }

  let updated = 0;
  let skipped = 0;
  const skippedSamples: Array<{ id: string; status: string; isActive: boolean }> = [];
  const startedAt = Date.now();

  for (const batch of chunk(ids, args.batchSize)) {
    const candidates = await pool.query<CandidateRow>(
      `SELECT id, status::text AS status, is_active, comment
         FROM public.professor_review
        WHERE id = ANY($1::bigint[])
          AND status = 'approved'
          AND is_active = TRUE`,
      [batch],
    );

    // Defense in depth: the id list is frozen, but a stale or edited row must
    // never be rejected if its comment now has real information.
    const eligible = candidates.rows.filter(
      (row) => classifyReviewComment(row.comment).tier === "no-aporte",
    );
    const notLowValue = candidates.rows.filter(
      (row) => classifyReviewComment(row.comment).tier !== "no-aporte",
    );
    const eligibleIds = new Set(eligible.map((row) => Number(row.id)));
    const missing = batch.filter((id) => !eligibleIds.has(id));
    skipped += missing.length;
    for (const row of notLowValue.slice(0, 10)) {
      skippedSamples.push({
        id: String(row.id),
        status: `${row.status} (classifier says aporta)`,
        isActive: row.is_active,
      });
    }
    for (const id of missing.slice(0, 20)) {
      const row = await pool.query<{ status: string; is_active: boolean }>(
        "SELECT status::text AS status, is_active FROM public.professor_review WHERE id = $1",
        [id],
      );
      if (row.rows[0] && !notLowValue.some((candidate) => Number(candidate.id) === id)) {
        skippedSamples.push({
          id: String(id),
          status: row.rows[0].status,
          isActive: row.rows[0].is_active,
        });
      }
    }

    if (args.isDryRun) {
      console.log(
        `  batch ${batch[0]}..${batch[batch.length - 1]} | eligible ${eligible.length} | ` +
          `skipped ${missing.length}`,
      );
      for (const row of eligible.slice(0, 5)) {
        console.log(`    ${row.id} | ${row.comment.slice(0, 90)}`);
      }
      continue;
    }

    if (eligible.length === 0) continue;

    const client = await pool.connect();
    try {
      await client.query("BEGIN");
      await client.query("SELECT set_config('app.actor_source', 'moderation-bulk', true)");
      await client.query("SET LOCAL lock_timeout = '2s'");
      await client.query("SET LOCAL statement_timeout = '30s'");
      const result = await client.query<{ id: string }>(
        `UPDATE public.professor_review
            SET status = 'rejected',
                reviewed_at = NOW(),
                reviewed_by = NULL,
                moderation_note = $2,
                updated_at = NOW()
          WHERE id = ANY($1::bigint[])
            AND status = 'approved'
            AND is_active = TRUE
          RETURNING id`,
        [eligible.map((row) => Number(row.id)), args.note],
      );
      if (result.rowCount !== eligible.length) {
        throw new Error(
          `Batch updated ${result.rowCount}/${eligible.length} rows. ` +
            "Is DATABASE_URL a BYPASSRLS role?",
        );
      }
      await client.query("COMMIT");
      updated += result.rowCount ?? 0;
    } catch (error) {
      await client.query("ROLLBACK").catch(() => undefined);
      throw error;
    } finally {
      client.release();
    }

    console.log(
      `  batch ${batch[0]}..${batch[batch.length - 1]} | rejected ${eligible.length} | ` +
        `total ${updated} | ${((Date.now() - startedAt) / 1000).toFixed(1)}s`,
    );
  }

  console.log(`  selected: ${ids.length}`);
  console.log(`  rejected: ${updated}${args.isDryRun ? " (dry run)" : ""}`);
  console.log(`  skipped: ${skipped}`);
  if (skippedSamples.length > 0) {
    console.log("  skipped samples:");
    for (const row of skippedSamples.slice(0, 20)) {
      console.log(`    ${row.id} | ${row.status} | active=${row.isActive}`);
    }
  }
  console.log(`  elapsed: ${((Date.now() - startedAt) / 1000).toFixed(1)}s`);
}

async function main() {
  const args = parseArgs();
  const file = JSON.parse(fs.readFileSync(args.idsFile, "utf8")) as LowValueFile;
  const { connectionString } = loadDatabaseEnv(args.isProd);
  if (!connectionString) {
    console.error(
      args.isProd ? "❌ No DATABASE_URL found in .env.prod" : "❌ No database connection string",
    );
    process.exit(1);
  }

  console.log(
    args.isProd ? "🚀 Targeting PRODUCTION database (.env.prod)" : "💻 Targeting LOCAL database",
  );
  console.log(
    `Mode: ${args.isDryRun ? "DRY RUN (no writes)" : "APPLY"}` +
      `${args.limit !== undefined ? ` | limit: ${args.limit}` : ""}` +
      `${args.recalibrate ? " | recalibrate" : ""}` +
      `${args.scoresOnly ? " | scores only" : ""}`,
  );

  const pool = new pg.Pool({ connectionString, max: 1, connectionTimeoutMillis: 15000 });
  try {
    if (!(await hasQualityColumns(pool))) {
      console.error(
        "❌ Missing comment_quality_score/comment_quality_version. " +
          "Run `pnpm run db:migrate -- --prod` first.",
      );
      process.exit(1);
    }

    await backfillScores(pool, args);
    if (!args.scoresOnly) {
      await moderateReviews(pool, args, file);
    }

    console.log("\nDone.");
    console.log(`  ids file: ${args.idsFile}`);
    console.log(`  counts: ${JSON.stringify(file.counts)}`);
  } finally {
    await pool.end();
  }
}

void main();

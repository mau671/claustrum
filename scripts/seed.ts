/* eslint-disable no-console */
import fs from "node:fs";
import path from "node:path";
import pg from "pg";

import { loadDatabaseEnv } from "./env.ts";

const { Pool } = pg;

const REVIEWS_SEED_DIR = "data/seeds/reviews";
const REVIEW_SUMMARIES_SEED_DIR = "data/seeds/review_summaries";

function extractReviewImportKeys(content: string): string[] {
  const matches = content.matchAll(/'([0-9a-f]{64})'::TEXT/g);
  return [...new Set([...matches].map((match) => match[1]))];
}

function resolveDirName(resolvedDir: string): string {
  return path.basename(resolvedDir);
}

async function main(): Promise<void> {
  const args = process.argv.slice(2).filter((arg) => arg !== "--");
  const isProd = args.includes("--prod");
  // `--reviews` is kept for backwards compatibility: reviews are the default
  // scope, so it only mirrors the flag that `sync-daily-reviews.ts` passes.
  const isReviews = args.includes("--reviews");
  const isSummaries = args.includes("--summaries");
  const isDryRun = args.includes("--dry-run");

  const dirArgIndex = args.indexOf("--dir");
  const targetDir =
    dirArgIndex !== -1 && args[dirArgIndex + 1]
      ? args[dirArgIndex + 1]
      : isSummaries
        ? REVIEW_SUMMARIES_SEED_DIR
        : REVIEWS_SEED_DIR;

  let connectionString = process.env.DATABASE_URL;

  const dbEnv = loadDatabaseEnv(isProd);
  if (isProd) {
    connectionString = connectionString || dbEnv.connectionString;
    if (!connectionString) {
      console.error("❌ Error: No DATABASE_URL found in .env.prod");
      process.exit(1);
    }
    console.log("🚀 Targeting PRODUCTION database (.env.prod)");
  } else {
    connectionString =
      connectionString ||
      dbEnv.connectionString ||
      "postgresql://postgres:postgres@127.0.0.1:54322/postgres";
    console.log("💻 Targeting LOCAL database (127.0.0.1:54322 from .env.dev)");
  }

  const resolvedDir = path.resolve(process.cwd(), targetDir);
  if (!fs.existsSync(resolvedDir)) {
    console.error(`❌ Error: Seed directory not found: ${resolvedDir}`);
    process.exit(1);
  }

  const dirName = resolveDirName(resolvedDir);
  const isReviewsDir = resolvedDir === path.resolve(process.cwd(), REVIEWS_SEED_DIR);
  const isSummariesDir = resolvedDir === path.resolve(process.cwd(), REVIEW_SUMMARIES_SEED_DIR);
  const scope =
    isReviewsDir || (isReviews && !isSummariesDir)
      ? "reviews"
      : isSummariesDir || isSummaries
        ? "review_summaries"
        : dirName;

  const files = fs
    .readdirSync(resolvedDir)
    .filter((f) => f.endsWith(".sql"))
    .sort();

  if (files.length === 0) {
    console.log(`ℹ️ No .sql seed files found in ${targetDir}`);
    return;
  }

  console.log(`📁 Scanning ${files.length} seed files in ${targetDir} (scope: ${scope})...`);

  const pool = new Pool({
    connectionString,
    connectionTimeoutMillis: 10000,
  });

  let client: pg.PoolClient;
  try {
    client = await pool.connect();
  } catch (error) {
    if (!isProd && (error as { code?: string })?.code === "ECONNREFUSED") {
      console.error(
        "❌ Error: Cannot connect to local database at 127.0.0.1:54322.\n   Please start the database with: pnpm run db:start\n",
      );
      process.exit(1);
    }
    throw error;
  }

  try {
    let appliedCount = 0;
    let skippedCount = 0;

    for (const file of files) {
      const fullPath = path.join(resolvedDir, file);
      const content = fs.readFileSync(fullPath, "utf-8");

      // Review seeds are idempotent through `import_key`: if every review in the
      // file is already present, the seed has nothing left to do.
      if (scope === "reviews") {
        const importKeys = extractReviewImportKeys(content);
        if (importKeys.length > 0) {
          const { rows: presentRows } = await client.query<{ present: string }>(
            "SELECT count(DISTINCT import_key)::text AS present FROM public.professor_review WHERE import_key = ANY($1::text[]);",
            [importKeys],
          );
          if (Number(presentRows[0].present) === importKeys.length) {
            console.log(`  [skip] ${file} (reviews already imported)`);
            skippedCount++;
            continue;
          }
        }
      }

      if (isDryRun) {
        console.log(`  [dry-run] Would apply ${file} (scope: ${scope})`);
        appliedCount++;
        continue;
      }

      console.log(`  [apply] ${file} (scope: ${scope})...`);
      const startTime = Date.now();

      try {
        await client.query("BEGIN;");
        await client.query(content);
        await client.query("COMMIT;");
        const elapsed = ((Date.now() - startTime) / 1000).toFixed(2);
        console.log(`  [ok]    ${file} in ${elapsed}s`);
        appliedCount++;
      } catch (err: unknown) {
        try {
          await client.query("ROLLBACK;");
        } catch {
          // Ignore rollback error if the transaction was already aborted.
        }
        const message = err instanceof Error ? err.message : String(err);
        console.error(`\n❌ Error applying seed ${file}:`, message);
        process.exit(1);
      }
    }

    if (isDryRun) {
      console.log(
        `\n✨ Dry run complete! Pending: ${appliedCount}, Skipped: ${skippedCount}, Total: ${files.length}`,
      );
    } else {
      console.log(
        `\n✨ Finished! Applied: ${appliedCount}, Skipped: ${skippedCount}, Total: ${files.length}`,
      );
    }
  } finally {
    client.release();
    await pool.end();
  }
}

main().catch((err: unknown) => {
  const message = err instanceof Error ? err.message : String(err);
  console.error("Fatal error:", message);
  process.exit(1);
});

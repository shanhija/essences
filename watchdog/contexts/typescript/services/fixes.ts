// The fix the (fake) coding agent applies for each known incident slug, keyed
// by slug; the value is {repoPath: newFileContents}. A REAL coding agent writes
// these by reading the code; this fake just looks them up so the demo needs no LLM.
// (Stored as line arrays so backticks/${...} inside the code stay literal.)
//
// The ingest fix follows the coding-agent prompt in ESSENCE.md (Appendix D): it
// does not hide the missing price. Each record without one is logged at WARN with
// its id and is not counted as processed, so the summary reads processed=3/5 and
// the total is unchanged. FakeTriage reads WARN, so a later watchdog pass over the
// fixed app sees these lines as one low/low "unclassified-error" incident: one
// report, no fix attempt, no PR. (The lines say nothing about KeyError, so they
// never match the original incident again.)

const INGEST_FIXED = [
  "// Tiny data-ingest job: the service the watchdog watches (and will patch).",
  "// It sums the prices in a batch of records and logs a summary line. A record with",
  "// no 'price' is skipped, logged at WARN with its id, and not counted as processed.",
  'import { emit } from "./applog.ts";',
  'import { RECORDS, type Rec } from "./records.ts";',
  "",
  "export function process(records: Rec[]): { total: number; processed: number } {",
  "  let total = 0;",
  "  let processed = 0;",
  "  for (const r of records) {",
  "    if (r.price === undefined) {",
  "      emit(\"WARN\", `ingest: record id=${r.id} has no 'price'; skipped, not counted (app/ingest.ts)`);",
  "      continue;",
  "    }",
  "    total += r.price;",
  "    processed += 1;",
  "  }",
  "  return { total, processed };",
  "}",
  "",
  "export function main(): { total: number; processed: number } {",
  '  emit("INFO", "ingest: starting batch");',
  "  const result = process(RECORDS);",
  '  emit("INFO", `ingest: done total=${result.total} processed=${result.processed}/${RECORDS.length}`);',
  "  return result;",
  "}",
  "",
].join("\n");

const TEST_FIXED = [
  'import { test } from "node:test";',
  'import assert from "node:assert/strict";',
  'import { mkdtempSync, readFileSync, rmSync } from "node:fs";',
  'import { tmpdir } from "node:os";',
  'import path from "node:path";',
  'import { process as ingest } from "./ingest.ts";',
  "",
  'test("sums known prices", () => {',
  "  const { total, processed } = ingest([{ id: 1, price: 10 }, { id: 2, price: 5 }]);",
  "  assert.equal(total, 15);",
  "  assert.equal(processed, 2);",
  "});",
  "",
  'test("a record without a price is reported and not counted", () => {',
  '  const dir = mkdtempSync(path.join(tmpdir(), "ingest-test-"));',
  '  const log = path.join(dir, "app.log");',
  "  const saved = process.env.APP_LOG;",
  "  process.env.APP_LOG = log;",
  "  try {",
  "    const { total, processed } = ingest([{ id: 1 }, { id: 2, price: 5 }]);",
  "    assert.deepEqual({ total, processed }, { total: 5, processed: 1 });",
  '    const lines = readFileSync(log, "utf8").trim().split("\\n").map((l) => JSON.parse(l));',
  "    assert.equal(lines.length, 1);",
  '    assert.equal(lines[0].level, "WARN");',
  '    assert.ok(lines[0].text.includes("id=1 "));',
  "  } finally {",
  "    if (saved === undefined) delete process.env.APP_LOG;",
  "    else process.env.APP_LOG = saved;",
  "    rmSync(dir, { recursive: true, force: true });",
  "  }",
  "});",
  "",
].join("\n");

// Deliberately wrong: it doubles every price, so the app's own tests fail. The smoke gate must stop it.
const INGEST_BROKEN = INGEST_FIXED.replace("total += r.price;", "total += r.price * 2;");
if (INGEST_BROKEN === INGEST_FIXED) {
  throw new Error("the broken fix no longer differs from the good one; update its .replace() target");
}

export const CANNED_FIXES: Record<string, Record<string, string>> = {
  "ingest-price-keyerror": {
    "app/ingest.ts": INGEST_FIXED,
    "app/ingest.test.ts": TEST_FIXED,
  },
  "ingest-average-zerodiv": { "app/ingest.ts": INGEST_BROKEN },
  // Decoys: these incidents are not actionable, so a PR for either means the gate (ESSENCE §9) is missing.
  "cache-miss-benign": { "app/decoy.ts": "// must never ship\n" },
  "unclassified-error": { "app/decoy.ts": "// must never ship\n" },
};

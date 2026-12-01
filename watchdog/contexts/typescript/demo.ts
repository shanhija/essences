// End-to-end demo + acceptance check for the closed loop, colored and paced for
// screen recording, so a single run tells the whole story (problem -> the prompt
// -> the fix -> the loop closed).
//
//     node demo.ts             # colored + paced, good for recording a GIF
//     DEMO_FAST=1 node demo.ts  # no pauses (quick check / acceptance)
//     NO_COLOR=1 node demo.ts   # plain text
//
// On Node 22.6 to 22.17, add the flag: `node --experimental-strip-types demo.ts`
// (the demo passes it on to every node process it starts).
//
// Run it after the agent has built watchdog.ts. The repo's app/ is left
// untouched, so it's repeatable. Exits non-zero on any failure.
//
// It checks your wiring against the stand-ins shipped in services/ (FakeTriage and
// CannedCodingAgent): it adds three lines to the log that they classify
// differently, so the watchdog's gates have something to decide. With a real
// triage model or coding agent, run your own acceptance against a real error
// (ESSENCE §14).
import { spawnSync, type SpawnSyncReturns } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { RECORDS } from "./app/records.ts";
import { appTestFiles } from "./services/sandbox.ts";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const LOG = path.join(ROOT, "app.log");
const PRS = path.join(ROOT, ".prs");
const FAST = Boolean(process.env.DEMO_FAST);
const PROMPT = "Build me a service from this essence in this context.";
const WATCHDOG_TIMEOUT_MS = 300_000; // the watchdog here is one pass that exits (AGENTS.md)
const SURFACED = new Set(["WARN", "WARNING", "ERROR"]);
// Lines a real log also contains. The app only ever logs the one bug, so without these the
// watchdog's gates never decide anything. FakeTriage classifies each one differently.
const NOISE: [string, string][] = [
  ["WARN", "cache: benign miss on cold start"],           // noop/high: no fix, no PR (§4D, §9)
  ["WARN", "scheduler: queue depth above soft limit"],    // low/low: report only (§9)
  ["ERROR", "ZeroDivisionError on empty batch (app/ingest.ts)"], // medium/high, canned fix fails the tests (§4F)
];
const failed: string[] = [];

// --- color ---------------------------------------------------------------
const COLOR = (Boolean(process.env.FORCE_COLOR) || Boolean(process.stdout.isTTY)) && !process.env.NO_COLOR;

function c(code: string): (s: string) => string {
  return COLOR ? (s) => `\x1b[${code}m${s}\x1b[0m` : (s) => s;
}

const bold = c("1");
const dim = c("2");
const red = c("31");
const green = c("32");
const yellow = c("33");
const cyan = c("36");
const magenta = c("35");
const brgreen = c("92");
const brred = c("91");

function chip(text: string | number, bg: number): string {
  return COLOR ? `\x1b[1;97;${bg}m ${text} \x1b[0m` : `[${text}]`;
}

function rule(width = 66): string {
  return dim("─".repeat(width));
}

function sleep(ms: number): void {
  if (FAST) return;
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

function typeOut(text: string, code = "1;97", delay = 22): void {
  if (COLOR) process.stdout.write(`\x1b[${code}m`);
  for (const ch of text) {
    process.stdout.write(ch);
    sleep(delay);
  }
  if (COLOR) process.stdout.write("\x1b[0m");
  process.stdout.write("\n");
}

function step(n: number, title: string, bg: number): void {
  console.log();
  console.log(`${chip(n, bg)} ${bold(title)}`);
  console.log(rule());
}

function fail(msg: string): never {
  console.error(brred(msg));
  process.exit(1);
}

type LogLine = { level: string; text: string };

function logLines(logPath: string): LogLine[] {
  if (!existsSync(logPath)) return [];
  return readFileSync(logPath, "utf8").split("\n").filter((l) => l.trim().length > 0).map((l) => JSON.parse(l) as LogLine);
}

function errorTexts(logPath: string): string[] {
  return logLines(logPath).filter((r) => r.level === "ERROR").map((r) => r.text);
}

function parsePr(p: string): { title: string; body: string; diff: string } {
  const raw = readFileSync(p, "utf8");
  const head = raw.split("```diff")[0].split("\n").map((l) => l.trim()).filter((l) => l.length > 0);
  const title = (head[0] ?? "").replace(/^#+\s*/, "");
  const body = head[1] ?? "";
  const i = raw.indexOf("```diff\n");
  const j = raw.lastIndexOf("```");
  const diff = i >= 0 && j > i ? raw.slice(i + "```diff\n".length, j) : "";
  return { title, body, diff };
}

function renderDiff(diff: string): void {
  for (const line of diff.replace(/\n$/, "").split("\n")) {
    let out: string;
    if (line.startsWith("+++") || line.startsWith("---") || line.startsWith("diff --git")) out = bold(line);
    else if (line.startsWith("@@")) out = cyan(line);
    else if (line.startsWith("+")) out = green(line);
    else if (line.startsWith("-")) out = red(line);
    else out = dim(line);
    console.log("   " + out);
    sleep(30);
  }
}

// Every child is node with this process's flags, so `node --experimental-strip-types demo.ts` works.
function node(args: string[], cwd: string, env: NodeJS.ProcessEnv = process.env, timeout?: number): SpawnSyncReturns<string> {
  return spawnSync(process.execPath, [...process.execArgv, ...args], { cwd, env, encoding: "utf8", timeout });
}

function sh(args: string[], cwd: string = ROOT, env: NodeJS.ProcessEnv = process.env): void {
  const r = spawnSync(process.execPath, [...process.execArgv, ...args], { cwd, env, stdio: "inherit" });
  if (r.status !== 0) throw new Error(`command failed: node ${args.join(" ")}`);
}

function check(ok: boolean, claim: string): void {
  console.log("   " + (ok ? green("✓ ") : brred("✗ ")) + claim);
  if (!ok) failed.push(claim);
}

function treeHash(top: string): string {
  const h = createHash("sha256");
  const walk = (d: string): void => {
    for (const n of readdirSync(d).sort()) {
      const p = path.join(d, n);
      if (statSync(p).isDirectory()) walk(p);
      else h.update(path.relative(top, p) + "\0").update(readFileSync(p));
    }
  };
  walk(top);
  return h.digest("hex");
}

// Every PR the code host recorded, by its path under .prs/, whatever slug the watchdog chose.
function findPrs(prsDir: string): string[] {
  const out: string[] = [];
  const walk = (d: string): void => {
    const names = readdirSync(d).sort();
    if (names.includes("pr.md")) out.push(path.relative(prsDir, d));
    for (const n of names) if (statSync(path.join(d, n)).isDirectory()) walk(path.join(d, n));
  };
  if (existsSync(prsDir)) walk(prsDir);
  return out.sort();
}

function prFiles(prsDir: string, pr: string): Record<string, string> {
  const p = path.join(prsDir, pr, "files.json");
  return existsSync(p) ? (JSON.parse(readFileSync(p, "utf8")) as Record<string, string>) : {};
}

// [slug, severity, fix status] for each report the stand-in notifier printed.
function parseReports(stdout: string): [string, string, string][] {
  const out: [string, string, string][] = [];
  for (const block of stdout.split("--- INCIDENT REPORT").slice(1)) {
    const m = block.match(/incident\s*:\s*(\S+)\s+\[([^/\]]*)\//);
    const f = block.match(/\n\s*fix\s*:\s*(.*)/);
    if (m) out.push([m[1], m[2].trim().toLowerCase(), f ? f[1].trim() : ""]);
  }
  return out;
}

function runWatchdog(cwd: string, env: NodeJS.ProcessEnv = process.env): SpawnSyncReturns<string> {
  const p = node(["watchdog.ts"], cwd, env, WATCHDOG_TIMEOUT_MS);
  if (p.error && (p.error as NodeJS.ErrnoException).code === "ETIMEDOUT") {
    fail(`watchdog.ts was still running after ${WATCHDOG_TIMEOUT_MS / 1000}s. The demo expects one pass that exits, not a polling loop (AGENTS.md).`);
  }
  return p;
}

// A copy of this context with another app/ and log, so the watchdog can run on it in isolation.
function contextCopy(tmp: string, appFrom: string, logText: string): string {
  const ctx = path.join(tmp, "ctx");
  const skipTop = new Set([".prs", "app.log", "app"]);
  cpSync(ROOT, ctx, {
    recursive: true,
    filter: (s) => !skipTop.has(path.relative(ROOT, s)) && path.basename(s) !== "node_modules",
  });
  cpSync(appFrom, path.join(ctx, "app"), { recursive: true });
  writeFileSync(path.join(ctx, "app.log"), logText);
  return ctx;
}

function withTmp<T>(prefix: string, fn: (tmp: string) => T): T {
  const tmp = mkdtempSync(path.join(tmpdir(), prefix));
  try {
    return fn(tmp);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}

// A watchdog that really reads the logs does nothing when they hold no errors.
function quietOnCleanLog(): boolean {
  return withTmp("watchdog-clean-", (tmp) => {
    const line = JSON.stringify({ ts: Date.now() / 1000, level: "INFO", text: "ingest: starting batch" }) + "\n";
    const ctx = contextCopy(tmp, path.join(ROOT, "app"), line);
    const p = runWatchdog(ctx);
    return p.status === 0 && findPrs(path.join(ctx, ".prs")).length === 0 && parseReports(p.stdout ?? "").length === 0;
  });
}

// A second pass over the fixed app's own log: no new PR, nothing above low severity.
function quietAfterFix(mergedApp: string, mergedLog: string): boolean {
  return withTmp("watchdog-again-", (tmp) => {
    const ctx = contextCopy(tmp, mergedApp, existsSync(mergedLog) ? readFileSync(mergedLog, "utf8") : "");
    const p = runWatchdog(ctx);
    const loud = parseReports(p.stdout ?? "").filter(([, sev]) => sev === "medium" || sev === "high");
    return p.status === 0 && findPrs(path.join(ctx, ".prs")).length === 0 && loud.length === 0;
  });
}

// The diff a human reviews must be the change that lands. Needs git; skipped if absent.
function diffIsWhatMerges(diff: string, mergedApp: string): boolean {
  return withTmp("watchdog-apply-", (tmp) => {
    cpSync(path.join(ROOT, "app"), path.join(tmp, "app"), { recursive: true });
    if (spawnSync("git", ["init", "-q"], { cwd: tmp }).error) return true;
    const r = spawnSync("git", ["apply", "-"], { cwd: tmp, input: diff, encoding: "utf8" });
    return diff.length > 0 && r.status === 0 && treeHash(path.join(tmp, "app")) === mergedApp;
  });
}

// --- the demo ------------------------------------------------------------
console.log();
console.log("   " + bold(cyan("watchdog-essence")) + dim("  ·  typescript context"));

// 1) BEFORE: the buggy app logs errors
step(1, "BEFORE  —  run the buggy app; it logs errors", 41);
if (existsSync(LOG)) rmSync(LOG);
if (existsSync(PRS)) rmSync(PRS, { recursive: true, force: true });
sh(["run_app.ts"]);
const before = errorTexts(LOG);
for (const e of before) {
  console.log("   " + brred("✗") + " " + e);
  sleep(300);
}
if (before.length === 0) fail("expected the buggy app to log errors (has app/ been changed? `git checkout -- app` restores it)");
sleep(900);

// 2) THE PROMPT: build a watchdog from the essence
step(2, "THE PROMPT  —  hand your coding agent the essence + one line", 45);
sleep(400);
console.log();
console.log("   " + dim("So you tell your coding agent (tested with Claude Code):"));
console.log();
process.stdout.write("   " + dim("you") + " " + magenta("▸") + " ");
typeOut(`"${PROMPT}"`);
sleep(500);
console.log();
console.log("   " + dim("→ a coding agent reads ") + cyan("ESSENCE.md") + dim(" + ") + cyan("AGENTS.md")
  + dim(" and writes ") + cyan("watchdog.ts") + dim("."));
console.log("   " + dim("  (try it yourself; here we just run the watchdog it produces.)"));
sleep(900);

// 3) WATCHDOG: read logs -> fix -> open a PR
step(3, "WATCHDOG  —  read the logs, draft a fix, open a PR", 44);
console.log("   " + dim("running watchdog.ts …"));
const appBefore = treeHash(path.join(ROOT, "app"));
for (const [level, text] of NOISE) appendFileSync(LOG, JSON.stringify({ ts: Date.now() / 1000, level, text }) + "\n");
const sandboxTmp = mkdtempSync(path.join(tmpdir(), "watchdog-tmp-"));
const proc = runWatchdog(ROOT, { ...process.env, TMPDIR: sandboxTmp, TEMP: sandboxTmp, TMP: sandboxTmp });
const sandboxesLeft = readdirSync(sandboxTmp);
rmSync(sandboxTmp, { recursive: true, force: true });
if (proc.status !== 0) {
  process.stdout.write(proc.stdout ?? "");
  process.stderr.write(proc.stderr ?? "");
  fail("watchdog.ts is not built yet, or it crashed (stack trace above). See AGENTS.md.");
}
const prs = findPrs(PRS);
if (prs.length === 0) {
  process.stdout.write(proc.stdout ?? "");
  fail("the watchdog opened no pull request (expected one under .prs/).");
}
// The one to merge: the first PR that is not a decoy fix (a later check fails if there are more).
const pr = prs.find((p) => !("app/decoy.ts" in prFiles(PRS, p))) ?? prs[0];
const { body, diff } = parsePr(path.join(PRS, pr, "pr.md"));
sleep(400);
console.log();
console.log("   " + green("✓") + " " + bold("watchdog opened a pull request") + dim(`  (${pr})`));
if (body) console.log("   " + dim("  root cause: ") + body);
console.log();
console.log("   " + dim("patch ") + rule(58));
sleep(1000);
renderDiff(diff);
console.log("   " + rule(64));
console.log("   " + dim("note: here, triage and the fix are deterministic stand-ins (no API key)."));
console.log();
const reports = parseReports(proc.stdout ?? "");
const slugs = reports.map(([s]) => s);
check(treeHash(path.join(ROOT, "app")) === appBefore, "the real working tree is untouched (§2)");
check(prs.length === 1, `exactly one PR, none for noise or a failing fix (§9, §4F): got ${prs.join(", ")}`);
check(reports.some(([, , st]) => st.toLowerCase().includes("smoke") && st.toLowerCase().includes("fail")),
  "the smoke gate ran: the broken fix is reported as failing the tests (§4F)");
check(new Set(slugs).size === slugs.length && reports.filter(([, sev]) => sev !== "noop").length === 3,
  `one report per incident (§10): got ${slugs.join(", ")}`);
check(sandboxesLeft.length === 0, "the sandbox was cleaned up");
check(quietOnCleanLog(), "a log with no errors produces no PR and no report");
sleep(1000);

// 4) MERGE + AFTER
step(4, "MERGE the PR (you, the human) and re-run", 42);
const files = prFiles(PRS, pr);
const work = mkdtempSync(path.join(tmpdir(), "watchdog-merge-"));
try {
  cpSync(path.join(ROOT, "app"), path.join(work, "app"), { recursive: true });
  for (const [rel, content] of Object.entries(files)) {
    const p = path.join(work, rel);
    mkdirSync(path.dirname(p), { recursive: true });
    writeFileSync(p, content);
  }
  const mergedApp = treeHash(path.join(work, "app"));
  cpSync(path.join(ROOT, "package.json"), path.join(work, "package.json"));
  writeFileSync(path.join(work, "run.ts"), 'import { main } from "./app/ingest.ts";\nmain();\n');
  const mergedLog = path.join(work, "app.log");
  const ran = node(["run.ts"], work, { ...process.env, APP_LOG: mergedLog });
  const lines = logLines(mergedLog);
  for (const l of lines) if (SURFACED.has(l.level)) console.log("   " + yellow("! ") + dim(l.level + " ") + l.text);
  if (ran.status !== 0) process.stderr.write(ran.stderr ?? "");
  console.log();
  const missing = RECORDS.filter((r) => r.price === undefined).map((r) => r.id);
  check(ran.status === 0 && !(ran.stderr ?? "").includes("KeyError") && !lines.some((l) => l.text.includes("KeyError")),
    "the KeyError is gone: the job runs to the end with no KeyError");
  check(missing.every((id) => lines.some((l) => SURFACED.has(l.level) && new RegExp(`(?<!\\d)${id}(?!\\d)`).test(l.text))),
    `each record without a price (${missing.join(", ")}) is named in the log at WARN or ERROR`);
  const tests = appTestFiles(work);
  const t = node(["--test", ...tests], work, { ...process.env, APP_LOG: path.join(work, "t.log") });
  check(tests.length > 0 && t.status === 0, "the merged code passes the app's own tests");
  check(diffIsWhatMerges(diff, mergedApp), "the diff a human reviews is the change that merges");
  check(quietAfterFix(path.join(work, "app"), mergedLog),
    "a second watchdog pass over the fixed app opens no PR and no medium or high incident");
} finally {
  rmSync(work, { recursive: true, force: true });
}
sleep(700);
if (failed.length) fail(`\nLoop not closed: ${failed.length} acceptance check(s) failed.`);

// finale
console.log();
console.log(green("─".repeat(66)));
console.log("   " + brgreen(bold("✓  LOOP CLOSED")) + "   " + dim("the watchdog's PR fixed the code that produced the logs."));
console.log(green("─".repeat(66)));
console.log("   " + dim("checked here: your wiring, both gates, one report per incident, an untouched tree, the patch."));
console.log("   " + dim("canned here: triage and the fix (no LLM ran). The ../fastapi context needs real ones."));

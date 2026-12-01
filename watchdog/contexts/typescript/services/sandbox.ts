// Sandbox — an isolated copy of the app where a fix can be drafted and tested
// without touching your working tree. Here it's a temp dir + a subprocess; swap
// for a container/VM (ESSENCE §4E). The non-negotiable is pristine + isolated.
//
// A coding agent may change the copy either way: by handing files to
// `writeFiles`, or by editing files under `this.dir` directly (as a CLI agent
// does). `diff()` and `changedFiles()` compare the whole copy against the
// snapshot taken when it was made, so both ways are seen.
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

const SKIP_DIRS = new Set(["node_modules", ".git", "__pycache__"]);
const TEST_FILE = /(^test|[.\-_]test)\.[cm]?[jt]s$/;

export class LocalSandbox {
  dir: string;
  orig: Map<string, string>;

  constructor(srcRoot: string) {
    this.dir = mkdtempSync(path.join(tmpdir(), "watchdog-sandbox-"));
    cpSync(path.join(srcRoot, "app"), path.join(this.dir, "app"), { recursive: true });
    // The module type ("type": "module") lives in package.json; older Node needs it to load app/.
    if (existsSync(path.join(srcRoot, "package.json"))) {
      cpSync(path.join(srcRoot, "package.json"), path.join(this.dir, "package.json"));
    }
    this.orig = this.snapshot();
  }

  // Every file under app/ by relative path (dependency and VCS folders skipped).
  snapshot(): Map<string, string> {
    const out = new Map<string, string>();
    const walk = (d: string): void => {
      for (const n of readdirSync(d).sort()) {
        const p = path.join(d, n);
        if (statSync(p).isDirectory()) {
          if (!SKIP_DIRS.has(n)) walk(p);
        } else {
          out.set(path.relative(this.dir, p).split(path.sep).join("/"), readFileSync(p, "utf8"));
        }
      }
    };
    walk(path.join(this.dir, "app"));
    return out;
  }

  writeFiles(files: Record<string, string>): void {
    const root = realpathSync(this.dir);
    for (const [rel, content] of Object.entries(files)) {
      const p = path.resolve(root, rel);
      if (!p.startsWith(root + path.sep)) throw new Error(`path escapes the sandbox: ${rel}`);
      mkdirSync(path.dirname(p), { recursive: true });
      writeFileSync(p, content);
    }
  }

  // Runs the app's whole test set (every *.test.ts and similar file under app/).
  runTests(): { passed: boolean; output: string } {
    const files = appTestFiles(this.dir);
    if (files.length === 0) return { passed: false, output: "no test files found under app/" };
    const res = spawnSync(process.execPath, [...process.execArgv, "--test", ...files], {
      cwd: this.dir, encoding: "utf8",
      env: { ...process.env, APP_LOG: path.join(this.dir, "sandbox.log") },
    });
    return { passed: res.status === 0, output: (res.stdout ?? "") + (res.stderr ?? "") };
  }

  // {path: new contents} for every file added or changed since the copy was made.
  changedFiles(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const [rel, text] of this.snapshot()) {
      if (this.orig.get(rel) !== text) out[rel] = text;
    }
    return out;
  }

  // A unified diff of the copy against the snapshot; `git apply` accepts it.
  diff(): string {
    const now = this.snapshot();
    let out = "";
    for (const rel of [...new Set([...this.orig.keys(), ...now.keys()])].sort()) {
      const a = this.orig.get(rel);
      const b = now.get(rel);
      if (a !== b) out += unifiedDiff(rel, a, b);
    }
    return out;
  }

  cleanup(): void {
    rmSync(this.dir, { recursive: true, force: true });
  }
}

// The app's test files under root/app, as paths relative to root.
export function appTestFiles(root: string): string[] {
  const out: string[] = [];
  const walk = (d: string): void => {
    for (const n of readdirSync(d).sort()) {
      const p = path.join(d, n);
      if (statSync(p).isDirectory()) {
        if (!SKIP_DIRS.has(n)) walk(p);
      } else if (TEST_FILE.test(n)) {
        out.push(path.relative(root, p));
      }
    }
  };
  walk(path.join(root, "app"));
  return out;
}

// Lines with their "\n" kept, so a missing newline at end of file is a difference too.
function lines(s: string | undefined): string[] {
  if (!s) return [];
  const parts = s.split("\n");
  const last = parts.pop() as string;
  const out = parts.map((l) => l + "\n");
  if (last !== "") out.push(last);
  return out;
}

type Op = [" " | "-" | "+", string];

// The shortest edit script by longest common subsequence (files here are small).
function editScript(a: string[], b: string[]): Op[] {
  const n = a.length;
  const m = b.length;
  if (n * m > 4_000_000) return [...a.map((l): Op => ["-", l]), ...b.map((l): Op => ["+", l])];
  const lcs = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const ops: Op[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      ops.push([" ", a[i++]]);
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) ops.push(["-", a[i++]]);
    else ops.push(["+", b[j++]]);
  }
  while (i < n) ops.push(["-", a[i++]]);
  while (j < m) ops.push(["+", b[j++]]);
  return ops;
}

// A unified diff in git's format: hunks with 3 lines of context, /dev/null for
// new and deleted files, and a marker where a file has no final newline.
function unifiedDiff(rel: string, a: string | undefined, b: string | undefined): string {
  const ops = editScript(lines(a), lines(b));
  const changed = ops.flatMap((op, k) => (op[0] === " " ? [] : [k]));
  if (changed.length === 0) return "";
  const ctx = 3;
  const hunks: [number, number][] = [];
  let hs = Math.max(0, changed[0] - ctx);
  let he = Math.min(ops.length, changed[0] + 1 + ctx);
  for (const k of changed.slice(1)) {
    if (k - ctx <= he) {
      he = Math.min(ops.length, k + 1 + ctx);
    } else {
      hunks.push([hs, he]);
      hs = k - ctx;
      he = Math.min(ops.length, k + 1 + ctx);
    }
  }
  hunks.push([hs, he]);
  const oldAt: number[] = [];
  const newAt: number[] = [];
  let o = 0;
  let nw = 0;
  for (const [mark] of ops) {
    oldAt.push(o);
    newAt.push(nw);
    if (mark !== "+") o++;
    if (mark !== "-") nw++;
  }
  let out = `--- ${a === undefined ? "/dev/null" : `a/${rel}`}\n+++ ${b === undefined ? "/dev/null" : `b/${rel}`}\n`;
  for (const [s, e] of hunks) {
    let oc = 0;
    let nc = 0;
    let body = "";
    for (const [mark, line] of ops.slice(s, e)) {
      if (mark !== "+") oc++;
      if (mark !== "-") nc++;
      body += mark + line + (line.endsWith("\n") ? "" : "\n\\ No newline at end of file\n");
    }
    out += `@@ -${oc === 0 ? oldAt[s] : oldAt[s] + 1},${oc} +${nc === 0 ? newAt[s] : newAt[s] + 1},${nc} @@\n${body}`;
  }
  return out;
}

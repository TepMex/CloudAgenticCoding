import { cp, mkdir, rm, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";

const root = import.meta.dir;
const frontend = path.join(root, "frontend");
const dist = path.join(root, "dist");

async function collectReport() {
  const results = path.join(root, "results");
  const experiments: Record<string, unknown> = {};
  const expDir = path.join(results, "experiments");
  if (existsSync(expDir)) {
    const glob = new Bun.Glob("E*.json");
    for await (const file of glob.scan(expDir)) {
      experiments[file.replace(".json", "")] = JSON.parse(await Bun.file(path.join(expDir, file)).text());
    }
  }
  let tokenizer = {};
  const tokDir = path.join(results, "tokenizer");
  if (existsSync(tokDir)) {
    const glob = new Bun.Glob("*.stats.json");
    for await (const file of glob.scan(tokDir)) {
      tokenizer = JSON.parse(await Bun.file(path.join(tokDir, file)).text());
      break;
    }
  }
  let doctor = {};
  const doctorPath = path.join(results, "doctor.json");
  if (existsSync(doctorPath)) doctor = JSON.parse(await Bun.file(doctorPath).text());
  let vocab: unknown[] = [];
  const vocabPath = path.join(results, "tokenizer", "vocab_sample.json");
  if (existsSync(vocabPath)) vocab = JSON.parse(await Bun.file(vocabPath).text());
  const experiments_v2: Record<string, unknown> = {};
  const v2Dir = path.join(results, "v2", "experiments");
  if (existsSync(v2Dir)) {
    const glob = new Bun.Glob("E*.json");
    for await (const file of glob.scan(v2Dir)) {
      experiments_v2[file.replace(".json", "")] = JSON.parse(await Bun.file(path.join(v2Dir, file)).text());
    }
  }
  let provenance_v2 = {};
  const provPath = path.join(results, "v2", "provenance.json");
  if (existsSync(provPath)) provenance_v2 = JSON.parse(await Bun.file(provPath).text());
  let compare_v1_v2 = {};
  const comparePath = path.join(results, "v2", "compare_v1_v2.json");
  if (existsSync(comparePath)) compare_v1_v2 = JSON.parse(await Bun.file(comparePath).text());
  return { doctor, tokenizer, experiments, experiments_v2, provenance_v2, compare_v1_v2, vocab_browser: vocab };
}

const proc = Bun.spawn(["bun", "install"], { cwd: frontend, stdout: "inherit", stderr: "inherit" });
await proc.exited;
const build = Bun.spawn(["bun", "run", "build"], {
  cwd: frontend,
  stdout: "inherit",
  stderr: "inherit",
  env: { ...process.env },
});
if ((await build.exited) !== 0) process.exit(1);

await rm(dist, { recursive: true, force: true });
await mkdir(path.join(dist, "data"), { recursive: true });
await cp(path.join(frontend, "dist"), dist, { recursive: true });
await writeFile(path.join(dist, "data", "report.json"), JSON.stringify(await collectReport()));
console.log("built polyglot-llm dist");

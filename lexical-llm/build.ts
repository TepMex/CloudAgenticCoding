import { cp, mkdir, rm, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";

const root = import.meta.dir;
const web = path.join(root, "web");
const dist = path.join(root, "dist");

async function collectReport() {
  const results = path.join(root, "results");
  let report: unknown = {};
  const reportPath = path.join(results, "report.json");
  if (existsSync(reportPath)) report = JSON.parse(await Bun.file(reportPath).text());
  let tokenizer = {};
  const tok = path.join(results, "tokenizer", "stats.json");
  if (existsSync(tok)) tokenizer = JSON.parse(await Bun.file(tok).text());
  let doctor = {};
  const doctorPath = path.join(results, "doctor.json");
  if (existsSync(doctorPath)) doctor = JSON.parse(await Bun.file(doctorPath).text());
  const samples: unknown[] = [];
  for (const phase of ["smoke", "development", "final"]) {
    const aggDir = path.join(results, "aggregated", phase);
    const rawDir = path.join(results, "raw", phase);
    const dir = existsSync(aggDir) ? aggDir : rawDir;
    if (!existsSync(dir)) continue;
    const glob = new Bun.Glob("*.json");
    for await (const file of glob.scan(dir)) {
      const blob = JSON.parse(await Bun.file(path.join(dir, file)).text());
      const rawPath = path.join(rawDir, file);
      let rawItems: any[] = [];
      if (existsSync(rawPath)) {
        rawItems = JSON.parse(await Bun.file(rawPath).text()).items || [];
      }
      const stepsById = new Map(rawItems.map((item: any) => [item.id, item.steps || []]));
      samples.push({
        config: blob.config || blob.config,
        aggregate: blob.aggregate,
        items: (blob.items || []).map((item: any) => ({ ...item, steps: stepsById.get(item.id) || item.steps || [] })),
      });
    }
  }
  const profiles: Record<string, unknown> = {};
  const profDir = path.join(root, "data", "profiles");
  const pglob = new Bun.Glob("V*.json");
  for await (const file of pglob.scan(profDir)) {
    profiles[file.replace(".json", "")] = JSON.parse(await Bun.file(path.join(profDir, file)).text());
  }
  const dataset: unknown[] = [];
  for (const split of ["smoke", "dev"]) {
    const p = path.join(root, "data", "datasets", `${split}.jsonl`);
    if (!existsSync(p)) continue;
    const text = await Bun.file(p).text();
    for (const line of text.split("\n")) {
      if (line.trim()) dataset.push(JSON.parse(line));
    }
  }
  return { doctor, tokenizer, report, samples, profiles, dataset };
}

const proc = Bun.spawn(["bun", "install"], { cwd: web, stdout: "inherit", stderr: "inherit" });
await proc.exited;
const build = Bun.spawn(["bun", "run", "build"], {
  cwd: web,
  stdout: "inherit",
  stderr: "inherit",
  env: { ...process.env },
});
if ((await build.exited) !== 0) process.exit(1);

await rm(dist, { recursive: true, force: true });
await mkdir(path.join(dist, "data"), { recursive: true });
await cp(path.join(web, "dist"), dist, { recursive: true });
await writeFile(path.join(dist, "data", "report.json"), JSON.stringify(await collectReport()));
console.log("built lexical-llm dist");

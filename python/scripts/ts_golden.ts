// Regenerates python/tests/golden/ts_tool_outputs.json from the TypeScript tools, for the parity test.
// Run from the repo root after `npm ci`:  node python/scripts/ts_golden.ts
import { writeFileSync, readFileSync } from "node:fs";
import { runTool } from "../../src/tools/index.ts";

const path = new URL("../tests/golden/ts_tool_outputs.json", import.meta.url);
const cases: [string, unknown][] = JSON.parse(readFileSync(new URL("../tests/golden/cases.json", import.meta.url), "utf8"));
const out = [];
for (const [name, input] of cases) out.push({ name, input, output: JSON.parse((await runTool(name, input)).content) });
writeFileSync(path, JSON.stringify(out, null, 1) + "\n");
console.log(`wrote ${out.length} cases`);

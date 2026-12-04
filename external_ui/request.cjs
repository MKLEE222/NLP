// Measure the upstream tokenizer result (IDs, count, segments), before React renders it.
const fs = require("node:fs");
const zlib = require("node:zlib");
const assert = require("node:assert/strict");
const { transformSync } = require("esbuild");
const { get_encoding } = require("tiktoken");
const { performance } = require("node:perf_hooks");
const { join, resolve } = require("node:path");

const original = fs.readFileSync("viewer/src/utils/segments.ts", "utf8")
  .split("export function getHuggingfaceSegments(")[0];
function change(source, a, b) {
  assert.equal(source.split(a).length, 2);
  return source.replace(a, b);
}
function compile(source, file) {
  const dest = resolve("external_ui", file);
  fs.writeFileSync(dest, transformSync(source, { loader: "ts", format: "cjs" }).code);
  return require(dest).getTiktokenSegments;
}
const single = change(change(original, "  inputText: string\n", "  inputText: string, tokens: number[]\n"),
  '  const tokens = encoder.encode(inputText, "all");', '');
let cursor = change(single, "let inputGraphemes = graphemer.splitGraphemes(inputText);",
  "let cursor = 0; const inputGraphemes = graphemer.splitGraphemes(inputText);");
cursor = change(cursor, 'inputGraphemes[idx] === item', 'inputGraphemes[cursor + idx] === item');
cursor = change(cursor, 'inputGraphemes = inputGraphemes.slice(graphemes.length);', 'cursor += graphemes.length;');

const segmenters = { upstream: compile(original, "orig.cjs"), single: compile(single, "single.cjs"),
  cursor: compile(cursor, "cursor.cjs") };
const trace = JSON.parse(zlib.gunzipSync(fs.readFileSync(join("editing-traces", "sequential_traces", "clownschool_flat.json.gz"))));
const edits = trace.txns.flatMap(tx => tx.patches);
const indices = new Set([1, 2, 3].flatMap(i => {
  const at = Math.floor(edits.length * i / 4);
  return [at, at + 1];
}));
const snapshots = [];
let doc = trace.startContent;
for (let i = 0; i < edits.length; ++i) {
  const [p, n, s] = edits[i];
  doc = doc.slice(0,p) + s + doc.slice(p+n);
  if (indices.has(i)) snapshots.push(doc);
}
assert.equal(doc, trace.endContent);
assert.ok(snapshots.every(s => /^[\x00-\x7f]*$/.test(s))); // trace offsets are Unicode code points
const rows = [];
for (const name of ["cl100k_base", "o200k_base"]) {
  const enc = get_encoding(name);
  const inputs = snapshots.map(text => ({ text, ids: [...enc.encode(text, "all")] }));
  function request(mode, { text, ids }) {
    const tokens = mode === "given_ids" ? ids.slice() : [...enc.encode(text, "all")];
    const segments = (mode === "given_ids" ? segmenters.cursor : segmenters[mode])(enc, text, tokens);
    return { name: enc.name, count: tokens.length, tokens, segments };
  }
  const modes = ["upstream", "single", "cursor", "given_ids"];
  const rounds = Object.fromEntries(modes.map(m => [m, []]));
  for (const input of [...inputs, { text:"🙂e\u0301<|endoftext|>", ids:[...enc.encode("🙂e\u0301<|endoftext|>", "all")] }]) {
    const expected = request("upstream", input);
    for (const mode of modes.slice(1)) assert.deepEqual(request(mode, input), expected);
  }
  for (let r = 0; r < 4; r++) {
    for (let k = 0; k < modes.length; k++) {
      const m = modes[(r+k) % modes.length];
      const started = performance.now();
      for (const input of inputs) request(m, input);
      rounds[m].push(performance.now() - started);
    }
  }
  const medians = Object.fromEntries(modes.map(m => {
    const s = [...rounds[m]].sort((a,b) => a-b);
    return [m, (s[1]+s[2])/2];
  }));
  const row = { name, sizes: snapshots.map(s => s.length), medians, rounds };
  rows.push(row);
  console.log("VIEW_RESULT", JSON.stringify(row));
  enc.free();
}
fs.writeFileSync("view_results.json", JSON.stringify(rows, null, 2));

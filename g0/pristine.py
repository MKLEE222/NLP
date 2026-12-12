"""Add pristine upstream controls to the generated probe; modify only the research copy."""
from pathlib import Path
import sys

work = Path(sys.argv[1])
probe = work / "probe"
research = work / "source/mtc/Cargo.toml"
research.write_text(research.read_text().replace('name = "mtc-inc-bpe"', 'name = "mtc-research"', 1))
manifest = probe / "Cargo.toml"
manifest.write_text(manifest.read_text().replace(
    'mtc-inc-bpe={path="../source/mtc"}',
    'mtc-inc-bpe={package="mtc-research",path="../source/mtc"}\n'
    'pristine={package="mtc-inc-bpe",path="../source/pristine"}'))
lock = probe / "Cargo.lock"
raw = lock.read_text()
start = raw.index('[[package]]\nname = "mtc-inc-bpe"')
record = raw[start:raw.index("\n\n", start)]
raw = raw.replace(record, record + "\n\n" + record.replace("mtc-inc-bpe", "mtc-research"))
lock.write_text(raw.replace(' "mtc-inc-bpe",', ' "mtc-inc-bpe",\n "mtc-research",'))

main = (probe / "src/main.rs").read_text()
model = main[main.index("fn paper_model("):main.index("fn paper_encode(")]
model = model.replace("fn paper_model(", "fn pristine_model(")
path = probe / "src/operators.inc.rs"
s = path.read_text()
# Generate from the exact matched outer loop. Only the public state and feed use pristine.
start = s.index("    fn encode_adaptive_unified")
body = s[start:s.index("    fn encode_dense_a_bt", start)]
assert body.count("state.feed(inc.find_by_byte_unchecked") == 4
body = body.replace("fn encode_adaptive_unified", "fn clean_matched")
body = body.replace("        fe: &Frontends,", "        clean: &pristine::IncBpeTokenizer,\n        fe: &Frontends,", 1)
body = body.replace("Some(inc.tokenization())", "Some(clean.tokenization())")
body = body.replace("state.feed(inc.find_by_byte_unchecked", "state.feed(clean.find_by_byte_unchecked")
assert "clean: &pristine" in body and "Some(clean.tokenization())" in body
module = """
    mod upstream {
        use super::CoreBPE;
        use pristine::{Dictionary, IncBpeTokenizer, NormalizedDict, Vocab};
""" + model.replace("fn pristine_model(", "pub(super) fn pristine_model(") + "\n    }\n"
s = s[:start] + module + body + s[start:]
s = s.replace("let inc = paper_model(&c);", "let inc = paper_model(&c);\n        let clean = upstream::pristine_model(&c);")
s = s.replace("run_arm(arm_idx, &c,", "run_arm(&clean, arm_idx, &c,")
s = s.replace("run_arm(arm, c,", "run_arm(clean, arm, c,")
s = s.replace("    fn run_arm(\n", "    fn run_arm(\n        clean: &pristine::IncBpeTokenizer,\n")
s = s.replace('"trace_piece",', '"trace_piece", "pristine_matched", "pristine_tokenize",')
s = s.replace("28,29,30,32];", "28,29,30,32,34,35];")
s = s.replace("            29 => super::encode", """            34 => if dense_triples(text) {
                clean_matched::<2,false,false,true,9>(clean,fe,vocab_data,inc,ak,text)
            } else {
                clean_matched::<1,false,false,true,9>(clean,fe,vocab_data,inc,ak,text)
            },
            35 => {
                let mut out = Vec::with_capacity(text.len()/4);
                for piece in g.split(text) {
                    let state = clean.tokenize(piece.bytes().map(|b|clean.find_by_byte_unchecked(b)));
                    let offset = out.len();
                    out.extend(state.current_token_chain().token_ids().map(|t|t.inner()));
                    out[offset..].reverse();
                }
                out
            }
            29 => super::encode""")
assert "28,29,30,32,34,35];" in s and s.count("run_arm(&clean, arm_idx") == 2
path.write_text(s)

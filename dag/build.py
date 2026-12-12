"""Generate the missing factorial cell and untimed clones after quotient_regime/install.py."""
from pathlib import Path
import sys

work = Path(sys.argv[1])
kernel = work / "source/mtc/src/inc_bpe.rs"
ops = work / "probe/src/operators.inc.rs"
src = kernel.read_text()


def method(signature):
    start = src.index(signature)
    return src[start:src.index("\n    }", start) + 6]


def once(body, needle, replacement):
    assert body.count(needle) == 1, needle
    return body.replace(needle, replacement)


root = method("pub fn research_seed<")
a1 = method("pub fn research_bytes_fast(")
dual = once(root, "research_seed<", "root_dual<")
dual = once(dual, "ak:&AdaptiveKernel,", "ak:&AdaptiveKernel, records: &mut Vec<(u32,u32)>,")
dual = once(dual, "return self.research_bytes_fast(b,out,ws);", "return self.a1_dual(records,b,out,ws);")
dual = once(dual, "let eager_ptr=ws.eager.as_mut_ptr();", """records.clear();
        records.reserve(len);
        for pos in 1..=i {
            let record = &self.forest_data[ws.eager[pos]];
            records.push((record.skip_len as u32, record.repr_id.inner()));
        }
        let eager_ptr=ws.eager.as_mut_ptr();""")
dual = once(dual, "            i += 1;", """            let record = &self.forest_data[id];
            records.push((record.skip_len as u32, record.repr_id.inner()));
            i += 1;""")
dual = dual[:dual.index("            let fid = unsafe")] + """            let (skip, id) = records[p - 1];
            out.push(id);
            p -= skip as usize;
""" + dual[dual.index("        }\n        out[start..]"):]

# Clone the pinned methods. Record only successful predecessor reads, including repeats.
trace_args = "reads: &std::cell::RefCell<Vec<Vec<usize>>>, searches: &mut Vec<usize>,"
feed = method("pub fn feed(&mut self, token_id: TokenId)")
feed = once(feed, "pub fn feed(", "fn trace_feed(")
feed = once(feed, "token_id: TokenId)", "token_id: TokenId, " + trace_args + ")")
feed = once(feed, "self.forest_ids[len - skip]", """reads.borrow_mut()[len + 1].push(len + 1 - skip);
                    self.forest_ids[len - skip]""")
feed = once(feed, "forest_id = tree.search", "searches.push(self.forest_ids.len()+1);\n                forest_id = tree.search")


def instrument(body):
    clone = once(body, "pub fn research_", "fn trace_")
    clone = once(clone, "ws: &mut FastEagerScratch,", "ws: &mut FastEagerScratch, " + trace_args)
    clone = once(clone, "unsafe { *eager_ptr.add(p_idx - s) }",
                 "reads.borrow_mut()[p_idx].push(p_idx - s);\n                    unsafe { *eager_ptr.add(p_idx - s) }")
    return once(clone, "self.trees.get(longest).search(get)",
                "searches.push(p_idx);\n                self.trees.get(longest).search(get)")


with kernel.open("a") as stream:
    stream.write("\nimpl<T: Borrow<IncBpeTokenizer>> IncBpeTokenization<T> {\n" + feed + "\n}\n")
    stream.write("impl IncBpeTokenizer {\n    #[inline]\n" + dual + "\n")
    stream.write(instrument(a1) + "\n" + instrument(root) + "\n")
    stream.write((Path(__file__).parent / "trace.rs").read_text() + "\n}\n")

s = ops.read_text()
key = "if SEED==12 {"
assert s.count(key) == 4
s = s.replace(key, """if SEED==14 {inc.root_dual::<true,false>(ak,&mut records,b,&mut out,&mut fast_ws);}
                        else if SEED==15 {inc.trace_piece(ak,b,&mut out,&mut fast_ws);}
                        else if SEED==12 {""")
s = once(s, '"a1_closure",', '"a1_closure", "root_dual", "trace_piece",')
s = once(s, "28,29,30];", "28,29,30,32];")
arms = ""
for arm, seed in [(32,14),(33,15)]:
    arms += f"""            {arm} => if dense_triples(text) {{
                encode_adaptive_unified::<2,false,false,true,{seed}>(fe,vocab_data,inc,ak,text)
            }} else {{ encode_adaptive_unified::<1,false,false,true,{seed}>(fe,vocab_data,inc,ak,text) }},
"""
s = once(s, "            29 => super::encode", arms + "            29 => super::encode")
s = once(s, "                if arm_idx == 31", """                if arm_idx == 33 {println!("DAG_DOC,{suite},{vocab},{name}");}
                if arm_idx == 31""")
ops.write_text(s)

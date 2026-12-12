"""Run after history/install.py. Leave arm 13 (Density-A1) intact."""
from pathlib import Path

kernel = Path("quotient_regime/kernel_fast.inc.rs")
src = kernel.read_text()
start = src.index("    pub fn research_bytes_fast(")
end = src.index("    /// Adaptive unconditional", start)
dual = src[start:end].replace("research_bytes_fast(", "a1_dual(")
dual = dual.replace("        &self,", "        &self,\n        records: &mut Vec<(u32,u32)>,", 1)
dual = dual.replace("        let len = b.len();", """        let len = b.len();
        records.clear();
        records.reserve(len);""")
for pos, node in [("1","id0"), ("2","id1"), ("p_idx","id")]:
    line = f"unsafe {{ *eager_ptr.add({pos}) = {node} }};"
    assert dual.count(line) == 1
    dual = dual.replace(line, line + f"""
            let record = &self.forest_data[{node}];
            records.push((record.skip_len as u32, record.repr_id.inner()));""")
begin = dual.index("            let fid = unsafe")
stop = dual.index("        }\n        out[start..]", begin)
dual = dual[:begin] + """            let (skip, id) = records[p - 1];
            out.push(id);
            p -= skip as usize;
""" + dual[stop:]

probe = """
    // Untimed only: mark positions, not forest node IDs, and check each back edge.
    pub fn a1_closure(&self, b: &[u8], out: &mut Vec<u32>, ws: &mut FastEagerScratch) {
        let offset = out.len();
        self.research_bytes_fast(b, out, ws);
        let n = b.len();
        let mut seen = vec![false; n + 1];
        let mut count = 0;
        let mut sizes = [0usize; 5];
        for (k, stride) in [n, 8, 4, 2, 1].into_iter().enumerate() {
            for mut p in (stride..=n).step_by(stride) {
                while p > 0 && !seen[p] {
                    seen[p] = true;
                    count += 1;
                    let skip = self.forest_data[ws.eager[p]].skip_len as usize;
                    assert!(skip > 0 && skip <= p);
                    p -= skip;
                }
            }
            sizes[k] = count;
        }
        assert_eq!(sizes[0], out.len() - offset);
        assert_eq!(sizes[4], n);
        println!("CLOSURE,{},{},{},{},{}", sizes[0], sizes[1], sizes[2], sizes[3], sizes[4]);
    }
"""
kernel.write_text(src[:end] + "    #[inline]\n" + dual + probe + src[end:])
ops = Path("quotient_regime/operators.inc.rs")
s = ops.read_text()
key = "if SEED==11 {"
assert s.count(key) == 4
s = s.replace(key, """if SEED==12 {inc.a1_dual(&mut records,b,&mut out,&mut fast_ws);}
                        else if SEED==13 {inc.a1_closure(b,&mut out,&mut fast_ws);}
                        else if SEED==11 {""")
s = s.replace('"official_flat",', '"official_flat", "a1_dual", "a1_closure",')
s = s.replace('28,29];', '28,29,30];')
assert '28,29,30];' in s
arms = ""
for arm, seed in [(30,12),(31,13)]:
    arms += f"""            {arm} => if dense_triples(text) {{
                encode_adaptive_unified::<2,false,false,true,{seed}>(fe,vocab_data,inc,ak,text)
            }} else {{ encode_adaptive_unified::<1,false,false,true,{seed}>(fe,vocab_data,inc,ak,text) }},
"""
s = s.replace("            29 => super::encode", arms + "            29 => super::encode")
s = s.replace("                let got = run_arm(arm_idx,", """                if arm_idx == 31 {println!("CLOSURE_DOC,{suite},{vocab},{name}");}
                let got = run_arm(arm_idx,""")
assert s.count("CLOSURE_DOC") == 1
ops.write_text(s)

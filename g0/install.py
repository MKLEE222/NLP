from pathlib import Path
p=Path('quotient_regime/operators.inc.rs')
s=p.read_text()
s=s.replace('let mut fast_ws = FastEagerScratch::default();','let mut fast_ws = FastEagerScratch::default();')
i=s.index('let mut fast_ws =',s.index('fn encode_adaptive_unified'))
s=s[:i]+'''let mut official = if SEED==9 { Some(inc.tokenization()) } else { None };
        '''+s[i:]
assert s.count('if SEED==0 {solve_eager_choice')==4
s=s.replace('if SEED==0 {solve_eager_choice','''if SEED==9 {
                            let state=official.as_mut().unwrap();
                            state.reset(); state.reserve(b.len());
                            for &ch in b { state.feed(inc.find_by_byte_unchecked(ch)); }
                            let offset=out.len();
                            out.extend(state.current_token_chain().token_ids().map(|t|t.inner()));
                            out[offset..].reverse();
                        } else if SEED==0 {solve_eager_choice''')
i=s.index('    fn run_arm(')
s=s[:i]+'''    fn public_tokenize(g:&Tokenizer, inc:&IncBpeTokenizer, text:&str)->Vec<u32>{
        let mut out=Vec::with_capacity(text.len()/4);
        for piece in g.split(text){
            let state=inc.tokenize(piece.bytes().map(|b|inc.find_by_byte_unchecked(b)));
            let off=out.len();
            out.extend(state.current_token_chain().token_ids().map(|t|t.inner()));
            out[off..].reverse();
        }
        out
    }
    #[inline(never)]
'''+s[i:]
s=s.replace('"density_split",','"density_split", "official_tokenize","official_reuse","official_matched","official_flat",')
s=s.replace('            13 => {','''            29 => super::encode(c,g,inc,text,15),
            26 => public_tokenize(g,inc,text),
            27 => super::paper_encode(c,g,inc,text),
            28 => if dense_triples(text) {
                encode_adaptive_unified::<2,false,false,true,9>(fe,vocab_data,inc,ak,text)
            } else { encode_adaptive_unified::<1,false,false,true,9>(fe,vocab_data,inc,ak,text) },
            13 => {''')
assert '"official_matched"' in s
s=s.replace('let mut order: Vec<usize> = (0..arm_names.len()).collect();','let mut order: Vec<usize> = vec![0,1,3,5,6,13,23,26,27,28,29];')
p.write_text(s)

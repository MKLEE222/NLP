from pathlib import Path
import sys
p=Path(sys.argv[1])/'probe/src/operators.inc.rs'
s=p.read_text()
def one(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
one('mod quotient_ops {','mod quotient_ops {\nmod certified {\n'+ '\n'.join(x for x in Path(__file__).with_name('split.rs').read_text().splitlines() if not x.startswith('//!'))+'\n}\n')
one('pub struct ArenaVocab {','pub struct ArenaVocab {\n split: certified::Split,')
one('                non_canon_count,','''                non_canon_count,
                split: {
                    let t=Instant::now();
                    let tab=certified::Split::build(c.encoder.keys().map(|k| &k[..]), |x| g.bpe.encode_via_backtracking(x.as_bytes()).to_vec());
                    println!("SPLIT_BUILD,{}",t.elapsed().as_nanos());
                    tab
                },''')
one('"root_dual", "trace_piece",','"root_dual", "trace_piece", "split_audit","detect","emit",')
one('vec![0,1,3,5,6,13,23,26,27,28,29,30,32];','vec![28,32,35,36];')
arms=''
for arm in [34,35,36]:
    seed=arm+10
    arms+=f'''            {arm} => if dense_triples(text) {{
                encode_adaptive_unified::<2,false,false,true,{seed}>(fe,vocab_data,inc,ak,text)
            }} else {{ encode_adaptive_unified::<1,false,false,true,{seed}>(fe,vocab_data,inc,ak,text) }},
'''
one('            29 => super::encode',arms+'            29 => super::encode')
one('if arm_idx == 33','if arm_idx == 34 {println!("SPLIT_DOC,{suite},{vocab},{name}");}\n                if arm_idx == 33')
assert s.count('if SEED==14 {')==4
s=s.replace('if SEED==14 {','''if SEED==44 || SEED==45 || SEED==46 {
    if SEED==45 { black_box(vocab.split.certified(piece)); }
    if SEED==44 {
        let mut tmp=Vec::new();
        let ok=vocab.split.try_emit(piece,&mut tmp);
        let pos=out.len();
        inc.root_dual::<true,false>(ak,&mut records,b,&mut out,&mut fast_ws);
        if ok {assert_eq!(tmp.as_slice(),&out[pos..]);}
        println!("HIT,{},{},{}",b.len(),(b.len()==6 && b[0]&240==224 && b[3]&240==224) as u8,ok as u8);
    } else if SEED!=46 || !vocab.split.try_emit(piece,&mut out) {
        inc.root_dual::<true,false>(ak,&mut records,b,&mut out,&mut fast_ws);
    }
} else if SEED==14 {''')
p.write_text(s)

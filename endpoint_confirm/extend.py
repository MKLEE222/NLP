
"""Add a matched frontend/kernel ablation to the original endpoint benchmark."""
from pathlib import Path
import sys

p=Path(sys.argv[1])
s=p.read_text()
a='const MODES: [&str; 13]'
assert s.count(a)==1
s=s.replace(a,'const MODES: [&str; 15]').replace('"half_flat"];','"half_flat","lean_split","lean_half"];')
a='        12 =>'
assert s.count(a)==1
s=s.replace(a,'''        13 => lean::<false>(c,g,p,text),
        14 => lean::<true>(c,g,p,text),
        12 =>''')
a='fn half_flat<const MODE: usize>'
s=s.replace(a,'''fn lean<const HALF:bool>(c:&CoreBPE,g:&Tokenizer,p:&IncBpeTokenizer,text:&str)->Vec<u32> {
    let mut out=Vec::with_capacity(text.len()/4);
    let mut scratch=mtc_inc_bpe::DemandScratch::default();
    let mut emit=|piece:&str| {
        let b=piece.as_bytes();
        if let Some(&id)=c.encoder.get(b){out.push(id);}
        else {p.research_bytes::<false,false>(b,&mut out,&mut scratch);}
    };
    if HALF {g.split_half(text).for_each(&mut emit);}
    else {g.split(text).for_each(&mut emit);}
    out
}
fn half_flat<const MODE: usize>''')
s=s.replace('vec![0,1,3,4,5,6,7,8,9,11,12]','vec![0,1,3,4,5,6,7,8,9,11,12,13,14]')
a='            let mut order: Vec<_> ='
s=s.replace(a,'''            let front_first=xor(&mut seed)%2;
            for mode in [front_first,1-front_first] {
                let now=Instant::now();
                for _ in 0..reps {
                    if mode==0 {g.split(black_box(&text)).for_each(|p|{black_box(p);});}
                    else {g.split_half(black_box(&text)).for_each(|p|{black_box(p);});}
                }
                println!("FRONT,{vocab},{name},{round},{mode},{}",now.elapsed().as_nanos()/reps as u128);
            }
            let mut order: Vec<_> =''')
p.write_text(s)

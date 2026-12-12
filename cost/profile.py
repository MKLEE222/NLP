from pathlib import Path
import sys
w=Path(sys.argv[1])
p=w/'source/mtc/src/inc_bpe.rs'
s=p.read_text()
i=s.index('pub fn root_dual<')
f=s[i:s.index('\n    }',i)+6].replace('root_dual<','meter_dual<').replace('ak:&AdaptiveKernel,','ak:&AdaptiveKernel, times:&mut [u128;8],')
f=f.replace('let len = b.len();','let mut clock=std::time::Instant::now(); let len = b.len();')
def tick(k):
 return f'{{let now=std::time::Instant::now();times[{k}]+=now.duration_since(clock).as_nanos();clock=now;}}\n'
f=f.replace('while i < len {',tick(3)+'while i < len {').replace('let n = &self.forest_data[longest];',tick(4)+'let n = &self.forest_data[longest];').replace('i += 1;', 'times[7]+=1;'+tick(5)+'i += 1;').replace('out[start..].reverse();','out[start..].reverse();'+tick(6))
p.write_text(s+'\nimpl IncBpeTokenizer {\n'+f+'\n}\n')
p=w/'probe/src/operators.inc.rs'
s=p.read_text()
start=s.index('    fn encode_adaptive_unified')
body=s[start:s.index('    fn encode_dense_a_bt',start)]
body=body[:body.rindex('    }')+5]
body=body.replace('fn encode_adaptive_unified','fn meter')
body=body.replace('let mut rest = text;',"""let mut times=[0u128;8];let mut counts=[0usize;4];
        let mut rest = text;""")
body=body.replace('let (piece, tail) = match FRONT_MODE','let mut clock=Instant::now(); counts[0]+=1;let (piece, tail) = match FRONT_MODE').replace('rest = tail;', 'rest = tail;'+tick(0))
body=body.replace('let slot_idx =',tick(1)+'counts[1]+=1;let slot_idx =')
body=body.replace('continue;',tick(2)+'counts[2]+=1;continue;')
needle='if SEED==14 {inc.root_dual::<true,false>(ak,&mut records,b,&mut out,&mut fast_ws);}'
assert body.count(needle)==4
for j in range(4):
 body=body.replace(needle,'if SEED==14 {'+tick(2 if j%2==0 else 1)+''' counts[3]+=1;
 inc.meter_dual::<true,false>(ak,&mut times,&mut records,b,&mut out,&mut fast_ws);
 clock=Instant::now();}''',1)
body=body.replace('match len {','let mut tail_index=1usize; match len {').replace('counts[3]+=1;', 'tail_index=2;counts[3]+=1;')
body=body.replace('        }\n        out\n','''            times[tail_index]+=clock.elapsed().as_nanos();
        }
        let mut clock=Instant::now();let mut z=0u128;
        for _ in 0..4096 {let now=Instant::now();z+=now.duration_since(clock).as_nanos();clock=now;}
        println!("METER,{:?},{:?},{}",counts,times,z/4096);
        out
''')
assert 'METER,' in body
s=s[:start]+body+'\n'+s[start:]
s=s.replace('let gold = c.encode_ordinary(&text);','''let gold = c.encode_ordinary(&text);
            println!("DOC,{name}");
            let metered=if dense_triples(&text){meter::<2,false,false,true,14>(&fe,&vocab_data,&inc,&ak,&text)}
            else {meter::<1,false,false,true,14>(&fe,&vocab_data,&inc,&ak,&text)};
            assert_eq!(metered,gold);''')
assert 'let metered=' in s
p.write_text(s)

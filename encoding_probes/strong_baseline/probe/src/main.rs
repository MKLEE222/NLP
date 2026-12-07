// Keep source methods in the same compilation unit so the probe can use
// the real dictionary, short/long kernel and regex without instrumenting
// each piece in the timed loop.
include!(concat!(env!("CARGO_MANIFEST_DIR"),"/../source/tiktoken/src/lib.rs"));

use base64::{Engine as _, engine::general_purpose::STANDARD};
use bpe_openai::Tokenizer;
use std::hint::black_box;
use std::path::{Path,PathBuf};
use std::time::Instant;

struct Cut(*mut std::ffi::c_void);

unsafe extern "C" {
    fn cut_create(path:*const std::ffi::c_char)->*mut std::ffi::c_void;
    fn cut_destroy(ptr:*mut std::ffi::c_void);
    fn cut_tokens(ptr:*mut std::ffi::c_void, bytes:*const u8, n:usize, count:*mut usize)->*const u32;
}
impl Cut {
    fn open(path:&Path)->Self{
        let p=std::ffi::CString::new(path.to_str().unwrap()).unwrap();
        let b=unsafe{cut_create(p.as_ptr())};assert!(!b.is_null());Self(b)
    }
    fn append_to(&self,p:&[u8],out:&mut Vec<u32>){
        let mut count=0;
        let ids=unsafe{cut_tokens(self.0,p.as_ptr(),p.len(),&mut count)};
        assert!(!ids.is_null()&&count>0);
        out.extend_from_slice(unsafe{std::slice::from_raw_parts(ids,count)});
    }
}
impl Drop for Cut { fn drop(&mut self){unsafe{cut_destroy(self.0)}} }

struct Doc { text:String, miss:Vec<Vec<u32>> }

fn core(path:&Path, pattern:&str)->CoreBPE{
    let ranks=std::fs::read_to_string(path).unwrap().lines().map(|s|{
        let (token,rank)=s.split_once(' ').unwrap();
        (STANDARD.decode(token).unwrap(),rank.parse::<u32>().unwrap())
    }).collect();
    CoreBPE::new_internal(ranks,HashMap::default(),pattern).unwrap()
}
fn split<'a>(c:&CoreBPE,g:&'a Tokenizer,t:&'a str,fast:bool)->impl Iterator<Item=&'a str>{
    // c's regex borrow lives as long as the iterator, not the returned slices.
    either_iter(
        fast,g.split(t),
        c._get_tl_regex().find_iter(t).map(|m|m.unwrap().as_str())
    )
}
fn either_iter<T>(b:bool,l:impl Iterator<Item=T>,r:impl Iterator<Item=T>)->impl Iterator<Item=T>{
    enum Either<A,B>{A(A),B(B)}
    impl<T,A:Iterator<Item=T>,B:Iterator<Item=T>> Iterator for Either<A,B>{
        type Item=T;
        fn next(&mut self)->Option<T>{match self{Self::A(a)=>a.next(),Self::B(b)=>b.next()}}
    }
    if b{Either::A(l)}else{Either::B(r)}
}
fn cross(c:&CoreBPE,g:&Tokenizer,cut:&Cut,d:&Doc,mode:u8)->Vec<u32>{
    match mode{
        0=>c.encode_ordinary(&d.text),
        1=>g.encode(&d.text),
        _=>{
            let mut out=Vec::new();
            let mut idx=0;
            for p in split(c,g,&d.text,matches!(mode,4|5|7|9)){
                let b=p.as_bytes();
                if let Some(&x)=c.encoder.get(b){out.push(x);continue}
                match mode{
                    2|4=>out.extend(&byte_pair_encode(b,&c.encoder)),
                    3|5=>out.extend(g.bpe.encode_via_backtracking(b)),
                    6|7=>{out.extend(d.miss[idx].iter().copied());idx+=1;},
                    8|9=>cut.append_to(b,&mut out),
                    _=>unreachable!()
                }
            }
            out
        }
    }
}
fn load(path:PathBuf)->Vec<Doc>{
    let t=std::fs::read_to_string(path).unwrap();
    let lines: Vec<_>=t.lines().collect();
    assert_eq!(lines.len(),1012);
    lines.chunks(32).map(|b|Doc{text:b.join("\n")+"\n",miss:Vec::new()}).collect()
}

fn raw_bins(c:&CoreBPE,g:&Tokenizer,cut:&Cut,docs:&[Doc],vocab:&str,lang:&str,mut rng:u64){
    let mut bins:[Vec<&str>;6]=std::array::from_fn(|_|Vec::new());
    for d in docs{
        for m in c._get_tl_regex().find_iter(&d.text){
            let s=m.unwrap().as_str();
            if c.encoder.contains_key(s.as_bytes()){continue}
            let index=match s.len(){0..=7=>0,8..=15=>1,16..=31=>2,32..=63=>3,64..=99=>4,_=>5};
            bins[index].push(s);
        }
    }
    for (bin,pieces) in bins.iter().enumerate(){
        let bytes=pieces.iter().map(|p|p.len()).sum::<usize>();
        if pieces.len()<25{continue}
        let mut result=Vec::new();
        for p in pieces {
            let b=p.as_bytes();
            let a=byte_pair_encode(b,&c.encoder);
            assert_eq!(a,g.bpe.encode_via_backtracking(b));
            result.clear();cut.append_to(b,&mut result);assert_eq!(a,result);
        }
        let reps=(160000/bytes).clamp(3,500);
        for round in 0..9{
            let mut modes=[0,1,2];
            for i in (1..=2).rev(){rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;modes.swap(i,rng as usize%(i+1));}
            for mode in modes{
                let start=Instant::now();
                let mut ck=0u64;
                for rep in 0..reps{
                    for p in pieces{
                        let b=black_box(p.as_bytes());
                        // All three output complete IDs; keep the ABI copy in mode 2.
                        match mode {
                            0=>result=byte_pair_encode(b,&c.encoder),
                            1=>result=g.bpe.encode_via_backtracking(b),
                            2=>{result.clear();cut.append_to(b,&mut result);},
                            _=>unreachable!()
                        }
                        ck=ck.wrapping_add(*black_box(&result[rep%result.len()]) as u64).wrapping_add(result.len() as u64);
                    }
                }
                let ns=start.elapsed().as_secs_f64()*1e9/(reps*pieces.len()) as f64;
                println!("{vocab},{lang},{bin},{},{bytes},{round},{mode},{ns:.6},{ck}",pieces.len());
            }
        }
    }
}

fn main(){
    let args:Vec<_>=std::env::args().collect();
    let bins_only=args.get(4).is_some_and(|x|x=="bins");
    let vocab=&args[1];
    let root=Path::new(&args[2]);
    let mut rng=args[3].parse::<u64>().unwrap();
    let pattern=std::fs::read_to_string(root.join(format!("{vocab}.pattern"))).unwrap();
    let c=core(&root.join("ranks").join(vocab),&pattern);
    let g=if vocab=="cl100k_base"{bpe_openai::cl100k_base()}else{bpe_openai::o200k_base()};
    let cut=Cut::open(&root.join("ranks").join(format!("{vocab}.bin")));
    for lang in ["eng_Latn","zho_Hans","jpn_Jpan","arb_Arab"]{
        let mut docs=load(root.join("flores").join(lang));
        if bins_only{ raw_bins(&c,g,&cut,&docs,vocab,lang,rng);continue; }
        let mut nt=0;
        let mut pieces=0;
        let mut miss=0;
        let mut miss_bytes=0;
        let mut miss_long=0;
        let mut bytes=0;
        let mut fresh=HashSet::<Vec<u8>>::default();
        let mut miss_count=HashMap::<Vec<u8>, usize>::default();
        let mut split_diff_docs=0;
        let mut ids_diff=[0usize;10];
        for d in &mut docs{
            let r=c.encode_ordinary(&d.text);
            let tk=c._get_tl_regex().find_iter(&d.text).map(|m|m.unwrap().as_str()).collect::<Vec<_>>();
            let gs=g.split(&d.text).collect::<Vec<_>>();
            assert_eq!(tk.concat(),d.text);assert_eq!(gs.concat(),d.text);
            split_diff_docs+=(tk!=gs) as usize;
            nt+=r.len();bytes+=d.text.len();
            pieces+=tk.len();
            for p in tk{
                let b=p.as_bytes();
                if !c.encoder.contains_key(b){
                    miss+=1;
                    miss_bytes+=b.len();
                    miss_long+=(b.len()>=100) as usize;
                    fresh.insert(b.to_vec());
                    *miss_count.entry(b.to_vec()).or_default()+=1;
                    d.miss.push(byte_pair_encode(b,&c.encoder));
                }
            }
            for mode in 0..10{
                if mode==7&&split_diff_docs>0{continue} // its replay list follows the original split
                ids_diff[mode as usize]+=(cross(&c,g,&cut,d,mode)!=r) as usize;
            }
        }
        let mut counts=miss_count.values().copied().collect::<Vec<_>>();counts.sort_unstable_by(|a,b|b.cmp(a));
        let top=counts.iter().take(256).sum::<usize>();
        eprintln!("stats,{vocab},{lang},{},{bytes},{nt},{pieces},{miss},{miss_bytes},{miss_long},{},{top},{split_diff_docs},{ids_diff:?}",docs.len(),fresh.len());
        for round in 0..9{
            let mut arms=[0u8,1,2,3,4,5,6,7,8,9];
            for j in (1..arms.len()).rev(){
                rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;
                arms.swap(j,rng as usize%(j+1));
            }
            for mode in arms{
                if ids_diff[mode as usize]>0 || mode==7&&split_diff_docs>0 {continue}
                let t=Instant::now();let mut ck=0usize;
                for rep in 0..5{
                    for d in &docs{
                        let x=black_box(cross(&c,g,&cut,black_box(d),mode));
                        ck=ck.wrapping_add(x[rep%x.len()] as usize).wrapping_add(x.len());
                    }
                }
                let per=t.elapsed().as_secs_f64()*1e9/5.0/bytes as f64;
                println!("{vocab},{lang},{round},{mode},{per:.6},{ck}");
            }
        }
    }
}

// Fixed baseline revision: direct access keeps the stock frontend and BPE.
include!(concat!(env!("CARGO_MANIFEST_DIR"), "/../source/tiktoken/src/lib.rs"));

use base64::{Engine as _, engine::general_purpose::STANDARD};
use bpe_openai::Tokenizer;
use rustc_hash::{FxBuildHasher, FxHashMap};
use std::hash::BuildHasher;
use mtc_inc_bpe::{Dictionary, IncBpeTokenization, IncBpeTokenizer, NormalizedDict, Vocab};
use std::{hint::black_box, path::Path, time::Instant};

const MODES: [&str; 18] = ["tiktoken", "rust_gems", "direct", "memo_vec", "fused", "fused_span", "memo_span", "all_map", "flat_fused", "icml",
    "route_half", "route_one", "route_two", "route_non_ascii_12", "route_non_ascii_24", "icml_flat","byte_eager","byte_demand"];

fn core(path: &Path, pattern: &str) -> CoreBPE {
    let ranks = std::fs::read_to_string(path).unwrap().lines().map(|s| {
        let (token, rank) = s.split_once(' ').unwrap();
        (STANDARD.decode(token).unwrap(), rank.parse::<u32>().unwrap())
    }).collect();
    CoreBPE::new_internal(ranks, HashMap::default(), pattern).unwrap()
}

fn paper_model(c: &CoreBPE) -> IncBpeTokenizer {
    let mut tokens = vec![Vec::new(); c.encoder.len()];
    for (b, &id) in &c.encoder { tokens[id as usize].clone_from(b); }
    let mut rules = Vec::new();
    for (rank,b) in tokens.iter().enumerate() {
        for k in 1..b.len() {
            let (a,z) = b.split_at(k);
            if let (Some(&i),Some(&j)) = (c.encoder.get(a),c.encoder.get(z)) {
                if (i as usize) < rank && (j as usize) < rank { rules.push((i,j)); }
            }
        }
    }
    let vocab = Vocab::new(tokens).unwrap();
    let dict = Dictionary::new_from_id_pair(vocab,rules).unwrap();
    IncBpeTokenizer::new(NormalizedDict::new_in_bytes(dict).unwrap())
}

fn paper_encode(c: &CoreBPE, g: &Tokenizer, p: &IncBpeTokenizer, text: &str) -> Vec<u32> {
    let mut out = Vec::with_capacity(text.len()/4);
    let mut state = IncBpeTokenization::new(p);
    for piece in g.split(text) {
        let b = piece.as_bytes();
        if let Some(&x) = c.encoder.get(b) {
            out.push(x);
            continue;
        }
        state.reset();
        state.reserve(b.len());
        for &ch in b { state.feed(p.find_by_byte_unchecked(ch)); }
        let offset = out.len();
        out.extend(state.current_token_chain().token_ids().map(|t|t.inner()));
        out[offset..].reverse();
    }
    out
}

#[derive(Clone,Copy)]
struct Slot<'a>{ key: &'a [u8], start: usize, end: usize }

fn encode(c: &CoreBPE,g: &Tokenizer,p: &IncBpeTokenizer,text: &str, mode: usize) -> Vec<u32> {
    let mut stats = RouteStats::default();
    match mode {
        0 => c.encode_ordinary(text), 1 => g.encode(text),
        2 => encode_mode::<2>(c,g,text), 3 => encode_mode::<3>(c,g,text),
        4 => encode_mode::<4>(c,g,text), 5 => encode_mode::<5>(c,g,text),
        6 => encode_mode::<6>(c,g,text), 7 => encode_mode::<7>(c,g,text),
        8 => encode_mode::<8>(c,g,text), 9 => paper_encode(c,g,p,text),
        10 => encode_router::<10,false>(c,g,p,text,&mut stats),
        11 => encode_router::<11,false>(c,g,p,text,&mut stats),
        12 => encode_router::<12,false>(c,g,p,text,&mut stats),
        13 => encode_router::<13,false>(c,g,p,text,&mut stats),
        14 => encode_router::<14,false>(c,g,p,text,&mut stats),
        15 => encode_router::<15,false>(c,g,p,text,&mut stats),
        16 => demand_doc::<false,false>(c,g,p,text).0,
        17 => demand_doc::<true,false>(c,g,p,text).0,
        _ => unreachable!(),
    }
}

fn encode_mode<const MODE: usize>(c: &CoreBPE, g: &Tokenizer, text: &str) -> Vec<u32> {
    let mode = MODE;
    // Capacity policy is shared by all controlled arms.
    let mut out = Vec::with_capacity(text.len() / 4);
    let mut scratch = Vec::new();
    let mut memo_vec: FxHashMap<&[u8], Vec<u32>> = FxHashMap::default();
    let mut memo_span: FxHashMap<&[u8], (usize, usize)> = FxHashMap::default();
    if MODE == 7 || MODE == 8 {
        let active = text.len() >= 4096;
        let mut flat = if MODE == 8 && active {
            vec![Slot{key: &[], start: 0, end: 0}; 1024]
        } else { Vec::new() };
        for piece in g.split(text) {
            let b = piece.as_bytes();
            let can_cache = active && b.len() <= 32;
            let slot = if MODE == 8 && can_cache {
                let index = FxBuildHasher.hash_one(b) as usize & (flat.len()-1);
                let hit = flat[index];
                if hit.key == b {
                    out.extend_from_within(hit.start..hit.end);
                    continue;
                }
                Some(index)
            } else { None };
            if MODE == 7 && can_cache {
                if let Some(&(a,z)) = memo_span.get(b) {
                    out.extend_from_within(a..z);
                    continue;
                }
            }
            let start = out.len();
            if let Some(&x) = c.encoder.get(b) { out.push(x); }
            else { g.bpe.research_append_backtrack(b,&mut out,&mut scratch); }
            if let Some(i) = slot {
                flat[i] = Slot{key:b,start,end:out.len()};
            } else if MODE == 7 && can_cache && memo_span.len() < 4096 {
                memo_span.insert(b,(start,out.len()));
            }
        }
        return out;
    }
    for p in g.split(text) {
        let b = p.as_bytes();
        if let Some(&id) = c.encoder.get(b) {
            out.push(id);
            continue;
        }
        let eligible = b.len() >= 4;
        if mode == 3 && eligible {
            if let Some(ids) = memo_vec.get(b) {
                out.extend_from_slice(ids);
                continue;
            }
            let ids = g.bpe.encode_via_backtracking(b);
            out.extend_from_slice(&ids);
            if memo_vec.len() < 4096 { memo_vec.insert(b, ids); }
            continue;
        }
        let span = (mode == 5 || mode == 6) && eligible;
        if span {
            if let Some(&(start,end)) = memo_span.get(b) {
                out.extend_from_within(start..end);
                continue;
            }
        }
        let start = out.len();
        if mode == 4 || mode == 5 {
            g.bpe.research_append_backtrack(b, &mut out, &mut scratch);
        } else {
            out.extend(g.bpe.encode_via_backtracking(b));
        }
        if span && memo_span.len() < 4096 {
            memo_span.insert(b, (start,out.len()));
        }
    }
    out
}

include!("router.inc.rs");
include!("front.inc.rs");

fn xor(r: &mut u64) -> usize {
    *r ^= *r << 13;
    *r ^= *r >> 7;
    *r ^= *r << 17;
    *r as usize
}

fn verify(c: &CoreBPE, g: &Tokenizer, paper: &IncBpeTokenizer, vocab: &str) {
    let mut r = 233;
    let alphabet = ["a","A","é","\u{0301}","猫","亚洲","𠮷","あ","\u{200d}","🦀","🇯🇵","0","\r","\n"," ","\t","'s","/","ᾈ","\u{a0}"];
    let mut named = vec!["a猫亚洲AVx".to_owned(), " ".repeat(5500), "校".repeat(1200),
                         "ABc".repeat(6000), "".to_owned()];
    for _ in 0..1600 {
        let n = xor(&mut r)%75;
        let s = (0..n).map(|_| alphabet[xor(&mut r)%alphabet.len()]).collect::<String>();
        named.push(s);
    }
    let mut split_mismatches = 0;
    for text in &named {
        let gold = c.encode_ordinary(text);
        let stock = g.encode(text.as_str());
        if stock != gold {
            split_mismatches += 1;
            if split_mismatches <= 3 { eprintln!("REGEX_WITNESS,{vocab},{text:?},{gold:?},{stock:?}"); }
        }
        for mode in 2..MODES.len() {
            assert_eq!(encode(c,g,paper,text,mode), stock, "{vocab} mode {mode}: {text:?}");
        }
    }
    // Force a partial commit, then prove rollback never touches older IDs.
    let mut viable = vec![u32::MAX, u32::MAX-1];
    let b = &[b'a';257];
    assert!(g.bpe.encode_via_backtracking(b).len() > 1);
    let (ok, used) = g.bpe.research_append_budgeted(b,&mut viable,&mut Vec::new(),1);
    assert!(!ok && used == 1 && viable == [u32::MAX,u32::MAX-1]);
    assert!(g.bpe.research_append_budgeted(b,&mut viable,&mut Vec::new(),usize::MAX).0);
    assert_eq!(&viable[2..],g.bpe.encode_via_backtracking(b));
    println!("CHECK,{vocab},{},{split_mismatches}", named.len());
}

fn profile(c: &CoreBPE, g: &Tokenizer, text: &str, name: &str, vocab: &str) {
    let pieces: Vec<&[u8]> = g.split(text).map(|p|p.as_bytes()).collect();
    assert_eq!(pieces.iter().map(|b|b.len()).sum::<usize>(),text.len());
    let mut miss = vec![];
    let mut seen: FxHashMap<&[u8], usize> = FxHashMap::default();
    for &b in &pieces {
        if !c.encoder.contains_key(b) {
            *seen.entry(b).or_insert(0) += 1;
            miss.push(b);
        }
    }
    let largest = pieces.iter().map(|x|x.len()).max().unwrap_or(0);
    let long = miss.iter().filter(|b|b.len()>=256).count();
    let long_bytes = miss.iter().filter(|b|b.len()>=256).map(|b|b.len()).sum::<usize>();
    let repeated = seen.iter().filter(|(b,_)|b.len()>=4).map(|(_,n)|*n-1).sum::<usize>();
    let reps = (120_000 / text.len().max(1)).clamp(3,30);
    let mut measured = Vec::new();
    for _ in 0..5 {
        let start = Instant::now();
        for _ in 0..reps {
            for b in &miss { black_box(g.bpe.encode_via_backtracking(black_box(b))); }
        }
        measured.push(start.elapsed().as_nanos() as u64 / reps as u64);
    }
    measured.sort_unstable();
    let total = measured[2];
    let mut worst = 0;
    let mut worst_bytes = 0;
    for (b,_) in seen.iter().filter(|(b,_)|b.len()>=256) {
        let repeats = (80_000 / b.len()).clamp(3,100);
        let mut clock = [0u64;5];
        for x in &mut clock {
            let start = Instant::now();
            for _ in 0..repeats { black_box(g.bpe.encode_via_backtracking(black_box(b))); }
            *x = start.elapsed().as_nanos() as u64 / repeats as u64;
        }
        clock.sort_unstable();
        if clock[2] > worst { worst = clock[2]; worst_bytes=b.len(); }
    }
    println!("PROFILE,{vocab},{name},{},{},{},{largest},{long},{long_bytes},{repeated},{total},{worst},{worst_bytes}",
             text.len(),pieces.len(),miss.len());
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let vocab = &args[1];
    let root = Path::new(&args[2]);
    let dir = Path::new(&args[3]);
    let mut seed: u64 = args[4].parse().unwrap();
    let rounds: usize = args[5].parse().unwrap();
    assert!(seed > 0);
    let selected = if let Some(modes) = args.get(6) {
        modes.split(',').map(|name| MODES.iter().position(|s| *s == name)
            .unwrap_or_else(|| panic!("unknown mode: {name}"))).collect::<Vec<_>>()
    } else {
        (0..10).collect()
    };
    let mut unique = selected.clone();
    unique.sort_unstable();
    unique.dedup();
    assert!(!selected.is_empty() && unique.len() == selected.len());
    assert!((1..=9).contains(&rounds));
    let pat = std::fs::read_to_string(root.join(format!("{vocab}.pattern"))).unwrap();
    let c = core(&root.join("ranks").join(vocab), &pat);
    let g = if vocab == "cl100k_base" { bpe_openai::cl100k_base() } else { bpe_openai::o200k_base() };
    let paper = paper_model(&c);
    verify(&c,g,&paper,vocab);
    let mut files: Vec<_> = std::fs::read_dir(dir).unwrap().map(|x|x.unwrap().path()).collect();
    files.sort_unstable();
    use std::io::Write;
    for file in files {
        let name = file.file_name().unwrap().to_str().unwrap();
        let text = std::fs::read_to_string(&file).unwrap();
        let gold = c.encode_ordinary(&text);
        let stock = g.encode(text.as_str());
        if stock != gold {
            println!("DOC_MISMATCH,{vocab},{name},{},{}",gold.len(),stock.len());
        }
        if std::env::var_os("BPE_STREAM_TRIAL").is_some() {
            assert_eq!(stock,gold);
            stream_trial(g,&paper,&text,name,vocab,&gold,&mut seed);
            continue;
        }
        if std::env::var_os("BPE_BLOCK_AUDIT").is_some() {
            assert!(c.encoder.keys().all(|b| b.len() <= 256));
            for cache in [false,true] {assert_eq!(block_doc(&c,g,&paper,&text,name,vocab,cache),gold);}
            continue;
        }
        if std::env::var_os("BPE_AUDIT").is_some(){
            assert_eq!(stock,gold);
            for cache in [false,true] { assert_eq!(audit_doc(&c,g,&paper,&text,name,vocab,cache),gold); }
            continue;
        }
        for &mode in &selected {
            assert_eq!(encode(&c,g,&paper,&text,mode), stock, "{vocab} {name} {}",MODES[mode]);
            if (10..=14).contains(&mode) {
                let (ids,s) = traced_router(&c,g,&paper,&text,mode);
                assert_eq!(ids,stock);
                println!("ROUTE,{vocab},{name},{},{},{},{},{},{},{},{},{}", MODES[mode],
                    s.pieces,s.dictionary,s.hits,s.completed_backtracks,s.budget_fallbacks,
                    s.direct_icml,s.checks,s.fallback_bytes);
            }
        }
        if selected.contains(&17) {
            assert_eq!(stock,gold,"reference mismatch: {name}");
            let (ids,stats)=demand_doc::<true,true>(&c,g,&paper,&text);
            assert_eq!(ids,gold);
            println!("DEMAND,{vocab},{name},{}",stats.map(|v|v.to_string()).join(","));
        }
        if stock != gold {
            continue;
        }
        if args.get(6).is_none() { profile(&c,g,&text,name,vocab); }
        println!("DOC,{vocab},{name},{}",gold.len());
        let reps = (100_000 / text.len().max(1)).clamp(2,32);
        for round in 0..rounds {
            let mut order = selected.clone();
            for i in (1..order.len()).rev() { order.swap(i,xor(&mut seed)%(i+1)); }
            for mode in order {
                let now = Instant::now();
                for _ in 0..reps {
                    black_box(encode(&c,g,&paper,black_box(&text),mode));
                }
                let ns = now.elapsed().as_nanos() as u64 / reps as u64;
                println!("TIME,{vocab},{name},{round},{},{ns}",MODES[mode]);
            }
        }
        std::io::stdout().flush().unwrap();
    }
}

fn stream_trial(g:&Tokenizer,p:&IncBpeTokenizer,text:&str,name:&str,vocab:&str,gold:&[u32],seed:&mut u64) {
    fn replay<const DEFER:bool,const TRACE:bool>(
        g:&Tokenizer,p:&IncBpeTokenizer,text:&str,chunk:usize
    )->(Vec<u32>,Vec<usize>) {
        let mut state=p.eager();
        let mut ids=Vec::with_capacity(text.len()/4);
        let mut checkpoints=Vec::new();
        for piece in g.split(text) {
            state.reset();
            for batch in piece.as_bytes().chunks(chunk) {
                for &b in batch {
                    state.research_feed::<DEFER>(p.find_by_byte_unchecked(b));
                }
                if DEFER {state.research_cleanup();}
                ids.extend((&mut state).map(|t|t.token_id.inner()));
                if TRACE {checkpoints.push(ids.len());}
            }
            state.feed(mtc_inc_bpe::TokenId::MAX);
            ids.extend((&mut state).map(|t|t.token_id.inner()));
            if TRACE {checkpoints.push(ids.len());}
        }
        (ids,checkpoints)
    }
    for chunk in [1,8,32] {
        let legacy=replay::<false,true>(g,p,text,chunk);
        assert_eq!(legacy.0,gold);
        if replay::<true,true>(g,p,text,chunk)!=legacy {
            println!("STREAM_INVALID,{vocab},{name},{chunk}");
            continue;
        }
        let reps=(160_000/text.len().max(1)).clamp(8,60);
        for round in 0..7 {
            let first=xor(seed)%2;
            for arm in [first,1-first] {
                let start=Instant::now();
                for _ in 0..reps {
                    if arm==0 {black_box(replay::<false,false>(g,p,text,chunk));}
                    else {black_box(replay::<true,false>(g,p,text,chunk));}
                }
                println!("STREAM,{vocab},{name},{chunk},{round},{arm},{}",start.elapsed().as_nanos()/reps as u128);
            }
        }
    }
}

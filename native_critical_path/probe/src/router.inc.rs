// Shared ordinary pretokenization. No raw split restarts a regex.
#[derive(Default)]
struct RouteStats {
    pieces: usize, dictionary: usize, hits: usize, completed_backtracks: usize,
    budget_fallbacks: usize, direct_icml: usize, checks: usize, fallback_bytes: usize,
}

fn append_paper(
    p: &IncBpeTokenizer, state: &mut IncBpeTokenization<&IncBpeTokenizer>,
    b: &[u8], out: &mut Vec<u32>,
) {
    state.reset();
    state.reserve(b.len());
    for &ch in b { state.feed(p.find_by_byte_unchecked(ch)); }
    let offset = out.len();
    out.extend(state.current_token_chain().token_ids().map(|t|t.inner()));
    out[offset..].reverse();
}

fn encode_router<const MODE: usize, const TRACE: bool>(
    c: &CoreBPE, g: &Tokenizer, p: &IncBpeTokenizer, text: &str, stats: &mut RouteStats,
) -> Vec<u32> {
    let active = text.len() >= 4096;
    let mut flat = if active {
        vec![Slot{key: &[], start: 0, end: 0}; 1024]
    } else { Vec::new() };
    let mut out = Vec::with_capacity(text.len()/4);
    let mut scratch = Vec::new();
    let mut paper = IncBpeTokenization::new(p);
    for piece in g.split(text) {
        let b = piece.as_bytes();
        if TRACE { stats.pieces += 1; }
        let slot = if active && b.len() <= 32 {
            let i = FxBuildHasher.hash_one(b) as usize & (flat.len()-1);
            let hit = flat[i];
            if hit.key == b {
                if TRACE { stats.hits += 1; }
                out.extend_from_within(hit.start..hit.end);
                continue;
            }
            Some(i)
        } else { None };
        let start = out.len();
        if let Some(&x) = c.encoder.get(b) {
            out.push(x);
            if TRACE { stats.dictionary += 1; }
        } else if MODE == 15 {
            append_paper(p,&mut paper,b,&mut out);
        } else if MODE == 13 || MODE == 14 {
            let minimum = if MODE == 13 { 12 } else { 24 };
            if b.len() >= minimum && b.iter().take(8).any(|ch| !ch.is_ascii()) {
                if TRACE { stats.direct_icml += 1; }
                append_paper(p,&mut paper,b,&mut out);
            } else {
                if TRACE { stats.completed_backtracks += 1; }
                g.bpe.research_append_backtrack(b,&mut out,&mut scratch);
            }
        } else {
            let budget = match MODE {
                10 => b.len().div_ceil(2),
                11 => b.len(),
                12 => 2 * b.len(),
                _ => unreachable!(),
            };
            let (ok, used) = g.bpe.research_append_budgeted(b,&mut out,&mut scratch,budget);
            if TRACE { stats.checks += used; }
            if !ok {
                debug_assert_eq!(out.len(),start);
                if TRACE { stats.budget_fallbacks += 1; stats.fallback_bytes += b.len(); }
                append_paper(p,&mut paper,b,&mut out);
            } else if TRACE { stats.completed_backtracks += 1; }
        }
        if let Some(i) = slot {
            flat[i] = Slot{key:b,start,end:out.len()};
        }
    }
    out
}

fn traced_router(
    c: &CoreBPE,g: &Tokenizer,p: &IncBpeTokenizer,text: &str,mode: usize,
) -> (Vec<u32>, RouteStats) {
    let mut s = RouteStats::default();
    let ids = match mode {
        10 => encode_router::<10,true>(c,g,p,text,&mut s),
        11 => encode_router::<11,true>(c,g,p,text,&mut s),
        12 => encode_router::<12,true>(c,g,p,text,&mut s),
        13 => encode_router::<13,true>(c,g,p,text,&mut s),
        14 => encode_router::<14,true>(c,g,p,text,&mut s),
        _ => unreachable!(),
    };
    (ids,s)
}

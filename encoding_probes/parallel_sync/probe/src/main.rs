// Native evaluation of Full-Tokenizer Local Synchronization (Psi_full: Tier 0 + Tier 1 + Regex Reset)
// for multi-threaded single-document exact BPE encoding and stateless Content-Defined Chunking (CDC).
include!(concat!(env!("CARGO_MANIFEST_DIR"), "/../source/tiktoken/src/lib.rs"));

use base64::{Engine as _, engine::general_purpose::STANDARD};
use bpe_openai::Tokenizer;
use rustc_hash::FxHashMap;
use std::hint::black_box;
use std::path::Path;
use std::time::Instant;

const H_MAX: usize = 16;

struct FlatSyncIndex {
    has_factor2: [u64; 1024], // 8,192-byte L1-resident 2-byte factor bitmap
    fwd_edge_start: Vec<u32>,
    fwd_edge_byte: Vec<u8>,
    fwd_edge_child: Vec<u32>,
    fwd_is_tok: Vec<u8>,
    rev_edge_start: Vec<u32>,
    rev_edge_byte: Vec<u8>,
    rev_edge_child: Vec<u32>,
    rev_fwd_node: Vec<i32>,
    rev_overflow: Vec<u8>,
    gear: [u64; 256],
}

#[inline(always)]
fn is_ascii_alpha(b: u8) -> bool {
    b.is_ascii_alphabetic()
}

#[inline(always)]
fn is_safe_cjk_lo_3byte(data: &[u8], pos: usize) -> bool {
    if pos + 3 > data.len() {
        return false;
    }
    let b0 = data[pos];
    let b1 = data[pos + 1];
    let b2 = data[pos + 2];
    if !(0x80..=0xBF).contains(&b1) || !(0x80..=0xBF).contains(&b2) {
        return false;
    }
    if !(0xE3..=0xE9).contains(&b0) {
        return false;
    }
    let cp = (((b0 & 0x0F) as u32) << 12) | (((b1 & 0x3F) as u32) << 6) | ((b2 & 0x3F) as u32);
    (0x4E00..=0x9FFF).contains(&cp)
        || (0x3041..=0x3096).contains(&cp)
        || (0x30A1..=0x30FA).contains(&cp)
}

#[inline(always)]
fn step_csr(
    edge_start: &[u32],
    edge_byte: &[u8],
    edge_child: &[u32],
    node: u32,
    b: u8,
) -> Option<u32> {
    let s = edge_start[node as usize] as usize;
    let e = edge_start[node as usize + 1] as usize;
    let bytes = &edge_byte[s..e];
    if e - s <= 8 {
        for i in 0..(e - s) {
            if bytes[i] == b {
                return Some(edge_child[s + i]);
            }
        }
        None
    } else {
        bytes.binary_search(&b).ok().map(|i| edge_child[s + i])
    }
}

enum CdcMode<'a> {
    Lookup(&'a FxHashMap<Vec<u8>, Vec<u32>>),
    Populate(&'a mut FxHashMap<Vec<u8>, Vec<u32>>),
}

impl FlatSyncIndex {
    fn build(ranks_list: &[(Vec<u8>, u32)]) -> Self {
        let mut has_factor2 = [0u64; 1024];

        let mut fwd_adj: Vec<Vec<(u8, u32)>> = vec![Vec::new()];
        let mut fwd_is_tok: Vec<u8> = vec![0];

        let mut rev_adj: Vec<Vec<(u8, u32)>> = vec![Vec::new()];
        let mut rev_fwd_node: Vec<i32> = vec![-1];
        let mut rev_overflow: Vec<u8> = vec![0];

        for (b, _rank) in ranks_list {
            let lb = b.len();
            if lb >= 2 {
                for i in 0..(lb - 1) {
                    let idx = ((b[i] as usize) << 8) | (b[i + 1] as usize);
                    has_factor2[idx >> 6] |= 1u64 << (idx & 63);
                }
            }

            // Insert into forward trie and record prefix nodes
            let mut fnodes = vec![0u32; lb];
            let mut fcur = 0u32;
            for (i, &byte) in b.iter().enumerate() {
                let next_node = if let Some(&(_, ch)) =
                    fwd_adj[fcur as usize].iter().find(|&&(eb, _)| eb == byte)
                {
                    ch
                } else {
                    let id = fwd_adj.len() as u32;
                    fwd_adj.push(Vec::new());
                    fwd_is_tok.push(0);
                    fwd_adj[fcur as usize].push((byte, id));
                    id
                };
                fcur = next_node;
                if i + 1 < lb {
                    fnodes[i + 1] = fcur;
                }
            }
            fwd_is_tok[fcur as usize] = 1;

            // Insert proper prefixes into reversed trie up to H_MAX
            if lb >= 2 {
                for k in 1..lb {
                    let mut rcur = 0u32;
                    let limit = k.min(H_MAX);
                    for d in 1..=limit {
                        let byte = b[k - d];
                        let next_r = if let Some(&(_, ch)) =
                            rev_adj[rcur as usize].iter().find(|&&(eb, _)| eb == byte)
                        {
                            ch
                        } else {
                            let id = rev_adj.len() as u32;
                            rev_adj.push(Vec::new());
                            rev_fwd_node.push(-1);
                            rev_overflow.push(0);
                            rev_adj[rcur as usize].push((byte, id));
                            id
                        };
                        rcur = next_r;
                    }
                    if k <= H_MAX {
                        rev_fwd_node[rcur as usize] = fnodes[k] as i32;
                    } else {
                        rev_overflow[rcur as usize] = 1;
                    }
                }
            }
        }

        fn flatten(mut adj: Vec<Vec<(u8, u32)>>) -> (Vec<u32>, Vec<u8>, Vec<u32>) {
            let mut start = Vec::with_capacity(adj.len() + 1);
            let total: usize = adj.iter().map(|v| v.len()).sum();
            let mut bytes = Vec::with_capacity(total);
            let mut child = Vec::with_capacity(total);
            let mut cur = 0u32;
            for v in &mut adj {
                start.push(cur);
                v.sort_unstable_by_key(|&(b, _)| b);
                for &(b, ch) in v.iter() {
                    bytes.push(b);
                    child.push(ch);
                }
                cur += v.len() as u32;
            }
            start.push(cur);
            (start, bytes, child)
        }

        let (fwd_edge_start, fwd_edge_byte, fwd_edge_child) = flatten(fwd_adj);
        let (rev_edge_start, rev_edge_byte, rev_edge_child) = flatten(rev_adj);

        // Deterministic 64-bit Gear table
        let mut gear = [0u64; 256];
        let mut s = 0x9E37_79B9_7F4A_7C15u64;
        for g in &mut gear {
            s = s.wrapping_add(0x9E37_79B9_7F4A_7C15);
            let mut z = s;
            z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
            z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
            *g = z ^ (z >> 31);
        }

        Self {
            has_factor2,
            fwd_edge_start,
            fwd_edge_byte,
            fwd_edge_child,
            fwd_is_tok,
            rev_edge_start,
            rev_edge_byte,
            rev_edge_child,
            rev_fwd_node,
            rev_overflow,
            gear,
        }
    }

    #[inline(always)]
    fn has_pair(&self, b0: u8, b1: u8) -> bool {
        let idx = ((b0 as usize) << 8) | (b1 as usize);
        ((self.has_factor2[idx >> 6] >> (idx & 63)) & 1) != 0
    }

    /// Strict context-free Tier 0 + Tier 1 check on a local window `win` at interior offset `c`
    /// (`is_bos = false`, `is_eos = false`).
    #[inline]
    fn test_cut_tier01_window(&self, win: &[u8], c: usize) -> bool {
        let n = win.len();
        if c == 0 || c >= n {
            return false;
        }
        // Tier 0: 1 memory load in L1-resident 8-KB bitmap
        if !self.has_pair(win[c - 1], win[c]) {
            return true;
        }

        // Tier 1: walk reversed proper-prefix trie leftward from c - 1
        let mut rnode = 0u32;
        let mut cands = [0u32; H_MAX];
        let mut n_cands = 0usize;
        let max_d = c.min(H_MAX);
        let mut terminated_left = false;

        for d in 1..=max_d {
            let byte = win[c - d];
            if let Some(nxt) = step_csr(
                &self.rev_edge_start,
                &self.rev_edge_byte,
                &self.rev_edge_child,
                rnode,
                byte,
            ) {
                rnode = nxt;
                let fn_id = self.rev_fwd_node[rnode as usize];
                if fn_id >= 0 {
                    cands[n_cands] = fn_id as u32;
                    n_cands += 1;
                }
                if d == H_MAX && self.rev_overflow[rnode as usize] != 0 {
                    return false;
                }
            } else {
                terminated_left = true;
                break;
            }
        }

        if !terminated_left && c < H_MAX {
            return false;
        }

        for &fstart in &cands[..n_cands] {
            let mut cur = fstart;
            let mut terminated_right = false;
            for &rbyte in &win[c..n] {
                if let Some(nxt) = step_csr(
                    &self.fwd_edge_start,
                    &self.fwd_edge_byte,
                    &self.fwd_edge_child,
                    cur,
                    rbyte,
                ) {
                    cur = nxt;
                    if self.fwd_is_tok[cur as usize] != 0 {
                        return false;
                    }
                } else {
                    terminated_right = true;
                    break;
                }
            }
            if !terminated_right {
                return false;
            }
        }
        true
    }

    #[inline]
    fn test_psi_full(&self, data: &[u8], c: usize, enable_rule_b: bool) -> bool {
        let n = data.len();
        if c == 0 || c >= n {
            return false;
        }
        let lb = data[c - 1];
        let rb = data[c];

        // Rule A1: [A-Za-z] | ' ' [A-Za-z]
        if rb == b' ' && is_ascii_alpha(lb) && c + 1 < n && is_ascii_alpha(data[c + 1]) {
            return true;
        }
        // Rule A2: '\n' | ([A-Za-z] or Safe_CJK_Lo)
        if lb == b'\n' && (is_ascii_alpha(rb) || is_safe_cjk_lo_3byte(data, c)) {
            return true;
        }
        // Rule B: Intra-piece CJK (\p{Lo} | \p{Lo}) + Tier 0/1 Universal Raw-BPE Cut
        if enable_rule_b
            && c >= 3
            && is_safe_cjk_lo_3byte(data, c)
            && is_safe_cjk_lo_3byte(data, c - 3)
        {
            let lo = c.saturating_sub(H_MAX);
            let hi = (c + H_MAX).min(n);
            if self.test_cut_tier01_window(&data[lo..hi], c - lo) {
                return true;
            }
        }
        false
    }

    fn parallel_encode(
        &self,
        g: &Tokenizer,
        text: &str,
        n_threads: usize,
        enable_rule_b: bool,
    ) -> Vec<u32> {
        let data = text.as_bytes();
        let n = data.len();
        if n < 4096 || n_threads <= 1 {
            // For 1-thread control (`psi_sync_1t`), still split into ~16 KB chunks to measure pure
            // synchronization + boundary overhead on 1 thread!
            if n_threads == 0 {
                return g.encode(text);
            }
        }

        let target_chunks = if n_threads <= 1 {
            (n / 16384).max(1)
        } else {
            (n_threads * 4).max(n_threads)
        };
        let step = (n / target_chunks).max(512);
        let search_win = 256usize;

        let mut cuts = Vec::with_capacity(target_chunks + 2);
        cuts.push(0usize);
        let mut pos = step;
        while pos < n {
            let hi = (pos + search_win).min(n - 1);
            let mut found = None;
            for c in pos..=hi {
                if self.test_psi_full(data, c, enable_rule_b) {
                    found = Some(c);
                    break;
                }
            }
            if let Some(c) = found {
                cuts.push(c);
                pos = c + step;
            } else {
                pos += step;
            }
        }
        cuts.push(n);

        let n_slices = cuts.len() - 1;
        if n_slices == 1 {
            return g.encode(text);
        }

        if n_threads <= 1 {
            let mut out = Vec::with_capacity(n / 3);
            for i in 0..n_slices {
                let s = &text[cuts[i]..cuts[i + 1]];
                out.extend(g.encode(s));
            }
            return out;
        }

        // Parallel execution across `n_threads` worker threads using std::thread::scope
        let mut results: Vec<Vec<u32>> = (0..n_slices).map(|_| Vec::new()).collect();
        let workers = n_threads.min(n_slices);
        let per_worker = n_slices.div_ceil(workers);

        std::thread::scope(|scope| {
            let mut rem_slices = results.as_mut_slice();
            let mut start_idx = 0usize;
            while !rem_slices.is_empty() {
                let take = per_worker.min(rem_slices.len());
                let (mine, rest) = rem_slices.split_at_mut(take);
                rem_slices = rest;
                let my_start = start_idx;
                start_idx += take;
                let cuts_ref = &cuts;
                scope.spawn(move || {
                    for (local_i, slot) in mine.iter_mut().enumerate() {
                        let idx = my_start + local_i;
                        let s = &text[cuts_ref[idx]..cuts_ref[idx + 1]];
                        *slot = g.encode(s);
                    }
                });
            }
        });

        let total_ids: usize = results.iter().map(|v| v.len()).sum();
        let mut out = Vec::with_capacity(total_ids);
        for v in results {
            out.extend_from_slice(&v);
        }
        out
    }

    /// Stateless Content-Defined Exact Tokenizer Chunking (Exact Tokenizer-CDC).
    /// Returns a fresh, complete, independently owned `Vec<u32>` of all document token IDs.
    fn cdc_encode(
        &self,
        g: &Tokenizer,
        text: &str,
        mode: CdcMode<'_>,
    ) -> (Vec<u32>, usize, usize) {
        let data = text.as_bytes();
        let n = data.len();
        let min_chunk = 256usize;
        let max_chunk = 2048usize;
        let mask = (1u64 << 8) - 1; // ~256B post-min average -> ~512B average chunks
        let halo = H_MAX;

        let mut cuts = Vec::with_capacity(n / 400 + 4);
        cuts.push(0usize);
        let mut prev_c = 0usize;
        let mut c = min_chunk;

        while c + halo < n {
            let dist = c - prev_c;
            let mut want = false;
            if dist >= max_chunk {
                want = true;
            } else if dist >= min_chunk {
                // Shift-invariant 16-byte local Gear rolling hash on data[c-16..c]
                let mut h = 0u64;
                for &b in &data[(c - 16)..c] {
                    h = (h << 1).wrapping_add(self.gear[b as usize]);
                }
                if ((h >> 32) & mask) == 0 {
                    want = true;
                }
            }
            if want && self.test_psi_full(&data[(c - halo)..(c + halo)], halo, true) {
                cuts.push(c);
                prev_c = c;
                c += min_chunk;
                continue;
            }
            c += 1;
        }
        cuts.push(n);

        let mut out = Vec::with_capacity(n / 3);
        let mut hit_bytes = 0usize;
        let mut hit_chunks = 0usize;

        match mode {
            CdcMode::Populate(pop_map) => {
                for w in cuts.windows(2) {
                    let raw = &data[w[0]..w[1]];
                    let ids = g.encode(&text[w[0]..w[1]]);
                    out.extend_from_slice(&ids);
                    pop_map.insert(raw.to_vec(), ids);
                }
            }
            CdcMode::Lookup(cache) => {
                for w in cuts.windows(2) {
                    let raw = &data[w[0]..w[1]];
                    if let Some(cached) = cache.get(raw) {
                        hit_bytes += raw.len();
                        hit_chunks += 1;
                        out.extend_from_slice(cached);
                    } else {
                        let ids = g.encode(&text[w[0]..w[1]]);
                        out.extend_from_slice(&ids);
                    }
                }
            }
        }
        (out, hit_bytes, hit_chunks)
    }
}

fn load_ranks(path: &Path) -> Vec<(Vec<u8>, u32)> {
    std::fs::read_to_string(path)
        .unwrap()
        .lines()
        .map(|s| {
            let (token, rank) = s.split_once(' ').unwrap();
            (
                STANDARD.decode(token).unwrap(),
                rank.parse::<u32>().unwrap(),
            )
        })
        .collect()
}

fn strip_to_unspaced_cjk(s: &str) -> String {
    s.chars()
        .filter(|&ch| {
            !ch.is_whitespace()
                && !ch.is_ascii_punctuation()
                && !"，。、；：！？「」『』（）《》〈〉【】—…·　".contains(ch)
        })
        .collect()
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let vocab = &args[1];
    let root = Path::new(&args[2]);
    let mut rng = args[3].parse::<u64>().unwrap();
    let mode_arg = args.get(4).map(|s| s.as_str()).unwrap_or("parallel");

    let pattern = std::fs::read_to_string(root.join(format!("{vocab}.pattern"))).unwrap();
    let ranks_vec = load_ranks(&root.join("ranks").join(vocab));
    let sync_idx = FlatSyncIndex::build(&ranks_vec);
    let ranks_map = ranks_vec.into_iter().collect();
    let c = CoreBPE::new_internal(ranks_map, HashMap::default(), &pattern).unwrap();
    let g = if vocab == "cl100k_base" {
        bpe_openai::cl100k_base()
    } else {
        bpe_openai::o200k_base()
    };

    let mut workloads: Vec<(String, String)> = Vec::new();
    for lang in ["eng_Latn", "zho_Hans", "jpn_Jpan", "arb_Arab"] {
        let raw = std::fs::read_to_string(root.join("flores").join(lang)).unwrap();
        assert_eq!(raw.lines().count(), 1012);
        // Repeat 4x to form realistic ~500 KB - 850 KB multi-core documents
        let big = raw.repeat(4);
        workloads.push((lang.to_string(), big));
        if lang == "zho_Hans" || lang == "jpn_Jpan" {
            let unspaced = strip_to_unspaced_cjk(&raw).repeat(2);
            workloads.push((format!("{lang}_unspaced"), unspaced));
        }
    }

    if mode_arg == "cdc" {
        // Build combined ~550 KB multilingual document (1012 lines each of eng, zho, jpn, arb)
        let mut mega = String::new();
        for lang in ["eng_Latn", "zho_Hans", "jpn_Jpan", "arb_Arab"] {
            mega.push_str(&std::fs::read_to_string(root.join("flores").join(lang)).unwrap());
            mega.push('\n');
        }
        let mut warm_cache: FxHashMap<Vec<u8>, Vec<u32>> = FxHashMap::default();
        let ref_warm = c.encode_ordinary(&mega);
        let (got_warm, _, _) =
            sync_idx.cdc_encode(g, &mega, CdcMode::Populate(&mut warm_cache));
        assert_eq!(got_warm, ref_warm, "CDC warm output mismatch!");

        // Construct 3 realistic incremental update scenarios
        let doc_prepend = format!(
            "System instruction v2.4: respond concisely with verified citations.\n{mega}"
        );
        // Find safe char boundary near midpoint for mid edit
        let mut mid = mega.len() / 2;
        while !mega.is_char_boundary(mid) {
            mid += 1;
        }
        let mut mid_end = (mid + 18).min(mega.len());
        while !mega.is_char_boundary(mid_end) {
            mid_end += 1;
        }
        let doc_mid = format!(
            "{}【新增局部修改内容：无状态重同步验证】{}",
            &mega[..mid],
            &mega[mid_end..]
        );

        let mut doc_five = String::with_capacity(mega.len() + 128);
        let mut last = 0usize;
        for k in 1..=5 {
            let mut pt = (mega.len() * k) / 6;
            while !mega.is_char_boundary(pt) {
                pt += 1;
            }
            doc_five.push_str(&mega[last..pt]);
            doc_five.push_str(" [EDIT_テスト] ");
            let mut nxt = (pt + 6).min(mega.len());
            while !mega.is_char_boundary(nxt) {
                nxt += 1;
            }
            last = nxt;
        }
        doc_five.push_str(&mega[last..]);

        let scenarios = [
            ("prepend_68B", doc_prepend),
            ("single_mid_edit", doc_mid),
            ("five_scattered_edits", doc_five),
        ];

        for (sname, sdoc) in &scenarios {
            let ref_ids = c.encode_ordinary(sdoc);
            assert_eq!(g.encode(sdoc), ref_ids);
            let (cdc_ids, hit_b, hit_c) =
                sync_idx.cdc_encode(g, sdoc, CdcMode::Lookup(&warm_cache));
            assert_eq!(cdc_ids, ref_ids, "CDC scenario {sname} ID mismatch!");
            eprintln!(
                "cdc_stats,{vocab},{sname},{},{},{hit_b},{hit_c}",
                sdoc.len(),
                ref_ids.len()
            );

            for round in 0..9 {
                let mut arms = [0u8, 1, 2];
                for j in (1..arms.len()).rev() {
                    rng ^= rng << 13;
                    rng ^= rng >> 7;
                    rng ^= rng << 17;
                    arms.swap(j, (rng as usize) % (j + 1));
                }
                for arm in arms {
                    let start = Instant::now();
                    let mut ck = 0usize;
                    let reps = 7usize;
                    for rep in 0..reps {
                        let out = match arm {
                            0 => c.encode_ordinary(black_box(sdoc)),
                            1 => g.encode(black_box(sdoc)),
                            2 => {
                                sync_idx
                                    .cdc_encode(g, black_box(sdoc), CdcMode::Lookup(&warm_cache))
                                    .0
                            }
                            _ => unreachable!(),
                        };
                        ck = ck
                            .wrapping_add(black_box(out[rep % out.len()]) as usize)
                            .wrapping_add(out.len());
                    }
                    let us_per_call = start.elapsed().as_secs_f64() * 1e6 / (reps as f64);
                    println!("{vocab},{sname},{round},{arm},{us_per_call:.3},{ck}");
                }
            }
        }
        return;
    }

    // Mode: "parallel"
    // Arms:
    //   0: stock tiktoken (1 thread)
    //   1: stock bpe-openai (1 thread)
    //   2: psi_sync_1t (1 thread, full Psi_full chunking overhead control)
    //   3: psi_sync_2t (2 threads, full Psi_full)
    //   4: psi_sync_4t (4 threads, full Psi_full)
    //   5: rule_a_only_4t (4 threads, inter-piece regex reset ONLY, Rule B disabled!)
    for (wname, doc) in &workloads {
        let ref_ids = c.encode_ordinary(doc);
        assert_eq!(g.encode(doc), ref_ids, "bpe-openai mismatch on {wname}");
        assert_eq!(
            sync_idx.parallel_encode(g, doc, 1, true),
            ref_ids,
            "psi_sync_1t mismatch on {wname}"
        );
        assert_eq!(
            sync_idx.parallel_encode(g, doc, 2, true),
            ref_ids,
            "psi_sync_2t mismatch on {wname}"
        );
        assert_eq!(
            sync_idx.parallel_encode(g, doc, 4, true),
            ref_ids,
            "psi_sync_4t mismatch on {wname}"
        );
        assert_eq!(
            sync_idx.parallel_encode(g, doc, 4, false),
            ref_ids,
            "rule_a_only_4t mismatch on {wname}"
        );

        eprintln!(
            "par_preflight_ok,{vocab},{wname},{},{}",
            doc.len(),
            ref_ids.len()
        );

        for round in 0..9 {
            let mut arms = [0u8, 1, 2, 3, 4, 5];
            for j in (1..arms.len()).rev() {
                rng ^= rng << 13;
                rng ^= rng >> 7;
                rng ^= rng << 17;
                arms.swap(j, (rng as usize) % (j + 1));
            }
            for arm in arms {
                let start = Instant::now();
                let mut ck = 0usize;
                let reps = 5usize;
                for rep in 0..reps {
                    let out = match arm {
                        0 => c.encode_ordinary(black_box(doc)),
                        1 => g.encode(black_box(doc)),
                        2 => sync_idx.parallel_encode(g, black_box(doc), 1, true),
                        3 => sync_idx.parallel_encode(g, black_box(doc), 2, true),
                        4 => sync_idx.parallel_encode(g, black_box(doc), 4, true),
                        5 => sync_idx.parallel_encode(g, black_box(doc), 4, false),
                        _ => unreachable!(),
                    };
                    ck = ck
                        .wrapping_add(black_box(out[rep % out.len()]) as usize)
                        .wrapping_add(out.len());
                }
                let ns_per_byte =
                    start.elapsed().as_secs_f64() * 1e9 / (reps as f64) / (doc.len() as f64);
                println!("{vocab},{wname},{round},{arm},{ns_per_byte:.6},{ck}");
            }
        }
    }
}

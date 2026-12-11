// Quotient automaton & strengthened same-source DenseA control appended to bpe-openai/src/lib.rs.

pub mod quotient_dfa {
    use regex_automata::{
        dfa::{dense, Automaton},
        meta::Regex,
        util::primitives::{PatternID, StateID},
        Anchored, Input,
    };
    use std::collections::HashMap;
    use std::sync::Mutex;
    use std::time::Instant;

    static LAST_PATTERNS: Mutex<Option<Vec<(String, bool)>>> = Mutex::new(None);

    pub fn record_patterns(patterns: &[(&str, bool)]) {
        let mut guard = LAST_PATTERNS.lock().unwrap();
        *guard = Some(
            patterns
                .iter()
                .map(|&(pat, flag)| (pat.to_owned(), flag))
                .collect(),
        );
    }

    pub struct DenseA {
        dfa: dense::DFA<Vec<u32>>,
        lookahead: Vec<bool>,
        pub table_bytes: usize,
    }

    impl DenseA {
        pub fn new(pats: &[&str], lookahead: &[bool]) -> Self {
            let dfa = dense::Builder::new().build_many(pats).unwrap();
            let table_bytes = dfa.memory_usage();
            Self {
                dfa,
                lookahead: lookahead.to_vec(),
                table_bytes,
            }
        }

        #[inline]
        pub fn raw(&self, text: &str) -> (usize, PatternID) {
            let bytes = text.as_bytes();
            let mut pos = 0;
            let mut accept = None;
            let mut q = self
                .dfa
                .start_state_forward(&Input::new(text).anchored(Anchored::Yes))
                .unwrap();
            while pos < bytes.len() {
                q = self.dfa.next_state(q, bytes[pos]);
                if self.dfa.is_match_state(q) {
                    accept = Some((pos, self.dfa.match_pattern(q, 0)));
                }
                if self.dfa.is_dead_state(q) {
                    return accept.unwrap();
                }
                debug_assert!(!self.dfa.is_quit_state(q));
                pos += 1;
            }
            q = self.dfa.next_eoi_state(q);
            if self.dfa.is_match_state(q) {
                accept = Some((pos, self.dfa.match_pattern(q, 0)));
            }
            accept.unwrap()
        }

        #[inline]
        pub fn raw_usize(&self, text: &str) -> (usize, usize) {
            let (end, pat) = self.raw(text);
            (end, pat.as_usize())
        }

        #[inline]
        pub fn next_piece<'a>(&self, text: &'a str) -> (&'a str, &'a str) {
            let (end, pat) = self.raw(text);
            let cut = if self.lookahead[pat.as_usize()] {
                end - text[..end].chars().next_back().unwrap().len_utf8()
            } else {
                end
            };
            text.split_at(cut)
        }
    }

    pub struct QuotientAutomaton {
        start_base: usize,
        stride: usize,
        shift: u32,
        trans: Vec<u32>,
        classes: [u8; 256],
        eoi_pat: Vec<u8>,
        lookahead: Vec<bool>,
        lower_loop_base: usize,
        lower_loop_pat: u32,
        pub raw_states: usize,
        pub live_states: usize,
        pub min_states: usize,
        pub num_classes: usize,
        pub table_bytes: usize,
        pub build_ns: u128,
    }

    impl QuotientAutomaton {
        pub fn new(pats: &[&str], lookahead: &[bool]) -> Self {
            assert!(pats.len() < 64);
            let t0 = Instant::now();
            let dfa = dense::Builder::new().build_many(pats).unwrap();
            let start = dfa
                .start_state_forward(&Input::new("").anchored(Anchored::Yes))
                .unwrap();
            for probe_s in ["a", "A", "0", " ", "\r\n", "\u{00e9}", "\u{732b}", "\u{1f980}", "\0"] {
                assert_eq!(
                    dfa.start_state_forward(&Input::new(probe_s).anchored(Anchored::Yes))
                        .unwrap(),
                    start,
                    "start state depends on input prefix {probe_s:?}"
                );
            }

            let mut raw_to_idx: HashMap<StateID, usize> = HashMap::new();
            let mut raw_states: Vec<StateID> = Vec::new();
            raw_to_idx.insert(start, 0);
            raw_states.push(start);
            let mut head = 0usize;
            while head < raw_states.len() {
                let q = raw_states[head];
                head += 1;
                for byte in 0u8..=255u8 {
                    let next = dfa.next_state(q, byte);
                    assert!(!dfa.is_quit_state(next), "unexpected quit state");
                    if !dfa.is_dead_state(next) && !raw_to_idx.contains_key(&next) {
                        let id = raw_states.len();
                        raw_to_idx.insert(next, id);
                        raw_states.push(next);
                    }
                }
            }

            let n_raw = raw_states.len();
            let mut m_in = vec![0u8; n_raw];
            let mut m_eoi = vec![0u8; n_raw];
            let mut raw_next = vec![usize::MAX; n_raw * 256];
            let mut rev_preds: Vec<Vec<usize>> = vec![Vec::new(); n_raw];
            for (u, &q) in raw_states.iter().enumerate() {
                if dfa.is_match_state(q) {
                    m_in[u] = (dfa.match_pattern(q, 0).as_usize() + 1) as u8;
                }
                let qe = dfa.next_eoi_state(q);
                assert!(!dfa.is_quit_state(qe));
                if dfa.is_match_state(qe) {
                    m_eoi[u] = (dfa.match_pattern(qe, 0).as_usize() + 1) as u8;
                }
                for byte in 0usize..256 {
                    let next = dfa.next_state(q, byte as u8);
                    if !dfa.is_dead_state(next) {
                        let v = raw_to_idx[&next];
                        raw_next[u * 256 + byte] = v;
                        rev_preds[v].push(u);
                    }
                }
            }
            assert_eq!(m_in[0], 0, "start state must not accept empty string");

            // Dead-sink modulo-delay pruning: a state is dead-equivalent (sink 0)
            // if neither m_eoi nor any reachable future state can match.
            let mut can_match_later = vec![false; n_raw];
            let mut queue = Vec::new();
            for u in 0..n_raw {
                let mut triggers = m_eoi[u] != 0;
                if !triggers {
                    for byte in 0..256 {
                        let v = raw_next[u * 256 + byte];
                        if v != usize::MAX && m_in[v] != 0 {
                            triggers = true;
                            break;
                        }
                    }
                }
                if triggers {
                    can_match_later[u] = true;
                    queue.push(u);
                }
            }
            let mut qhead = 0;
            while qhead < queue.len() {
                let v = queue[qhead];
                qhead += 1;
                for &u in &rev_preds[v] {
                    if !can_match_later[u] {
                        can_match_later[u] = true;
                        queue.push(u);
                    }
                }
            }
            assert!(can_match_later[0], "start state must reach at least one match");

            let mut live_states = Vec::with_capacity(n_raw);
            let mut raw_to_live = vec![usize::MAX; n_raw];
            for u in 0..n_raw {
                if can_match_later[u] {
                    raw_to_live[u] = live_states.len();
                    live_states.push(u);
                }
            }
            let n_live = live_states.len();
            assert_eq!(raw_to_live[0], 0);

            // Partition refinement (exact incoming-match Mealy equivalence over live states).
            let mut eoi_groups: HashMap<u8, u16> = HashMap::new();
            let mut block = vec![0u16; n_live];
            for (li, &u) in live_states.iter().enumerate() {
                let tag = m_eoi[u];
                let next_id = eoi_groups.len() as u16;
                let g = *eoi_groups.entry(tag).or_insert(next_id);
                block[li] = g;
            }
            let mut num_blocks = eoi_groups.len();
            let mut row_buf = vec![0u32; n_live * 256];
            loop {
                for (li, &u) in live_states.iter().enumerate() {
                    let dst = &mut row_buf[li * 256..(li + 1) * 256];
                    let src = &raw_next[u * 256..(u + 1) * 256];
                    for b in 0..256 {
                        let v = src[b];
                        if v == usize::MAX {
                            dst[b] = 0;
                        } else {
                            let pat = m_in[v] as u32;
                            let lv = raw_to_live[v];
                            let nblk = if lv == usize::MAX {
                                0u32
                            } else {
                                (block[lv] as u32) + 1
                            };
                            dst[b] = (pat << 24) | nblk;
                        }
                    }
                }

                let mut buckets = vec![Vec::new(); num_blocks];
                for (li, &blk) in block.iter().enumerate() {
                    buckets[blk as usize].push(li);
                }

                let mut new_block = vec![0u16; n_live];
                let mut new_num_blocks = 0usize;
                for bucket in buckets {
                    if bucket.len() == 1 {
                        new_block[bucket[0]] = new_num_blocks as u16;
                        new_num_blocks += 1;
                        continue;
                    }
                    let mut reps: Vec<usize> = Vec::new();
                    let mut by_hash: HashMap<u64, Vec<usize>> = HashMap::new();
                    for li in bucket {
                        let row = &row_buf[li * 256..(li + 1) * 256];
                        let mut h: u64 = 0xcbf29ce484222325;
                        for &word in row {
                            h ^= word as u64;
                            h = h.wrapping_mul(0x100000001b3);
                        }
                        let entry = by_hash.entry(h).or_default();
                        let mut found = None;
                        for &rep_slot in entry.iter() {
                            let rep_li = reps[rep_slot];
                            if row == &row_buf[rep_li * 256..(rep_li + 1) * 256] {
                                found = Some(rep_slot);
                                break;
                            }
                        }
                        let slot = match found {
                            Some(s) => s,
                            None => {
                                let s = reps.len();
                                reps.push(li);
                                entry.push(s);
                                s
                            }
                        };
                        new_block[li] = (new_num_blocks + slot) as u16;
                    }
                    new_num_blocks += reps.len();
                }

                block = new_block;
                if new_num_blocks == num_blocks {
                    break;
                }
                num_blocks = new_num_blocks;
            }

            // Reorder so minimized state 1 is start (0 is sink/dead).
            let start_blk = block[0];
            let blk_to_min = |blk: u16| -> usize {
                let swapped = if blk == start_blk {
                    0
                } else if blk == 0 {
                    start_blk
                } else {
                    blk
                };
                (swapped as usize) + 1
            };

            let mut rep_for_min = vec![usize::MAX; num_blocks + 1];
            let mut min_eoi = vec![0u8; num_blocks + 1];
            for (li, &blk) in block.iter().enumerate() {
                let qid = blk_to_min(blk);
                if rep_for_min[qid] == usize::MAX {
                    rep_for_min[qid] = live_states[li];
                    min_eoi[qid] = m_eoi[live_states[li]];
                }
            }

            // Build minimized 256-column table: (pat << 24) | next_min_id
            let mut min_edges = vec![0u32; (num_blocks + 1) * 256];
            for qid in 1..=num_blocks {
                let u = rep_for_min[qid];
                for b in 0..256 {
                    let v = raw_next[u * 256 + b];
                    if v != usize::MAX {
                        let pat = m_in[v] as u32;
                        let lv = raw_to_live[v];
                        let nqid = if lv == usize::MAX {
                            0
                        } else {
                            blk_to_min(block[lv])
                        };
                        min_edges[qid * 256 + b] = (pat << 24) | (nqid as u32);
                    }
                }
            }

            // Verify every live state's transitions preserve the exact quotient homomorphism.
            for (li, &u) in live_states.iter().enumerate() {
                let qid = blk_to_min(block[li]);
                assert_eq!(min_eoi[qid], m_eoi[u]);
                for b in 0..256 {
                    let v = raw_next[u * 256 + b];
                    let expected = if v == usize::MAX {
                        0
                    } else {
                        let pat = m_in[v] as u32;
                        let lv = raw_to_live[v];
                        let nqid = if lv == usize::MAX {
                            0
                        } else {
                            blk_to_min(block[lv])
                        };
                        (pat << 24) | (nqid as u32)
                    };
                    assert_eq!(min_edges[qid * 256 + b], expected);
                }
            }

            // Myhill-Nerode byte equivalence classes over minimized live states.
            let mut col_map: HashMap<Vec<u32>, u8> = HashMap::new();
            let mut unique_cols: Vec<Vec<u32>> = Vec::new();
            let mut classes = [0u8; 256];
            for b in 0..256 {
                let mut col = Vec::with_capacity(num_blocks);
                for qid in 1..=num_blocks {
                    col.push(min_edges[qid * 256 + b]);
                }
                let cls = match col_map.get(&col) {
                    Some(&id) => id,
                    None => {
                        assert!(unique_cols.len() < 256);
                        let id = unique_cols.len() as u8;
                        col_map.insert(col.clone(), id);
                        unique_cols.push(col);
                        id
                    }
                };
                classes[b] = cls;
            }

            let num_classes = unique_cols.len();
            let stride = num_classes.next_power_of_two();
            let shift = stride.trailing_zeros();
            let total_entries = (num_blocks + 1) * stride;
            assert!(total_entries < (1 << 24), "stride-multiplied state overflows 24 bits");

            let mut trans = vec![0u32; total_entries];
            for qid in 1..=num_blocks {
                for (cid, col) in unique_cols.iter().enumerate() {
                    let raw_word = col[qid - 1];
                    let pat = raw_word & 0xFF00_0000;
                    let nqid = (raw_word & 0x00FF_FFFF) as usize;
                    trans[qid * stride + cid] = pat | ((nqid * stride) as u32);
                }
            }

            // Detect unique lowercase ASCII a..=z self-looping live state for Q1_coast.
            let mut lower_loops = Vec::new();
            for qid in 1..=num_blocks {
                let q_base = qid * stride;
                let t_a = trans[q_base + classes[b'a' as usize] as usize];
                if (t_a & 0x00FF_FFFF) as usize == q_base {
                    if (b'b'..=b'z').all(|b| trans[q_base + classes[b as usize] as usize] == t_a) {
                        lower_loops.push((q_base, t_a >> 24));
                    }
                }
            }
            let (lower_loop_base, lower_loop_pat) = if lower_loops.len() == 1 {
                lower_loops[0]
            } else {
                (usize::MAX, 0)
            };

            let table_bytes = trans.len() * 4 + classes.len() + min_eoi.len();
            let build_ns = t0.elapsed().as_nanos();
            Self {
                start_base: stride,
                stride,
                shift,
                trans,
                classes,
                eoi_pat: min_eoi,
                lookahead: lookahead.to_vec(),
                lower_loop_base,
                lower_loop_pat,
                raw_states: n_raw,
                live_states: n_live,
                min_states: num_blocks,
                num_classes,
                table_bytes,
                build_ns,
            }
        }

        #[inline(always)]
        fn scan_raw<const COAST: bool>(&self, text: &str) -> (usize, usize) {
            let bytes = text.as_bytes();
            let len = bytes.len();
            let mut pos = 0usize;
            let mut accept_pos = 0usize;
            let mut accept_pat = 0u32;
            let mut q_base = self.start_base;
            let trans = self.trans.as_ptr();
            let classes = self.classes.as_ptr();
            while pos < len {
                if COAST && q_base == self.lower_loop_base {
                    while pos + 8 <= len {
                        let w = unsafe {
                            bytes
                                .as_ptr()
                                .add(pos)
                                .cast::<u64>()
                                .read_unaligned()
                                .to_le()
                        };
                        let w_lo = w & 0x7F7F_7F7F_7F7F_7F7F;
                        let bad = (w
                            | !(w_lo.wrapping_add(0x1F1F_1F1F_1F1F_1F1F))
                            | w_lo.wrapping_add(0x0505_0505_0505_0505))
                            & 0x8080_8080_8080_8080;
                        if bad != 0 {
                            break;
                        }
                        if self.lower_loop_pat != 0 {
                            accept_pos = pos + 7;
                            accept_pat = self.lower_loop_pat;
                        }
                        pos += 8;
                    }
                    if pos >= len {
                        break;
                    }
                }
                let b = unsafe { *bytes.get_unchecked(pos) };
                let cls = unsafe { *classes.add(b as usize) } as usize;
                let t = unsafe { *trans.add(q_base + cls) };
                let pat = t >> 24;
                if pat != 0 {
                    accept_pos = pos;
                    accept_pat = pat;
                }
                q_base = (t & 0x00FF_FFFF) as usize;
                if q_base == 0 {
                    break;
                }
                pos += 1;
            }
            if q_base != 0 {
                let eoi = unsafe { *self.eoi_pat.get_unchecked(q_base >> self.shift) } as u32;
                if eoi != 0 {
                    accept_pos = pos;
                    accept_pat = eoi;
                }
            }
            debug_assert!(accept_pat != 0);
            (accept_pos, (accept_pat - 1) as usize)
        }

        #[inline]
        pub fn raw_piece<const COAST: bool>(&self, text: &str) -> (usize, PatternID) {
            let (end, pat_idx) = self.scan_raw::<COAST>(text);
            (end, PatternID::new(pat_idx).unwrap())
        }

        #[inline]
        pub fn raw_usize<const COAST: bool>(&self, text: &str) -> (usize, usize) {
            self.scan_raw::<COAST>(text)
        }

        #[inline(always)]
        pub fn next_piece<'a, const COAST: bool>(&self, text: &'a str) -> (&'a str, &'a str) {
            let (accept_pos, pat_idx) = self.scan_raw::<COAST>(text);
            let bytes = text.as_bytes();
            let end = if unsafe { *self.lookahead.get_unchecked(pat_idx) } {
                let mut cut = accept_pos - 1;
                while (unsafe { *bytes.get_unchecked(cut) } & 0xC0) == 0x80 {
                    cut -= 1;
                }
                cut
            } else {
                accept_pos
            };
            text.split_at(end)
        }
    }

    /// State-ordered 16-bit Moore quotient automaton (zero byte-class indirection, zero masking)
    /// paired with machine-verified multi-byte UTF-8 attractor loops (L1-resident bitmasks).
    pub struct AdaptiveMoore16 {
        start_q: usize,
        max_sink_match_q: usize,
        max_live_match_q: usize,
        trans16: Vec<u16>,
        eoi_q: Vec<u16>,
        state_to_pat: Vec<u8>,
        lookahead: Vec<bool>,
        bmp_lo_mask: Box<[u64; 1024]>,
        utf2_lo_mask: [u64; 30],
        cjk3_q: usize,
        cjk3_match_q: usize,
        utf2_q: usize,
        utf2_match_q: usize,
        pub min_states: usize,
        pub table_bytes: usize,
        pub cjk3_triples_enabled: usize,
        pub utf2_pairs_enabled: usize,
        pub build_ns: u128,
    }

    impl AdaptiveMoore16 {
        pub fn new(pats: &[&str], lookahead: &[bool]) -> Self {
            assert!(pats.len() < 64);
            let t0 = Instant::now();
            let num_pats = pats.len();
            let dfa = dense::Builder::new().build_many(pats).unwrap();
            let start = dfa
                .start_state_forward(&Input::new("").anchored(Anchored::Yes))
                .unwrap();

            let mut raw_to_idx: HashMap<StateID, usize> = HashMap::new();
            let mut raw_states: Vec<StateID> = Vec::new();
            raw_to_idx.insert(start, 0);
            raw_states.push(start);
            let mut head = 0usize;
            while head < raw_states.len() {
                let q = raw_states[head];
                head += 1;
                for byte in 0u8..=255u8 {
                    let next = dfa.next_state(q, byte);
                    assert!(!dfa.is_quit_state(next));
                    if !dfa.is_dead_state(next) && !raw_to_idx.contains_key(&next) {
                        let id = raw_states.len();
                        raw_to_idx.insert(next, id);
                        raw_states.push(next);
                    }
                }
            }

            let n_raw = raw_states.len();
            let mut m_in = vec![0u8; n_raw];
            let mut m_eoi = vec![0u8; n_raw];
            let mut raw_next = vec![usize::MAX; n_raw * 256];
            let mut rev_preds: Vec<Vec<usize>> = vec![Vec::new(); n_raw];
            for (u, &q) in raw_states.iter().enumerate() {
                if dfa.is_match_state(q) {
                    m_in[u] = (dfa.match_pattern(q, 0).as_usize() + 1) as u8;
                }
                let qe = dfa.next_eoi_state(q);
                assert!(!dfa.is_quit_state(qe));
                if dfa.is_match_state(qe) {
                    m_eoi[u] = (dfa.match_pattern(qe, 0).as_usize() + 1) as u8;
                }
                for byte in 0usize..256 {
                    let next = dfa.next_state(q, byte as u8);
                    if !dfa.is_dead_state(next) {
                        let v = raw_to_idx[&next];
                        raw_next[u * 256 + byte] = v;
                        rev_preds[v].push(u);
                    }
                }
            }
            assert_eq!(m_in[0], 0);

            let mut can_match_later = vec![false; n_raw];
            let mut queue = Vec::new();
            for u in 0..n_raw {
                let mut triggers = m_eoi[u] != 0;
                if !triggers {
                    for byte in 0..256 {
                        let v = raw_next[u * 256 + byte];
                        if v != usize::MAX && m_in[v] != 0 {
                            triggers = true;
                            break;
                        }
                    }
                }
                if triggers {
                    can_match_later[u] = true;
                    queue.push(u);
                }
            }
            let mut qhead = 0usize;
            while qhead < queue.len() {
                let v = queue[qhead];
                qhead += 1;
                for &u in &rev_preds[v] {
                    if !can_match_later[u] {
                        can_match_later[u] = true;
                        queue.push(u);
                    }
                }
            }

            let mut live_states = Vec::with_capacity(n_raw);
            let mut raw_to_live = vec![usize::MAX; n_raw];
            for u in 0..n_raw {
                if can_match_later[u] {
                    raw_to_live[u] = live_states.len();
                    live_states.push(u);
                }
            }
            let n_live = live_states.len();

            // Exact Moore state minimization on live states (preserving both m_in and m_eoi).
            let mut init_groups: HashMap<(u8, u8), u16> = HashMap::new();
            let mut block = vec![0u16; n_live];
            for (li, &u) in live_states.iter().enumerate() {
                let key = (m_in[u], m_eoi[u]);
                let next_id = init_groups.len() as u16;
                let g = *init_groups.entry(key).or_insert(next_id);
                block[li] = g;
            }
            let mut num_blocks = init_groups.len();
            let mut row_buf = vec![0u16; n_live * 256];
            loop {
                for (li, &u) in live_states.iter().enumerate() {
                    let dst = &mut row_buf[li * 256..(li + 1) * 256];
                    let src = &raw_next[u * 256..(u + 1) * 256];
                    for b in 0..256 {
                        let v = src[b];
                        if v == usize::MAX {
                            dst[b] = 0;
                        } else if !can_match_later[v] {
                            dst[b] = m_in[v] as u16; // 0 if no match, 1..=num_pats if terminal sink match
                        } else {
                            dst[b] = (num_pats as u16) + 1 + block[raw_to_live[v]];
                        }
                    }
                }

                let mut buckets = vec![Vec::new(); num_blocks];
                for (li, &blk) in block.iter().enumerate() {
                    buckets[blk as usize].push(li);
                }

                let mut new_block = vec![0u16; n_live];
                let mut new_num_blocks = 0usize;
                for bucket in buckets {
                    if bucket.len() == 1 {
                        new_block[bucket[0]] = new_num_blocks as u16;
                        new_num_blocks += 1;
                        continue;
                    }
                    let mut reps: Vec<usize> = Vec::new();
                    let mut by_hash: HashMap<u64, Vec<usize>> = HashMap::new();
                    for li in bucket {
                        let row = &row_buf[li * 256..(li + 1) * 256];
                        let mut h: u64 = 0xcbf29ce484222325;
                        for &word in row {
                            h ^= word as u64;
                            h = h.wrapping_mul(0x100000001b3);
                        }
                        let entry = by_hash.entry(h).or_default();
                        let mut found = None;
                        for &rep_slot in entry.iter() {
                            let rep_li = reps[rep_slot];
                            if row == &row_buf[rep_li * 256..(rep_li + 1) * 256] {
                                found = Some(rep_slot);
                                break;
                            }
                        }
                        let slot = match found {
                            Some(s) => s,
                            None => {
                                let s = reps.len();
                                reps.push(li);
                                entry.push(s);
                                s
                            }
                        };
                        new_block[li] = (new_num_blocks + slot) as u16;
                    }
                    new_num_blocks += reps.len();
                }

                block = new_block;
                if new_num_blocks == num_blocks {
                    break;
                }
                num_blocks = new_num_blocks;
            }

            // Order minimized states by band:
            //   0                      : dead / non-matching sink
            //   1 ..= num_pats         : terminal matching sinks (pat = q - 1)
            //   num_pats+1 ..= max_live_match_q : live matching states (m_in != 0)
            //   max_live_match_q+1 ..= total_q  : live non-matching states (m_in == 0, incl start_q)
            let mut blk_rep = vec![usize::MAX; num_blocks];
            for (li, &blk) in block.iter().enumerate() {
                if blk_rep[blk as usize] == usize::MAX {
                    blk_rep[blk as usize] = live_states[li];
                }
            }
            let mut live_match_blks = Vec::new();
            let mut live_nomatch_blks = Vec::new();
            for (blk, &rep_u) in blk_rep.iter().enumerate() {
                if m_in[rep_u] != 0 {
                    live_match_blks.push(blk);
                } else {
                    live_nomatch_blks.push(blk);
                }
            }
            let max_sink_match_q = num_pats;
            let max_live_match_q = max_sink_match_q + live_match_blks.len();
            let max_state_q = max_live_match_q + live_nomatch_blks.len();
            assert!(max_state_q < (u16::MAX as usize));

            let mut blk_to_final = vec![0u16; num_blocks];
            let mut state_to_pat = vec![0u8; max_live_match_q + 1];
            for p in 0..num_pats {
                state_to_pat[1 + p] = p as u8;
            }
            for (i, &blk) in live_match_blks.iter().enumerate() {
                let fq = max_sink_match_q + 1 + i;
                blk_to_final[blk] = fq as u16;
                state_to_pat[fq] = m_in[blk_rep[blk]] - 1;
            }
            for (i, &blk) in live_nomatch_blks.iter().enumerate() {
                let fq = max_live_match_q + 1 + i;
                blk_to_final[blk] = fq as u16;
            }

            let start_q = blk_to_final[block[0] as usize] as usize;
            assert!(start_q > max_live_match_q);

            let mut trans16 = vec![0u16; (max_state_q + 1) * 256];
            let mut eoi_q = vec![0u16; max_state_q + 1];
            for (blk, &rep_u) in blk_rep.iter().enumerate() {
                let fq = blk_to_final[blk] as usize;
                eoi_q[fq] = m_eoi[rep_u] as u16; // 0 or 1..=num_pats
                for b in 0..256 {
                    let v = raw_next[rep_u * 256 + b];
                    let nv = if v == usize::MAX {
                        0u16
                    } else if !can_match_later[v] {
                        m_in[v] as u16
                    } else {
                        blk_to_final[block[raw_to_live[v]] as usize]
                    };
                    trans16[fq * 256 + b] = nv;
                }
            }

            // Verify Moore equivalence on every raw live state and every byte 0..=255.
            for (li, &u) in live_states.iter().enumerate() {
                let fq = blk_to_final[block[li] as usize] as usize;
                assert_eq!(eoi_q[fq], m_eoi[u] as u16);
                if fq <= max_live_match_q {
                    assert_eq!(state_to_pat[fq], m_in[u] - 1);
                } else {
                    assert_eq!(m_in[u], 0);
                }
                for b in 0..256 {
                    let v = raw_next[u * 256 + b];
                    let expected = if v == usize::MAX {
                        0u16
                    } else if !can_match_later[v] {
                        m_in[v] as u16
                    } else {
                        blk_to_final[block[raw_to_live[v]] as usize]
                    };
                    assert_eq!(trans16[fq * 256 + b], expected);
                }
            }

            // Helper to simulate a byte sequence through trans16.
            let step_seq = |mut q: usize, seq: &[u8]| -> usize {
                for &b in seq {
                    if q <= max_sink_match_q {
                        return 0;
                    }
                    q = trans16[(q << 8) + (b as usize)] as usize;
                }
                q
            };

            // 1. Machine-verify 3-byte UTF-8 \p{Lo} attractor (stabilized via "猫猫猫").
            let mao = "\u{732b}".as_bytes();
            let q_mao1 = step_seq(start_q, mao);
            let q_mao2 = step_seq(q_mao1, mao);
            let q_mao3 = step_seq(q_mao2, mao);
            let mut bmp_lo_mask = Box::new([0u64; 1024]);
            let mut cjk3_triples_enabled = 0usize;
            let cjk3_q = if q_mao2 > max_live_match_q && q_mao2 == q_mao3 {
                let q1_check = trans16[(q_mao2 << 8) + (mao[0] as usize)] as usize;
                if q1_check > max_sink_match_q && q1_check <= max_live_match_q {
                    let canon_pat = state_to_pat[q1_check];
                    for b0 in 0xE0usize..=0xEF {
                        let (lo1, hi1) = match b0 {
                            0xE0 => (0xA0usize, 0xBFusize),
                            0xED => (0x80usize, 0x9Fusize),
                            _ => (0x80usize, 0xBFusize),
                        };
                        for b1 in lo1..=hi1 {
                            let idx = ((b0 & 0x0F) << 6) | (b1 & 0x3F);
                            let mut word = 0u64;
                            for b2 in 0x80usize..=0xBF {
                                let q1 = trans16[(q_mao2 << 8) + b0] as usize;
                                if q1 > max_sink_match_q
                                    && q1 <= max_live_match_q
                                    && state_to_pat[q1] == canon_pat
                                {
                                    let q2 = trans16[(q1 << 8) + b1] as usize;
                                    if q2 > max_live_match_q {
                                        let q3 = trans16[(q2 << 8) + b2] as usize;
                                        if q3 == q_mao2 {
                                            word |= 1u64 << (b2 & 0x3F);
                                            cjk3_triples_enabled += 1;
                                        }
                                    }
                                }
                            }
                            bmp_lo_mask[idx] = word;
                        }
                    }
                    // Verify that canon_pat == state_to_pat[q_mao2] if needed? No, notice we need
                    // cjk3_canon_q! Store q1_check as the accept_q in trans16? Look below: q_mao2 > max_live,
                    // so we store cjk3_match_q = q1_check! Wait: use separate field or keep cjk3_match_q!
                    q_mao2
                } else {
                    usize::MAX
                }
            } else {
                usize::MAX
            };
            // Wait: double-check accept_q when stepping 3 bytes at cjk3_q:
            // accept_q MUST be <= max_live_match_q and have state_to_pat[accept_q] == canon_pat!
            // Re-extract cjk3_match_q cleanly:
            let cjk3_match_q = if cjk3_q != usize::MAX {
                trans16[(cjk3_q << 8) + (mao[0] as usize)] as usize
            } else {
                0
            };

            // 2. Machine-verify 2-byte UTF-8 \p{Lo} attractor (stabilized via "الال").
            let alif = "\u{0627}".as_bytes();
            let q_ar1 = step_seq(start_q, alif);
            let q_ar2 = step_seq(q_ar1, "\u{0644}".as_bytes());
            let q_ar3 = step_seq(q_ar2, alif);
            let mut utf2_lo_mask = [0u64; 30];
            let mut utf2_pairs_enabled = 0usize;
            let utf2_q = if q_ar2 > max_live_match_q && q_ar2 == q_ar3 {
                let q1_check = trans16[(q_ar2 << 8) + (alif[0] as usize)] as usize;
                if q1_check > max_sink_match_q && q1_check <= max_live_match_q {
                    let canon_pat = state_to_pat[q1_check];
                    for b0 in 0xC2usize..=0xDF {
                        let mut word = 0u64;
                        for b1 in 0x80usize..=0xBF {
                            let q1 = trans16[(q_ar2 << 8) + b0] as usize;
                            if q1 > max_sink_match_q
                                && q1 <= max_live_match_q
                                && state_to_pat[q1] == canon_pat
                            {
                                let q2 = trans16[(q1 << 8) + b1] as usize;
                                if q2 == q_ar2 {
                                    word |= 1u64 << (b1 & 0x3F);
                                    utf2_pairs_enabled += 1;
                                }
                            }
                        }
                        utf2_lo_mask[b0 - 0xC2] = word;
                    }
                    q_ar2
                } else {
                    usize::MAX
                }
            } else {
                usize::MAX
            };
            let utf2_match_q = if utf2_q != usize::MAX {
                trans16[(utf2_q << 8) + (alif[0] as usize)] as usize
            } else {
                0
            };

            let table_bytes = trans16.len() * 2 + eoi_q.len() * 2 + state_to_pat.len();
            let build_ns = t0.elapsed().as_nanos();
            Self {
                start_q,
                max_sink_match_q,
                max_live_match_q,
                trans16,
                eoi_q,
                state_to_pat,
                lookahead: lookahead.to_vec(),
                bmp_lo_mask,
                utf2_lo_mask,
                cjk3_q,
                cjk3_match_q,
                utf2_q,
                utf2_match_q,
                min_states: max_state_q,
                table_bytes,
                cjk3_triples_enabled,
                utf2_pairs_enabled,
                build_ns,
            }
        }

        #[inline(always)]
        fn scan_raw<const UTF8_ADAPT: bool>(&self, text: &str) -> (usize, usize) {
            let bytes = text.as_bytes();
            let len = bytes.len();
            let mut pos = 0usize;
            let mut accept_pos = 0usize;
            let mut accept_q = 0usize;
            let mut q = self.start_q;
            let max_sink = self.max_sink_match_q;
            let max_live = self.max_live_match_q;
            let trans = self.trans16.as_ptr();

            let fast_utf8 = UTF8_ADAPT && len >= 6 && {
                let b0 = unsafe { *bytes.get_unchecked(0) };
                let lead = if b0 == b' ' {
                    unsafe { *bytes.get_unchecked(1) }
                } else {
                    b0
                };
                lead >= 0xC2
            };

            if fast_utf8 {
                let cjk3_q = self.cjk3_q;
                let cjk3_match_q = self.cjk3_match_q;
                let utf2_q = self.utf2_q;
                let utf2_match_q = self.utf2_match_q;
                while pos < len {
                    if q == cjk3_q {
                        while pos + 3 <= len {
                            let b0 = unsafe { *bytes.get_unchecked(pos) } as usize;
                            if (b0 & 0xF0) != 0xE0 {
                                break;
                            }
                            let b1 = unsafe { *bytes.get_unchecked(pos + 1) } as usize;
                            let idx = ((b0 & 0x0F) << 6) | (b1 & 0x3F);
                            let b2 = unsafe { *bytes.get_unchecked(pos + 2) } as usize;
                            let mask = unsafe { *self.bmp_lo_mask.get_unchecked(idx) };
                            if ((mask >> (b2 & 0x3F)) & 1) == 0 {
                                break;
                            }
                            accept_pos = pos;
                            accept_q = cjk3_match_q;
                            pos += 3;
                        }
                        if pos >= len {
                            break;
                        }
                    } else if q == utf2_q {
                        while pos + 2 <= len {
                            let b0 = unsafe { *bytes.get_unchecked(pos) } as usize;
                            if !(0xC2..=0xDF).contains(&b0) {
                                break;
                            }
                            let b1 = unsafe { *bytes.get_unchecked(pos + 1) } as usize;
                            let mask = unsafe { *self.utf2_lo_mask.get_unchecked(b0 - 0xC2) };
                            if ((mask >> (b1 & 0x3F)) & 1) == 0 {
                                break;
                            }
                            accept_pos = pos;
                            accept_q = utf2_match_q;
                            pos += 2;
                        }
                        if pos >= len {
                            break;
                        }
                    }

                    let b = unsafe { *bytes.get_unchecked(pos) } as usize;
                    q = unsafe { *trans.add((q << 8) + b) } as usize;
                    if q <= max_live {
                        if q <= max_sink {
                            if q != 0 {
                                accept_pos = pos;
                                accept_q = q;
                            }
                            break;
                        }
                        accept_pos = pos;
                        accept_q = q;
                    }
                    pos += 1;
                }
            } else {
                while pos < len {
                    let b = unsafe { *bytes.get_unchecked(pos) } as usize;
                    q = unsafe { *trans.add((q << 8) + b) } as usize;
                    if q <= max_live {
                        if q <= max_sink {
                            if q != 0 {
                                accept_pos = pos;
                                accept_q = q;
                            }
                            break;
                        }
                        accept_pos = pos;
                        accept_q = q;
                    }
                    pos += 1;
                }
            }

            if pos == len && q > max_sink {
                let eq = unsafe { *self.eoi_q.get_unchecked(q) } as usize;
                if eq != 0 {
                    accept_pos = pos;
                    accept_q = eq;
                }
            }
            debug_assert!(accept_q != 0);
            let pat_idx = unsafe { *self.state_to_pat.get_unchecked(accept_q) } as usize;
            (accept_pos, pat_idx)
        }

        #[inline]
        pub fn raw_usize<const UTF8_ADAPT: bool>(&self, text: &str) -> (usize, usize) {
            self.scan_raw::<UTF8_ADAPT>(text)
        }

        #[inline(always)]
        pub fn next_piece<'a, const UTF8_ADAPT: bool>(&self, text: &'a str) -> (&'a str, &'a str) {
            let (accept_pos, pat_idx) = self.scan_raw::<UTF8_ADAPT>(text);
            let bytes = text.as_bytes();
            let end = if unsafe { *self.lookahead.get_unchecked(pat_idx) } {
                let mut cut = accept_pos - 1;
                while (unsafe { *bytes.get_unchecked(cut) } & 0xC0) == 0x80 {
                    cut -= 1;
                }
                cut
            } else {
                accept_pos
            };
            text.split_at(end)
        }
    }

    pub struct Frontends {
        pub dense_a: DenseA,
        pub quotient: QuotientAutomaton,
        pub moore16: AdaptiveMoore16,
        pub regex: Regex,
        pub lookahead: Vec<bool>,
    }

    impl Frontends {
        pub fn from_last_recorded() -> Self {
            let saved = LAST_PATTERNS
                .lock()
                .unwrap()
                .clone()
                .expect("bpe_openai pattern constructor must be called first");
            let pats: Vec<&str> = saved.iter().map(|(s, _)| s.as_str()).collect();
            let flags: Vec<bool> = saved.iter().map(|(_, f)| *f).collect();
            let regex = Regex::new_many(&pats).unwrap();
            let dense_a = DenseA::new(&pats, &flags);
            let quotient = QuotientAutomaton::new(&pats, &flags);
            let moore16 = AdaptiveMoore16::new(&pats, &flags);
            Self {
                dense_a,
                quotient,
                moore16,
                regex,
                lookahead: flags,
            }
        }

        #[inline]
        pub fn native_half_raw(&self, text: &str) -> (usize, usize) {
            let m = self
                .regex
                .search_half(&Input::new(text).anchored(Anchored::Yes))
                .unwrap();
            (m.offset(), m.pattern().as_usize())
        }
    }
}

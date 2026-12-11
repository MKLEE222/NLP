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

    pub struct Frontends {
        pub dense_a: DenseA,
        pub quotient: QuotientAutomaton,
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
            Self {
                dense_a,
                quotient,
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

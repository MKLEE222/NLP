
mod shared_batch {
    use super::BytePairEncoding;
    use regex_automata::{
        dfa::{dense, Automaton}, meta::Regex, util::primitives::{PatternID, StateID}, Anchored, Input,
    };
    use std::{collections::BTreeSet, hint::black_box, path::Path, time::Instant};

    const WIDTH: usize = 4;
    const CLASSES: [&[u8]; 4] = [
        b"abcdefghijklmnopqrstuvwxyz", b"ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"0123456789", b" \t",
    ];

    #[derive(Clone, Copy)]
    struct Entry {
        end: StateID,
        accept: Option<(usize, PatternID)>,
        self_loop: bool,
    }

    #[derive(Default)]
    struct Work {
        scalar: usize,
        probes: usize,
        blocks: usize,
    }

    struct Matcher {
        dfa: dense::DFA<Vec<u32>>,
        rows: Vec<[Option<Entry>; 4]>,
        shift: u32,
    }

    impl Matcher {
        fn from_dfa(dfa: dense::DFA<Vec<u32>>) -> Self {
            let start = dfa.start_state_forward(&Input::new("").anchored(Anchored::Yes)).unwrap();
            let mut reachable = BTreeSet::from([start]);
            let mut queue = vec![start];
            let mut head = 0;
            while head < queue.len() {
                let state = queue[head];
                head += 1;
                for byte in 0..=255 {
                    let next = dfa.next_state(state, byte);
                    if !dfa.is_dead_state(next) && !dfa.is_quit_state(next) && reachable.insert(next) {
                        queue.push(next);
                    }
                }
            }
            let shift = queue.iter().map(|q| q.as_usize().trailing_zeros()).min().unwrap().min(usize::BITS - 1);
            let mut rows = vec![[None; 4]; (queue.iter().map(|q| q.as_usize()).max().unwrap() >> shift) + 1];
            for state in queue {
                for (class_id, class) in CLASSES.iter().enumerate() {
                    let mut q = state;
                    let mut accept = None;
                    let mut self_loop = true;
                    let mut consumed = 0;
                    for offset in 0..WIDTH {
                        let next = dfa.next_state(q, class[0]);
                        if dfa.is_dead_state(next) || dfa.is_quit_state(next) ||
                            !class[1..].iter().all(|&b| dfa.next_state(q, b) == next) {
                            break;
                        }
                        self_loop &= next == q;
                        q = next;
                        consumed += 1;
                        if dfa.is_match_state(q) {
                            accept = Some((offset, dfa.match_pattern(q, 0)));
                        }
                    }
                    if consumed == WIDTH {
                        rows[state.as_usize() >> shift][class_id] = Some(Entry { end: q, accept, self_loop });
                    }
                }
            }
            Self { dfa, rows, shift }
        }

        #[inline]
        fn raw<const ARM: usize, const COUNT: bool>(&self, text: &str, work: &mut Work)
            -> (usize, PatternID)
        {
            let bytes = text.as_bytes();
            let mut pos = 0;
            let mut accept = None;
            let mut q = self.dfa.start_state_forward(&Input::new(text).anchored(Anchored::Yes)).unwrap();
            while pos < bytes.len() {
                if ARM != 0 {
                    if let Some(block) = bytes.get(pos..pos + WIDTH) {
                        if COUNT { work.probes += 1; }
                        if let Some(class) = byte_class(block[0]) {
                            if let Some(entry) = self.rows[q.as_usize() >> self.shift][class] {
                                if (ARM == 2 || entry.self_loop) &&
                                    block[1..].iter().all(|&b| byte_class(b) == Some(class)) {
                                    if COUNT { work.blocks += 1; }
                                    if let Some((offset, pattern)) = entry.accept {
                                        accept = Some((pos + offset, pattern));
                                    }
                                    q = entry.end;
                                    pos += WIDTH;
                                    continue;
                                }
                            }
                        }
                    }
                }
                if COUNT { work.scalar += 1; }
                q = self.dfa.next_state(q, bytes[pos]);
                if self.dfa.is_match_state(q) { accept = Some((pos, self.dfa.match_pattern(q, 0))); }
                if self.dfa.is_dead_state(q) { return accept.unwrap(); }
                assert!(!self.dfa.is_quit_state(q));
                pos += 1;
            }
            q = self.dfa.next_eoi_state(q);
            if self.dfa.is_match_state(q) { accept = Some((pos, self.dfa.match_pattern(q, 0))); }
            accept.unwrap()
        }
    }

    #[inline]
    fn byte_class(byte: u8) -> Option<usize> {
        match byte {
            b'a'..=b'z' => Some(0),
            b'A'..=b'Z' => Some(1),
            b'0'..=b'9' => Some(2),
            b' ' | b'\t' => Some(3),
            _ => None,
        }
    }

    fn native(regex: &Regex, text: &str) -> (usize, PatternID) {
        let m = regex.search_half(&Input::new(text).anchored(Anchored::Yes)).unwrap();
        (m.offset(), m.pattern())
    }

    fn boundary(rest: &str, (end, rule): (usize, PatternID), lookahead: &[bool]) -> usize {
        if lookahead[rule.as_usize()] {
            end - rest[..end].chars().next_back().unwrap().len_utf8()
        } else { end }
    }

    fn visit<const ARM: usize>(matcher: &Matcher, regex: &Regex, lookahead: &[bool], mut text: &str,
                               mut emit: impl FnMut(&str)) {
        let mut work = Work::default();
        while !text.is_empty() {
            let event = if ARM == 3 { native(regex, text) }
                        else { matcher.raw::<ARM, false>(text, &mut work) };
            let end = boundary(text, event, lookahead);
            emit(&text[..end]);
            text = &text[end..];
        }
    }

    fn encode<const ARM: usize>(matcher: &Matcher, regex: &Regex, lookahead: &[bool],
                                bpe: &BytePairEncoding, text: &str) -> Vec<u32> {
        let mut ids = Vec::with_capacity(text.len() / 4);
        let mut scratch = Vec::new();
        visit::<ARM>(matcher, regex, lookahead, text, |piece| {
            bpe.research_append_backtrack(piece.as_bytes(), &mut ids, &mut scratch);
        });
        ids
    }

    fn verify(m: &Matcher, regex: &Regex, flags: &[bool], mut text: &str) -> [Work; 3] {
        let mut w: [Work; 3] = std::array::from_fn(|_| Work::default());
        while !text.is_empty() {
            let reference = native(regex, text);
            assert_eq!(m.raw::<0, true>(text, &mut w[0]), reference, "{text:?}");
            assert_eq!(m.raw::<1, true>(text, &mut w[1]), reference, "{text:?}");
            assert_eq!(m.raw::<2, true>(text, &mut w[2]), reference, "{text:?}");
            let end = boundary(text, reference, flags);
            assert!(end > 0);
            text = &text[end..];
        }
        w
    }

    #[inline(never)]
    fn consume_at(
        text: &str, ends: &[usize], index: usize, bpe: &BytePairEncoding,
        ids: &mut Vec<u32>, scratch: &mut Vec<u64>,
    ) {
        let start = if index == 0 { 0 } else { ends[index - 1] };
        bpe.research_append_backtrack(text.as_bytes().get(start..ends[index]).unwrap(), ids, scratch);
    }

    fn record<const ARM: usize>(
        matcher: &Matcher, regex: &Regex, flags: &[bool], text: &str, capacity: usize,
    ) -> Vec<usize> {
        let mut ends = Vec::with_capacity(capacity);
        let mut end = 0;
        visit::<ARM>(matcher, regex, flags, text, |piece| {
            end += piece.len();
            ends.push(end);
        });
        ends
    }

    fn materialize<const ARM: usize, const DEFER: bool>(
        matcher: &Matcher, regex: &Regex, flags: &[bool], bpe: &BytePairEncoding,
        text: &str, capacity: usize,
    ) -> (Vec<usize>, Vec<u32>) {
        let mut ends = Vec::with_capacity(capacity);
        let mut ids = Vec::with_capacity(text.len() / 4);
        let mut scratch = Vec::new();
        let mut end = 0;
        visit::<ARM>(matcher, regex, flags, text, |piece| {
            end += piece.len();
            ends.push(end);
            if !DEFER {
                consume_at(text, &ends, ends.len()-1, bpe, &mut ids, &mut scratch);
            }
        });
        if DEFER {
            for index in 0..ends.len() {
                consume_at(text, &ends, index, bpe, &mut ids, &mut scratch);
            }
        }
        (ends, ids)
    }

    fn replay(bpe: &BytePairEncoding, text: &str, ends: &[usize]) -> Vec<u32> {
        let mut ids = Vec::with_capacity(text.len() / 4);
        let mut scratch = Vec::new();
        for index in 0..ends.len() {
            consume_at(text, ends, index, bpe, &mut ids, &mut scratch);
        }
        ids
    }

    fn scheduled<const ARM: usize>(
        matcher: &Matcher, regex: &Regex, flags: &[bool], bpe: &BytePairEncoding, text: &str,
        ends: &[usize], schedule: usize, reps: usize,
    ) -> u128 {
        let start = Instant::now();
        for _ in 0..reps {
            let input = black_box(text);
            match schedule {
                0 => { black_box(encode::<ARM>(matcher, regex, flags, bpe, input)); }
                1 => { black_box(materialize::<ARM, false>(matcher, regex, flags, bpe, input, ends.len())); }
                2 => { black_box(materialize::<ARM, true>(matcher, regex, flags, bpe, input, ends.len())); }
                3 => { black_box(record::<ARM>(matcher, regex, flags, input, ends.len())); }
                4 => { black_box(replay(bpe, input, black_box(ends))); }
                _ => unreachable!(),
            }
        }
        start.elapsed().as_nanos() / reps as u128
    }

    pub fn run(pats: &[&str], regex: &Regex, flags: &[bool], bpe: &BytePairEncoding, panel: &Path) {
        let mut seed = std::env::var("BPE_BATCH_SEED").unwrap().parse::<u64>().unwrap();
        fn random(seed: &mut u64) -> usize {
            *seed ^= *seed << 13;
            *seed ^= *seed >> 7;
            *seed ^= *seed << 17;
            *seed as usize
        }

        let mut matcher = None;
        for round in 0..7 {
            let combined_first = random(&mut seed) % 2;
            for mode in [combined_first, 1-combined_first] {
                let t = Instant::now();
                let dfa = dense::Builder::new().build_many(black_box(pats)).unwrap();
                let dense_ns = t.elapsed().as_nanos();
                let table_start = Instant::now();
                if mode == 1 {
                    let m = Matcher::from_dfa(dfa);
                    let table_ns = table_start.elapsed().as_nanos();
                    black_box(&m);
                    matcher = Some(m);
                    println!("CON_BUILD,{round},{mode},{dense_ns},{table_ns}");
                } else {
                    black_box(&dfa);
                    println!("CON_BUILD,{round},{mode},{dense_ns},0");
                }
            }
        }
        let matcher = matcher.unwrap();
        let mut files: Vec<_> = std::fs::read_dir(panel).unwrap().map(|f| f.unwrap().path()).collect();
        files.sort();
        for file in files {
            let doc = file.file_name().unwrap().to_str().unwrap();
            if !doc.starts_with("eng_Latn__") { continue; }
            let text = std::fs::read_to_string(&file).unwrap();
            verify(&matcher, regex, flags, &text);
            let ends = record::<3>(&matcher, regex, flags, &text, 0);
            let ids = encode::<3>(&matcher, regex, flags, bpe, &text);
            let expected = (ends.clone(), ids.clone());
            assert_eq!(replay(bpe, &text, &ends), ids);
            assert_eq!(materialize::<0, false>(&matcher, regex, flags, bpe, &text, ends.len()), expected);
            assert_eq!(materialize::<2, false>(&matcher, regex, flags, bpe, &text, ends.len()), expected);
            assert_eq!(materialize::<0, true>(&matcher, regex, flags, bpe, &text, ends.len()), expected);
            assert_eq!(materialize::<2, true>(&matcher, regex, flags, bpe, &text, ends.len()), expected);
            assert_eq!(encode::<0>(&matcher, regex, flags, bpe, &text), ids);
            assert_eq!(encode::<2>(&matcher, regex, flags, bpe, &text), ids);
            println!("CON_DOC,{doc},{},{},{}", text.len(), ends.len(), ids.len());
            let reps = (180_000 / text.len().max(1)).clamp(3, 40);
            for round in 0..15 {
                let mut order = [0,1,2,3,4,5,6,7,8,9];
                for i in (1..order.len()).rev() { order.swap(i, random(&mut seed) % (i+1)); }
                for task in order {
                    let schedule = task / 2;
                    let arm = task % 2;
                    let ns = if arm == 0 {
                        scheduled::<0>(&matcher, regex, flags, bpe, &text, &ends, schedule, reps)
                    } else {
                        scheduled::<2>(&matcher, regex, flags, bpe, &text, &ends, schedule, reps)
                    };
                    println!("CON_TIME,{doc},{round},{schedule},{arm},{ns}");
                }
            }
        }
    }
}

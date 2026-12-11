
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
        fn new(patterns: &[&str]) -> Self {
            let dfa = dense::Builder::new().build_many(patterns).unwrap();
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



    use std::collections::BTreeMap;

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    struct Pair {
        state: StateID,
        consumed: usize,
        accept: Option<(usize, PatternID)>,
    }

    #[derive(Default)]
    struct Workload {
        scalar: usize,
        ascii_blocks: usize,
        fused: usize,
        first_stop: usize,
        counts: BTreeMap<(StateID, u8), usize>,
    }

    fn legal_second(first: u8) -> Option<(u8, u8)> {
        match first {
            0xC2..=0xDF | 0xE1..=0xEC | 0xEE..=0xEF | 0xF1..=0xF3 => Some((0x80, 0xBF)),
            0xE0 => Some((0xA0, 0xBF)),
            0xED => Some((0x80, 0x9F)),
            0xF0 => Some((0x90, 0xBF)),
            0xF4 => Some((0x80, 0x8F)),
            _ => None,
        }
    }

    fn scalar_pair(dfa: &impl Automaton, mut state: StateID, a: u8, b: u8) -> Pair {
        let mut accept = None;
        for (offset, byte) in [a, b].into_iter().enumerate() {
            state = dfa.next_state(state, byte);
            if dfa.is_match_state(state) { accept = Some((offset, dfa.match_pattern(state, 0))); }
            if dfa.is_dead_state(state) || dfa.is_quit_state(state) {
                return Pair { state, consumed: offset + 1, accept };
            }
        }
        Pair { state, consumed: 2, accept }
    }

    struct Row {
        distinct: usize,
        intervals: Vec<(u8, Pair)>,
    }

    fn make_row(dfa: &impl Automaton, state: StateID, first: u8, low: u8, high: u8) -> Row {
        let mut intervals: Vec<(u8, Pair)> = Vec::new();
        let mut unique = Vec::new();
        for byte in low..=high {
            let v = scalar_pair(dfa, state, first, byte);
            if !unique.contains(&v) { unique.push(v); }
            match intervals.last_mut() {
                Some((limit, prior)) if *prior == v => *limit = byte,
                _ => intervals.push((byte, v)),
            }
        }
        Row { distinct: unique.len(), intervals }
    }

    fn observed(
        m: &Matcher, text: &str, work: &mut Workload, rows: &mut BTreeMap<(StateID, u8), Row>,
    ) -> (usize, PatternID) {
        let mut pos = 0;
        let mut accept = None;
        let dfa = &m.dfa;
        let mut q = dfa.start_state_forward(&Input::new(text).anchored(Anchored::Yes)).unwrap();
        let bytes = text.as_bytes();
        while pos < bytes.len() {
            // Replay the existing ASCII block policy before considering the residual path.
            if let Some(block) = bytes.get(pos..pos + WIDTH) {
                if let Some(class) = byte_class(block[0]) {
                    if let Some(entry) = m.rows[q.as_usize() >> m.shift][class] {
                        if block[1..].iter().all(|&b| byte_class(b) == Some(class)) {
                            work.ascii_blocks += 1;
                            if let Some((offset, pattern)) = entry.accept { accept = Some((pos + offset, pattern)); }
                            q = entry.end;
                            pos += WIDTH;
                            continue;
                        }
                    }
                }
            }
            let first = bytes[pos];
            if let (Some((low, high)), Some(&second)) = (legal_second(first), bytes.get(pos + 1)) {
                assert!((low..=high).contains(&second));
                let key = (q, first);
                let row = rows.entry(key).or_insert_with(|| make_row(dfa, q, first, low, high));
                let pair = row.intervals.iter().find(|(upper, _)| second <= *upper).unwrap().1;
                assert_eq!(pair, scalar_pair(dfa, q, first, second));
                *work.counts.entry(key).or_default() += 1;
                work.scalar += pair.consumed;
                work.fused += usize::from(pair.consumed == 2);
                work.first_stop += usize::from(pair.consumed == 1);
                if let Some((offset, pattern)) = pair.accept { accept = Some((pos + offset, pattern)); }
                q = pair.state;
                if dfa.is_dead_state(q) { return accept.unwrap(); }
                assert!(!dfa.is_quit_state(q));
                pos += pair.consumed;
                continue;
            }
            work.scalar += 1;
            q = dfa.next_state(q, first);
            if dfa.is_match_state(q) { accept = Some((pos, dfa.match_pattern(q, 0))); }
            if dfa.is_dead_state(q) { return accept.unwrap(); }
            assert!(!dfa.is_quit_state(q));
            pos += 1;
        }
        q = dfa.next_eoi_state(q);
        if dfa.is_match_state(q) { accept = Some((pos, dfa.match_pattern(q, 0))); }
        accept.unwrap()
    }

    pub fn run(pats: &[&str], regex: &Regex, flags: &[bool], bpe: &BytePairEncoding, panel: &Path) {
        let m = Matcher::new(pats);
        let mut rows = BTreeMap::new();
        let mut files: Vec<_> = std::fs::read_dir(panel).unwrap().map(|f| f.unwrap().path()).collect();
        files.sort();
        for file in files {
            let name = file.file_name().unwrap().to_str().unwrap();
            let text = std::fs::read_to_string(&file).unwrap();
            let mut audit = Workload::default();
            let mut stock = Work::default();
            let mut ids = Vec::new();
            let mut scratch = Vec::new();
            let mut rest = text.as_str();
            while !rest.is_empty() {
                let reference = native(regex, rest);
                assert_eq!(m.raw::<2, true>(rest, &mut stock), reference);
                let found = observed(&m, rest, &mut audit, &mut rows);
                assert_eq!(found, reference, "{name}:{}", text.len() - rest.len());
                let end = boundary(rest, found, flags);
                assert!(end > 0);
                bpe.research_append_backtrack(&rest.as_bytes()[..end], &mut ids, &mut scratch);
                rest = &rest[end..];
            }
            assert_eq!(ids, encode::<3>(&m, regex, flags, bpe, &text));
            assert_eq!((audit.scalar, audit.ascii_blocks), (stock.scalar, stock.blocks));
            println!("UTF_DOC,{name},{},{},{},{},{}",text.len(),audit.scalar,audit.ascii_blocks,audit.fused,audit.first_stop);
            for ((state, first), visits) in audit.counts {
                let row = &rows[&(state, first)];
                let stops = row.intervals.iter().all(|(_, p)| p.consumed == 1);
                println!("UTF_KEY,{name},{},{first},{visits},{},{},{}",state.as_usize(),row.distinct,row.intervals.len(),stops as usize);
            }
        }
    }
}

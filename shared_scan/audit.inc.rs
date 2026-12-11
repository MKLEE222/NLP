
mod shared_scan_audit {
    use regex_automata::{dfa::{dense, Automaton}, meta::Regex, util::primitives::StateID, Anchored, Input};
    use std::{collections::BTreeMap, fs, path::Path};

    const CLASSES: [&[u8]; 4] = [
        b"abcdefghijklmnopqrstuvwxyz", b"ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"0123456789", b" \t",
    ];

    fn advance(dfa: &impl Automaton, q: StateID, class: &[u8]) -> Option<StateID> {
        let next = dfa.next_state(q, class[0]);
        if dfa.is_dead_state(next) || dfa.is_quit_state(next) ||
            !class[1..].iter().all(|&b| dfa.next_state(q, b) == next) {
            return None;
        }
        Some(next)
    }

    fn delivered(regex: &Regex, lookahead: &[bool], prefix: &str, run: &str, suffix: &str) -> isize {
        let text = format!("{prefix}{run}{suffix}");
        let input = Input::new(&text).anchored(Anchored::Yes);
        let found = regex.search_half(&input).unwrap();
        let raw = found.offset();
        let drop = if lookahead[found.pattern().as_usize()] {
            text[..raw].chars().next_back().unwrap().len_utf8()
        } else { 0 };
        (raw - drop) as isize - prefix.len() as isize
    }

    #[derive(Clone)]
    struct Entrance {
        prefix: String,
        run: String,
        file: String,
        offset: usize,
    }

    pub fn run(pats: &[&str], regex: &Regex, lookahead: &[bool], path: &Path) {
        let dfa = dense::Builder::new().build_many(pats).unwrap();
        let mut docs: Vec<_> = fs::read_dir(path).unwrap().map(|f| f.unwrap().path()).collect();
        docs.sort();
        let mut entrances: [BTreeMap<StateID, Entrance>; 4] = std::array::from_fn(|_| BTreeMap::new());
        let mut rows = BTreeMap::new();
        for doc in docs {
            let file = doc.file_name().unwrap().to_str().unwrap();
            let text = fs::read_to_string(&doc).unwrap();
            let mut at = 0;
            let mut pieces = 0;
            let mut reads = 0;
            let mut self_loop = 0;
            let mut extra_uniform = 0;
            while at < text.len() {
                let rest = &text[at..];
                let input = Input::new(rest).anchored(Anchored::Yes);
                let native = regex.search_half(&input).unwrap();
                let shadow = dfa.try_search_fwd(&input).unwrap().unwrap();
                assert_eq!(native, shadow, "{file}:{at}");
                let mut q = dfa.start_state_forward(&input).unwrap();
                let mut visited = Vec::new();
                let mut accepted = None;
                let mut stopped = false;
                for (i, b) in rest.bytes().enumerate() {
                    visited.push(q);
                    q = dfa.next_state(q, b);
                    assert!(!dfa.is_quit_state(q));
                    if dfa.is_match_state(q) { accepted = Some((i, dfa.match_pattern(q, 0))); }
                    if dfa.is_dead_state(q) { stopped = true; break; }
                }
                if !stopped {
                    q = dfa.next_eoi_state(q);
                    if dfa.is_match_state(q) { accepted = Some((rest.len(), dfa.match_pattern(q, 0))); }
                }
                assert_eq!(accepted, Some((native.offset(), native.pattern())), "{file}:{at}");
                reads += visited.len();
                let mut i = 0;
                while i < visited.len() {
                    let Some(class) = CLASSES.iter().position(|s| s.contains(&rest.as_bytes()[i])) else {
                        i += 1;
                        continue;
                    };
                    let mut end = i + 1;
                    while end < visited.len() && CLASSES[class].contains(&rest.as_bytes()[end]) { end += 1; }
                    if end - i >= 2 {
                        for j in i..end {
                            let q = visited[j];
                            if let Some(next) = *rows.entry((q, class)).or_insert_with(|| advance(&dfa, q, CLASSES[class])) {
                                if next == q { self_loop += 1; } else { extra_uniform += 1; }
                            }
                        }
                        if i <= 64 && i < native.offset() {
                            entrances[class].entry(visited[i]).or_insert_with(|| Entrance {
                                prefix: rest[..i].to_owned(),
                                run: rest[i..end].chars().take(32).collect(),
                                file: file.to_owned(),
                                offset: at + i,
                            });
                        }
                    }
                    i = end;
                }
                let raw = native.offset();
                let trim = if lookahead[native.pattern().as_usize()] {
                    rest[..raw].chars().next_back().unwrap().len_utf8()
                } else { 0 };
                assert!(raw > trim);
                at += raw - trim;
                pieces += 1;
            }
            println!("SHARE_DOC,{file},{},{pieces},{reads},{self_loop},{extra_uniform}", text.len());
        }
        let suffixes = ["", " ", "'s", "'re", "a", "A", "1", "\n", "\u{0301}", "漢", "あ", "!", "/", "’s"];
        let mut total = 0;
        for (class, states) in entrances.iter().enumerate() {
            let mut witness = None;
            'search: for (&a, e) in states {
                for (&b, other) in states {
                    if a == b { continue; }
                    let mut end_a = Some(a);
                    let mut end_b = Some(b);
                    let mut nonloop = false;
                    for _ in e.run.bytes() {
                        let next_a = end_a.and_then(|q| advance(&dfa, q, CLASSES[class]));
                        let next_b = end_b.and_then(|q| advance(&dfa, q, CLASSES[class]));
                        nonloop |= next_a != end_a || next_b != end_b;
                        end_a = next_a;
                        end_b = next_b;
                    }
                    if !nonloop || end_a.is_none() || end_b.is_none() || end_a == end_b { continue; }
                    let outcomes: Vec<_> = suffixes.iter().map(|suffix|
                        (*suffix, delivered(regex, lookahead, &e.prefix, &e.run, suffix),
                                  delivered(regex, lookahead, &other.prefix, &e.run, suffix))).collect();
                    if let (Some(eq), Some(ne)) = (
                        outcomes.iter().find(|(_, x, y)| x == y && *x >= e.run.len() as isize),
                        outcomes.iter().find(|(_, x, y)| x != y),
                    ) {
                        witness = Some((e, other, eq.to_owned(), ne.to_owned()));
                        break 'search;
                    }
                }
            }
            if let Some((e, b, eq, ne)) = &witness {
                total += 1;
                println!("SHARE_WITNESS class={class} first={}:{} second={}:{} entrances={:?}/{:?} run={:?} equal={eq:?} different={ne:?}",
                         e.file, e.offset, b.file, b.offset, e.prefix, b.prefix, e.run);
            }
            println!("SHARE_CLASS,{class},{},{}", states.len(), witness.is_some() as usize);
        }
        println!("SHARE_TOTAL,{total}");
    }
}

fn digit_encode<const HALF: bool>(
    c: &CoreBPE, g: &Tokenizer, p: &IncBpeTokenizer, text: &str,
) -> Vec<u32> {
    let mut out = Vec::with_capacity(text.len() / 4);
    let mut scratch = mtc_inc_bpe::DemandScratch::default();
    let mut emit = |piece: &str| {
        let bytes = piece.as_bytes();
        if let Some(&id) = c.encoder.get(bytes) {
            out.push(id);
        } else {
            p.research_bytes::<false, false>(bytes, &mut out, &mut scratch);
        }
    };
    if HALF {
        g.split_half_digits::<true>(text).for_each(&mut emit);
    } else {
        g.research_split_digits(text).for_each(&mut emit);
    }
    out
}

fn digit_front(g: &Tokenizer, text: &str, arm: usize) {
    let emit = |piece| { black_box(piece); };
    match arm {
        0 => g.split(text).for_each(emit),
        1 => g.split_half(text).for_each(emit),
        2 => g.research_split_digits(text).for_each(emit),
        3 => g.split_half_digits::<true>(text).for_each(emit),
        _ => unreachable!(),
    }
}

fn check_digit_pieces(g: &Tokenizer, text: &str) {
    let ranges = |piece: &str| (piece.as_ptr() as usize, piece.len());
    assert!(g.split(text).map(ranges).eq(g.research_split_digits(text).map(ranges)), "{text:?}");
    assert!(g.split(text).map(ranges).eq(g.split_half_digits::<true>(text).map(ranges)), "{text:?}");
}

fn verify_digit_edges(c: &CoreBPE, g: &Tokenizer, p: &IncBpeTokenizer, vocab: &str) {
    let contexts = ["", "\r\n", " ", "'", "漢", "a", "\u{0301}", "🦀", "/", "\u{200d}"];
    let runs = ["0", "12", "123", "1234", "123456789", "١", "１２", "1١23",
                "12２3", "123Ⅻ1", "1Ⅻ", "1²", "1\u{0301}2", "١2", "19🦀", "0\n1"];
    let mut count = 0;
    let mut reference_mismatches = 0;
    for a in contexts {
        for digits in runs {
            for b in contexts {
                let text = format!("{a}{digits}{b}");
                check_digit_pieces(g, &text);
                let gold = g.encode(text.as_str());
                if gold != c.encode_ordinary(&text) { reference_mismatches += 1; }
                for arm in 13..17 {
                    assert_eq!(encode(c,g,p,&text,arm),gold,"{vocab} {arm} {text:?}");
                }
                count += 1;
            }
        }
    }
    println!("DIGIT_CHECK,{vocab},{count},{reference_mismatches}");
}


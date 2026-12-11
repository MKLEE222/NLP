"""Install the four matched benchmark arms in the pinned sources."""
from pathlib import Path
import sys

work, source = map(Path, sys.argv[1:])

def edit(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old, new)

p = work / "source/rust-gems/crates/bpe-openai/src/lib.rs"
s = p.read_text()
s = edit(s, "    pub fn split_half<'a>(&'a self,text:&'a str)->impl Iterator<Item=&'a str> {", """    pub fn split_half<'a>(&'a self,text:&'a str)->impl Iterator<Item=&'a str> {
        self.split_half_digits::<false>(text)
    }

    // Exposed for the pinned cl100k/o200k experiment only.
    pub fn split_half_digits<'a, const DIGITS: bool>(&'a self,text:&'a str)->impl Iterator<Item=&'a str> {""")
start = s.index("    pub fn split_half_digits")
a, z = s[:start], s[start:]
z = edit(z, "            if rest.is_empty(){return None}", """            if rest.is_empty(){return None}
            if DIGITS {
                if let Some(end) = research_digit_endpoint(rest) {
                    let (piece, suffix) = rest.split_at(end);
                    rest = suffix;
                    return Some(piece);
                }
            }""")
s = a + z
s = edit(s, "        Splits {", """        self.split_digits::<false>(text)
    }

    fn split_digits<'a, const DIGITS: bool>(&'a self, text: &'a str) -> impl Iterator<Item = &'a str> {
        Splits::<DIGITS> {""")
s = edit(s, "struct Splits<'a>", "struct Splits<'a, const DIGITS: bool>")
s = edit(s, "impl<'a> Iterator for Splits<'a>", "impl<'a, const DIGITS: bool> Iterator for Splits<'a, DIGITS>")
s = edit(s, "        let input = Input::new(&self.text[self.last..]).anchored(Anchored::Yes);", """        if DIGITS {
            if let Some(length) = research_digit_endpoint(&self.text[self.last..]) {
                let start = self.last;
                self.last += length;
                return Some(&self.text[start..self.last]);
            }
        }
        let input = Input::new(&self.text[self.last..]).anchored(Anchored::Yes);""")
i = s.index("pub fn cl100k_base()")
s = s[:i] + (source / "digits.inc.rs").read_text() + s[i:]
p.write_text(s)

p = work / "probe/src/main.rs"
s = p.read_text()
s = edit(s, "const MODES: [&str; 15]", "const MODES: [&str; 17]")
s = edit(s, '"lean_split","lean_half"];', '"lean_split","lean_half","digit_split","digit_half"];')
s = edit(s, "        13 => lean::<false>", """        15 => digit_encode::<false>(c,g,p,text),
        16 => digit_encode::<true>(c,g,p,text),
        13 => lean::<false>""")
i = s.index("fn half_flat")
s = s[:i] + (source / "bench.inc.rs").read_text() + s[i:]
s = edit(s, "    verify(&c,g,&paper,vocab);", "    verify(&c,g,&paper,vocab);\n    verify_digit_edges(&c,g,&paper,vocab);")
s = edit(s, '        println!("DOC,{vocab},{name},{}",gold.len());', '''        check_digit_pieces(g, &text);
        let pieces = g.split(&text);
        let (mut count, mut eligible, mut bypass, mut bytes, mut declined) = (0, 0, 0, 0, 0);
        for piece in pieces {
            let offset = piece.as_ptr() as usize - text.as_ptr() as usize;
            if piece.as_bytes()[0].is_ascii_digit() {
                eligible += 1;
                if let Some(end) = bpe_openai::research_digit_endpoint(&text[offset..]) {
                    bypass += 1;
                    bytes += end;
                } else {
                    declined += 1;
                }
            }
            count += 1;
        }
        println!("DIGITS,{vocab},{name},{},{count},{eligible},{bypass},{bytes},{declined}",text.len());
        println!("DOC,{vocab},{name},{}",gold.len());''')
i = s.index("            let front_first=")
j = s.index("            for i in", i)
s = s[:i] + '''            let mut front_order = [0,1,2,3];
            for i in (1..front_order.len()).rev() { front_order.swap(i,xor(&mut seed)%(i+1)); }
            for arm in front_order {
                let now=Instant::now();
                for _ in 0..reps { digit_front(g,black_box(&text),arm); }
                println!("FRONT,{vocab},{name},{round},{arm},{}",now.elapsed().as_nanos()/reps as u128);
            }
            let mut order = [0,1,9,13,14,15,16];
''' + s[j:]
p.write_text(s)

from pathlib import Path
import sys

work, source = map(Path, sys.argv[1:])
p = work / "source/rust-gems/crates/bpe-openai/src/lib.rs"
s = p.read_text().replace("let (pats, lookahead): (Vec<_>, _)", "let (pats, lookahead): (Vec<_>, Vec<bool>)")
needle = "        let pre = Some(Pretokenizer::new_lookahead(patterns)?);"
assert s.count(needle) == 1
s = s.replace(needle, """        if let Some(panel) = std::env::var_os("BPE_BATCH_PANEL") {
            let (pats, flags): (Vec<_>, Vec<bool>) = patterns.iter().copied().unzip();
            let regex = Regex::new_many(&pats)?;
            shared_batch::run(&pats, &regex, &flags, &bpe, std::path::Path::new(&panel));
        }
""" + needle)
p.write_text(s + (source / "batch.inc.rs").read_text())
p = work / "probe/src/main.rs"
s = p.read_text()
needle = "    let paper = paper_model(&c);"
assert s.count(needle) == 1
p.write_text(s.replace(needle, "    if std::env::var_os(\"BPE_BATCH_PANEL\").is_some() { return; }\n" + needle))

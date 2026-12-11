from pathlib import Path
import sys

work, source = map(Path, sys.argv[1:])
p = work / "source/rust-gems/crates/bpe-openai/src/lib.rs"
s = p.read_text().replace("let (pats, lookahead): (Vec<_>, _)", "let (pats, lookahead): (Vec<_>, Vec<bool>)")
point = "        let pat = Regex::new_many(&pats)?;"
assert s.count(point) == 1
s = s.replace(point, point + """
        if let Some(panel) = std::env::var_os("BPE_SHARED_SCAN_PANEL") {
            shared_scan_audit::run(&pats, &pat, &lookahead, std::path::Path::new(&panel));
        }""")
p.write_text(s + (source / "audit.inc.rs").read_text())

p = work / "probe/src/main.rs"
s = p.read_text()
point = "    let paper = paper_model(&c);"
assert s.count(point) == 1
p.write_text(s.replace(point, """
    if std::env::var_os("BPE_SHARED_SCAN_PANEL").is_some() { return; }
""" + point))

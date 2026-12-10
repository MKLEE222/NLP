from pathlib import Path
import sys
w=Path(sys.argv[1]); here=Path(__file__).parent
p=w/'source/mtc/src/eager.rs'
s=p.read_text();tag='// Exact comparator at a drain point'
p.write_text(s.split(tag)[0]+(here/'state.inc.rs').read_text())
p=w/'probe/src/main.rs'
s=p.read_text()
if 'include!("replay.inc.rs");' not in s:
 s=s.replace('fn main() {','include!("replay.inc.rs");\n\nfn main() {')
 s=s.replace('    verify(&c,g,&paper,vocab);','    if std::env::var_os("EAGER_EDIT").is_some() {replay(&paper,dir);return;}\n    verify(&c,g,&paper,vocab);')
p.write_text(s)
(w/'probe/src/replay.inc.rs').write_bytes((here/'replay.inc.rs').read_bytes())

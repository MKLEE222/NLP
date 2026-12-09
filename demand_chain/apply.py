"""Apply research-only extension to the pinned, vendored ICML crate once."""
import sys
from pathlib import Path
base=Path(__file__).resolve().parent
src=Path(sys.argv[1])/'src'
def append(p, extra):
    s=p.read_text()
    if extra not in s: p.write_text(s+'\n'+extra)
append(src/'inc_bpe.rs',(base/'kernel.inc.rs').read_text())
append(src/'lib.rs','pub use inc_bpe::DemandScratch;\n')

p=src/'inc_bpe.rs'
s=p.read_text()
if 'history_guards: Vec<u8>' not in s:
    a='    pub(crate) trees: SufSucCentroidTrees,\n'
    b='        Self {\n            dict,\n'
    c='            trees,\n        }\n    }\n'
    assert all(s.count(x)==1 for x in (a,b,c))
    s=s.replace(a,a+'    history_guards: Vec<u8>,\n')
    s=s.replace(b,'        let mut result = Self {\n            dict,\n')
    s=s.replace(c,'            trees,\n            history_guards: Vec::new(),\n        };\n        result.history_guards = result.build_history_guards();\n        result\n    }\n')
    p.write_text(s)

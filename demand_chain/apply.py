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

p=src/'eager.rs'
s=p.read_text()
a='    pub fn feed(&mut self, token_id: TokenId) {'
b='            self.maintain_frontier();\n            self.pop_prefix_removed_nodes();'
assert s.count(a)==1 and s.count(b)==1
s=s.replace(a,'''    pub fn feed(&mut self, token_id: TokenId) {
        self.research_feed::<false>(token_id);
    }

    pub fn research_cleanup(&mut self) { self.pop_prefix_removed_nodes(); }

    pub fn research_feed<const DEFER: bool>(&mut self, token_id: TokenId) {''')
s=s.replace(b,'            self.maintain_frontier();\n            if !DEFER { self.pop_prefix_removed_nodes(); }')
p.write_text(s)

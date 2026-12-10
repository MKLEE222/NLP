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

append(src/'lib.rs','pub use inc_bpe::BlockPayload;\n')

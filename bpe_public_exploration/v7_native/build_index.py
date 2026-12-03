"""Apply two exact edits to a clean, pinned tiktoken checkout for the research build."""
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
target = root / "src/py.rs"
text = target.read_text()
anchor = "    m.add_class::<CoreBPE>()?;"
if text.count(anchor) != 1:
    raise ValueError("Unexpected PyO3 module layout")
target.write_text(text.replace(anchor, anchor + "\n    m.add_class::<EditIndex>()?;")
                  + '\ninclude!("edit_index.rs");\n')
shutil.copyfile(Path(__file__).with_name("edit_index.rs"), root / "src/edit_index.rs")

import re
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text()
lines = text.splitlines()
label = re.compile(r"^([0-9a-f]+) <(.*)>:$")
blocks = {}
for line in lines:
    m = label.match(line)
    if m:
        address = m[1]
        blocks[address] = (m[2], [])
    elif blocks and line.strip():
        blocks[address][1].append(line)
entries = [v for v in blocks.values() if v[0].endswith("shared_batch::time_recognized_scalar")]
assert len(entries) == 1, [v[0] for v in entries]
calls = []
for line in entries[0][1]:
    m = re.search(r"\bcall\w*\s+([0-9a-f]+) <[^>]*pair_raw", line)
    if m:
        calls.append(blocks[m[1].lstrip("0").zfill(16)])
assert len(calls) == 1, len(calls)
callee = calls[0][1]
jumps = sum(re.search(r"\bj(?!mp)\w*\s", x) is not None for x in callee)
loads = sum(re.search(r"\bmovzwl\b", x) is not None for x in callee)
print("PAIR_ASM", "recognized_scalar_to_pair_raw", "conditional_jumps", jumps, "u16_loads", loads)
print("\n".join(x for x in callee if re.search(r"\bmovzwl\b", x)))

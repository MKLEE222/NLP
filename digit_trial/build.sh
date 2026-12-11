#!/usr/bin/env bash
set -euo pipefail
# Reuse the frozen corpus harness dependency materialization, inserting the
# original stage-2 frontend and CLI before the single release build.
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
python3 - <<'PY'
from pathlib import Path
p=Path("bpe_router_loop/build.sh")
s=p.read_text()
needle="cargo +1.100.1 build"
assert s.count(needle)==1
s=s.replace(needle,'''cp "$base/endpoint_confirm/original.rs" "$work/probe/src/main.rs"
patch -s -d "$work/probe" -p1 < "$base/endpoint_confirm/stage2.patch"
patch -s -d "$work/source/rust-gems/crates/bpe-openai" -p1 < "$base/endpoint_confirm/frontend.patch"
python3 "$base/endpoint_confirm/extend.py" "$work/probe/src/main.rs"
python3 "$base/digit_trial/prepare.py" "$work" "$base/digit_trial"
'''+needle)
Path("bpe_router_loop/digit-build.generated.sh").write_text(s)
PY
bash bpe_router_loop/digit-build.generated.sh "$1"

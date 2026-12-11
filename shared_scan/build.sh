#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
python3 - <<'PY'
from pathlib import Path
s = Path("digit_trial/build.sh").read_text()
needle = 'python3 "$base/digit_trial/prepare.py" "$work" "$base/digit_trial"'
assert s.count(needle) == 1
s = s.replace(needle, needle + '\npython3 "$base/shared_scan/install.py" "$work" "$base/shared_scan"')
s = s.replace('digit-build.generated.sh', 'shared-scan-build.generated.sh')
Path("shared_scan/build.generated.sh").write_text(s)
PY
bash shared_scan/build.generated.sh "$1"

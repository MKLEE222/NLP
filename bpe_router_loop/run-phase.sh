#!/usr/bin/env bash
set -euo pipefail
base=$(cd "$(dirname "$0")" && pwd)
phase=$1
replica=$2
bundle=$3
work=$4
sha=$5
selection=${6:-}
mkdir -p "$work"/{docs,results}
(cd "$bundle" && sha256sum -c SHA256SUMS)
python3 "$base/panel.py" "$phase" "$work/cache" "$work/docs" --manifest "$base/$phase.json"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
case "$phase-$replica" in
  calibration-1) rounds=5; seed=431 ;;
  calibration-2) rounds=5; seed=673 ;;
  confirmation-1) rounds=7; seed=503 ;;
  confirmation-2) rounds=7; seed=839 ;;
  *) exit 2 ;;
esac
grep -m1 'model name' /proc/cpuinfo > "$work/results/$phase-$replica.cpu"
for v in cl100k_base o200k_base; do
  opts=()
  if [[ "$phase" == confirmation ]]; then
    opts=(--selection "$selection" --sha "$sha")
  fi
  modes=$(python3 "$base/policy.py" modes "$v" "${opts[@]}")
  timeout 360 taskset -c "$cpu" "$bundle/bpe-router" "$v" "$bundle" "$work/docs" "$seed" "$rounds" "$modes" \
    > "$work/results/$phase-$replica-$v.csv"
done

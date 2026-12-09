#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(realpath -m "$1"); docs=$2; out=$3; seed=${4:-401}
mkdir -p "$out"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
modes=tiktoken,rust_gems,direct,memo_vec,fused,fused_span,memo_span,all_map,flat_fused,icml,icml_flat,byte_eager,byte_demand
for v in cl100k_base o200k_base; do
    taskset -c "$cpu" "$work/probe/target/release/bpe-boundary-baseline" "$v" "$work/bundle" "$docs" "$seed" 5 "$modes" > "$out/$v.csv"
done

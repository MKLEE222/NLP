#!/usr/bin/env bash
set -euo pipefail
# Inputs: writable work dir, archives dir, editing-traces/sequential_traces,
# FLORES language files, and one permitted CPU number. No notebook execution.
base=$(cd "$(dirname "$0")" && pwd)
work=$(realpath -m "$1")
archives=$2
traces=$3
flores=$4
cpu=$5
mkdir -p "$work"/{source,docs,ranks,results}
for spec in \
  'tiktoken openai/tiktoken 79dc2c0533685b893616c78160b5d9e40876e724' \
  'rust-gems github/rust-gems f8f43ad7e7684dc70575b105e03fb01e3832d28c' \
  'mtc ModelTC/mtc-inc-bpe 6fcbe980ebb77c0e840169eefe9a368fae547bab'; do
  read -r name repo sha <<<"$spec"
  mkdir -p "$work/source/$name"
  curl -fsSL "https://codeload.github.com/$repo/tar.gz/$sha" |
    tar -xz -C "$work/source/$name" --strip-components=1
done
cat "$base/fused.inc.rs" >> "$work/source/rust-gems/crates/bpe/src/byte_pair_encoding.rs"
cat "$base/../bpe_router_loop/budget.inc.rs" >> "$work/source/rust-gems/crates/bpe/src/byte_pair_encoding.rs"
cp -R "$base/probe" "$work/"
cp "$base/"*.pattern "$work/"
for v in cl100k_base o200k_base; do
  gzip -dc "$work/source/rust-gems/crates/bpe-openai/data/$v.tiktoken.gz" > "$work/ranks/$v"
done
python3 "$base/prepare.py" "$archives" "$traces" "$flores" "$work/docs" "$work/documents.json"
cmp "$base/documents.json" "$work/documents.json"
cargo build --locked --release --manifest-path "$work/probe/Cargo.toml"
bin="$work/probe/target/release/bpe-boundary-baseline"
mkdir -p "$work/confirmation"
for f in "$work"/docs/confirmation*; do ln -sfn "$f" "$work/confirmation/"; done
for seed in 609 104; do
  for v in cl100k_base o200k_base; do
    taskset -c "$cpu" "$bin" "$v" "$work" "$work/confirmation" "$seed" 7 \
      > "$work/results/$v.$seed.csv" 2> "$work/results/$v.$seed.err"
  done
done
for v in cl100k_base o200k_base; do
  taskset -c "$cpu" "$bin" "$v" "$work" "$work/docs" 481 5 \
    > "$work/results/$v.481.csv" 2> "$work/results/$v.481.err"
done
python3 "$base/summarize.py" "$work/results/"*.csv --out "$work/summary.json"

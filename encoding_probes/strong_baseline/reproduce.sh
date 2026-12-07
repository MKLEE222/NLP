#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
work=$(realpath -m "$1")
cpu=${2:-2}
mkdir -p "$work"/{source,ranks,flores,results}
for spec in \
  'tiktoken https://github.com/openai/tiktoken.git 79dc2c0533685b893616c78160b5d9e40876e724' \
  'rust-gems https://github.com/github/rust-gems.git f8f43ad7e7684dc70575b105e03fb01e3832d28c'; do
  read -r name url sha <<<"$spec"
  git init -q "$work/source/$name"
  git -C "$work/source/$name" fetch --quiet --depth=1 "$url" "$sha"
  git -C "$work/source/$name" checkout --quiet --detach FETCH_HEAD
done
cp -R "$here/probe" "$work/"
cp "$here/"*.pattern "$work/"
for lang in eng_Latn zho_Hans jpn_Jpan arb_Arab; do
  curl -fsSL "https://huggingface.co/datasets/DGME/FLORES-200/resolve/3cb4c84/devtest/$lang.devtest" \
    -o "$work/flores/$lang"
done
for v in cl100k_base o200k_base; do
  gzip -dc "$work/source/rust-gems/crates/bpe-openai/data/$v.tiktoken.gz" > "$work/ranks/$v"
done
(cd "$work" && sha256sum -c "$here/inputs.sha256")
tar -xJf "$repo/encoding_probes/static_cut/local_probes.tar.xz" -C "$work" cut_program.py
# Install regex into the selected Python environment before running.
PYTHONPATH="$work" python "$here/build_ranks.py" "$work/ranks"
python "$repo/encoding_probes/packed_cut_state/derive.py" "$work/probe/cpp/packed.cc"
g++ -std=c++20 -O3 -DNDEBUG -include memory -c "$work/probe/cpp/bridge.cc" -o "$work/probe/cpp/bridge.o"
ar rcs "$work/probe/cpp/libcut.a" "$work/probe/cpp/bridge.o"
cargo build --locked --release --manifest-path "$work/probe/Cargo.toml"
bin="$work/probe/target/release/bpe-boundary-baseline"
for v in cl100k_base o200k_base; do
  for seed in 104 233 609; do
    taskset -c "$cpu" "$bin" "$v" "$work" "$seed" \
      > "$work/results/$v.$seed.csv" 2> "$work/results/$v.$seed.stats"
    taskset -c "$cpu" "$bin" "$v" "$work" "$seed" bins \
      > "$work/results/$v.$seed.bins.csv"
  done
done
python "$here/probe/summarize.py" "$work/results" > "$work/results/summary.json"
python "$here/probe/summarize_bins.py" "$work/results" > "$work/results/bins_summary.json"

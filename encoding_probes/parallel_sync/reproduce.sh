#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
sb="$repo/encoding_probes/strong_baseline"
work=$(realpath -m "$1")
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
cp "$sb/"*.pattern "$work/"

for lang in eng_Latn zho_Hans jpn_Jpan arb_Arab; do
  curl -fsSL "https://huggingface.co/datasets/DGME/FLORES-200/resolve/3cb4c84/devtest/$lang.devtest" \
    -o "$work/flores/$lang"
done

for v in cl100k_base o200k_base; do
  gzip -dc "$work/source/rust-gems/crates/bpe-openai/data/$v.tiktoken.gz" > "$work/ranks/$v"
done

(cd "$work" && sha256sum -c "$sb/inputs.sha256")

cargo build --locked --release --manifest-path "$work/probe/Cargo.toml"
bin="$work/probe/target/release/bpe-boundary-baseline"

echo "Detected vCPUs: $(nproc)"
for v in cl100k_base o200k_base; do
  for seed in 104 233 609; do
    # Multi-thread scaling benchmark: allow all cores (do NOT pin all 4 threads to 1 core!)
    "$bin" "$v" "$work" "$seed" parallel \
      > "$work/results/$v.$seed.parallel.csv" 2> "$work/results/$v.$seed.parallel.stats"
    # Single-thread Stateless CDC benchmark: pin to CPU 0 if taskset is available
    if command -v taskset >/dev/null 2>&1; then
      taskset -c 0 "$bin" "$v" "$work" "$seed" cdc \
        > "$work/results/$v.$seed.cdc.csv" 2> "$work/results/$v.$seed.cdc.stats"
    else
      "$bin" "$v" "$work" "$seed" cdc \
        > "$work/results/$v.$seed.cdc.csv" 2> "$work/results/$v.$seed.cdc.stats"
    fi
  done
done

python3 "$here/summarize.py" "$work/results" > "$work/results/summary.json"
cat "$work/results/summary.json"

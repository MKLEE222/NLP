#!/usr/bin/env bash
set -euo pipefail
base=$(cd "$(dirname "$0")/.." && pwd)
work=$(realpath -m "$1")
mkdir -p "$work"/{source,bundle/ranks}
for spec in \
  'tiktoken openai/tiktoken 79dc2c0533685b893616c78160b5d9e40876e724' \
  'rust-gems github/rust-gems f8f43ad7e7684dc70575b105e03fb01e3832d28c' \
  'mtc ModelTC/mtc-inc-bpe 6fcbe980ebb77c0e840169eefe9a368fae547bab'; do
  read -r name repo sha <<<"$spec"
  mkdir -p "$work/source/$name"
  curl -fsSL --retry 2 --max-time 90 "https://codeload.github.com/$repo/tar.gz/$sha" |
    tar -xz -C "$work/source/$name" --strip-components=1
done
patch -s -d "$work/source/rust-gems/crates/bpe-openai" -p1 < "$base/endpoint_confirm/frontend.patch"
cat "$base/native_critical_path/fused.inc.rs" "$base/bpe_router_loop/budget.inc.rs" \
  >> "$work/source/rust-gems/crates/bpe/src/byte_pair_encoding.rs"
cp -R "$work/source/mtc" "$work/source/pristine"
(cd "$work/source/pristine" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$work/upstream.sha256"
python3 "$base/demand_chain/apply.py" "$work/source/mtc"
cp -R "$base/native_critical_path/probe" "$work/"
cp "$base/demand_chain/front.inc.rs" "$work/probe/src/"
python3 "$base/quotient_regime/install.py" "$work" "$base/quotient_regime"
cp "$base/native_critical_path/"*.pattern "$work/bundle/"
for v in cl100k_base o200k_base; do
  gzip -dc "$work/source/rust-gems/crates/bpe-openai/data/$v.tiktoken.gz" > "$work/bundle/ranks/$v"
done
python3 "$base/dag/build.py" "$work"
python3 "$base/g0/pristine.py" "$work"
python3 "$base/cost/profile.py" "$work"
cargo +1.100.1 build --locked --release --manifest-path "$work/probe/Cargo.toml"
(cd "$work/source/pristine" && sha256sum --check --quiet ../../upstream.sha256)
sha256sum "$work/upstream.sha256"
cp "$work/probe/target/release/bpe-boundary-baseline" "$work/bundle/bpe-router"
strip "$work/bundle/bpe-router"
(cd "$work/bundle" && sha256sum bpe-router *.pattern ranks/* > SHA256SUMS)
tar -czf "$work/native-bundle.tar.gz" -C "$work/bundle" .

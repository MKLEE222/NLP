"""Inject quotient_dfa, FastEagerScratch, seeded_backtrack, and operators into pinned workspace."""
from pathlib import Path
import sys

work, source = map(Path, sys.argv[1:3])


def patch_once(path: Path, old: str, new: str) -> None:
    s = path.read_text(encoding="utf-8")
    if s.count(old) != 1:
        raise ValueError(f"Expected 1 occurrence in {path}, found {s.count(old)} for:\n{old}")
    path.write_text(s.replace(old, new), encoding="utf-8", newline="\n")


# 1. mtc-inc-bpe: FastEagerScratch + research_bytes_fast
inc_bpe = work / "source/mtc/src/inc_bpe.rs"
inc_bpe.write_text(
    inc_bpe.read_text(encoding="utf-8") + "\n" + (source / "kernel_fast.inc.rs").read_text(encoding="utf-8"),
    encoding="utf-8",
    newline="\n",
)
mtc_lib = work / "source/mtc/src/lib.rs"
mtc_lib.write_text(
    mtc_lib.read_text(encoding="utf-8") + "\npub use inc_bpe::{AdaptiveKernel, FastEagerScratch};\n",
    encoding="utf-8",
    newline="\n",
)

# 2. rust-gems/crates/bpe: research_append_seeded_budgeted
bpe_rs = work / "source/rust-gems/crates/bpe/src/byte_pair_encoding.rs"
bpe_rs.write_text(
    bpe_rs.read_text(encoding="utf-8") + "\n" + (source / "seeded_backtrack.inc.rs").read_text(encoding="utf-8"),
    encoding="utf-8",
    newline="\n",
)

# 3. rust-gems/crates/bpe-openai: record_patterns + quotient_dfa module
openai_lib = work / "source/rust-gems/crates/bpe-openai/src/lib.rs"
patch_once(
    openai_lib,
    "        let pre = Some(Pretokenizer::new_lookahead(patterns)?);",
    "        quotient_dfa::record_patterns(patterns);\n        let pre = Some(Pretokenizer::new_lookahead(patterns)?);",
)
openai_lib.write_text(
    openai_lib.read_text(encoding="utf-8") + "\n" + (source / "quotient_dfa.inc.rs").read_text(encoding="utf-8"),
    encoding="utf-8",
    newline="\n",
)

# 4. probe/src/main.rs: copy operators.inc.rs and dispatch BPE_QUOTIENT_SUITE
(work / "probe/src/operators.inc.rs").write_text(
    (source / "operators.inc.rs").read_text(encoding="utf-8"),
    encoding="utf-8",
    newline="\n",
)
main_rs = work / "probe/src/main.rs"
patch_once(
    main_rs,
    'include!("front.inc.rs");',
    'include!("front.inc.rs");\ninclude!("operators.inc.rs");',
)
patch_once(
    main_rs,
    "    let pat = std::fs::read_to_string(root.join(format!(\"{vocab}.pattern\"))).unwrap();",
    """    if let Ok(suite) = std::env::var("BPE_QUOTIENT_SUITE") {
        quotient_ops::run_suite(vocab, root, dir, seed, rounds, &suite);
        return;
    }
    let pat = std::fs::read_to_string(root.join(format!("{vocab}.pattern"))).unwrap();""",
)
print("Successfully installed quotient_regime hooks.")

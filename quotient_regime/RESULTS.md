# Quotient-Regime & Stratified Representation Operators — Held-Out Confirmation Results

- **Actions Run:** [48778020206](https://github.com/MKLEE222/NLP/actions/runs/48778020206) (`build`, `benchmark (401)`, `benchmark (973)`, and `report` all succeeded)
- **Branch / Commit:** `bpe-quotient-regime-operators` (`7e3bdd6d20a13cef6f2bde8c7d5a142745fda3a1`)
- **Hardware / Isolation:** GitHub Actions `ubuntu-24.04`, Rust `1.100.1` (`lto="thin"`, `codegen-units=1`), single pinned CPU via `taskset`, two independent runner seeds (`401` and `973`), within-round randomized arm ordering (`7` calibration rounds, `9` confirmation rounds).

## 1. Static Automaton & Stratified Vocabulary Verification

| Vocab | Raw states | Live states | Min Mealy states | Byte classes | `DenseA` bytes | `Quotient` bytes | Compression (`A/Q`) | `ArenaVocab` bytes | Adversarial strings / raw checks / non-canon |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `cl100k_base` | 1,600 | 1,597 | 1,507 | 110 | 2,003,324 | 773,860 | 2.59× | 3,642,229 | 2,011 / 53,627 / 0 |
| `o200k_base` | 2,738 | 2,735 | 1,940 | 126 | 3,231,480 | 995,989 | 3.24× | 7,159,447 | 2,011 / 57,019 / 0 |

All `2,011` adversarial/synthetic strings (`a猫亚洲AVx`, `HK` EOF witnesses, `\u{4dc0}`, `\0`, multi-byte UTF-8, lookahead whitespace) and all `92` natural corpus documents × `2` vocabularies (`184` doc-vocab cells) passed 100% raw-endpoint, pattern-ID, pretoken-partition, and complete `Vec<u32>` ID parity checks across every arm (`0` mismatches).

## 2. Calibration Selection & Falsified Hypotheses (Disjoint `24`-Doc Calibration Panel)

| Vocab | Candidate | Worst cohort median vs `dense_a_eager` | Mean cohort median vs `dense_a_eager` |
|---|---|---:|---:|
| `cl100k_base` | `q123_sentinel` | **1.064×** | **1.289×** |
| `cl100k_base` | `q123_smooth_ascii` | 0.581× | 1.042× |
| `cl100k_base` | `q123_smooth_all` | 0.555× | 1.046× |
| `cl100k_base` | `q1c_sentinel` | 1.052× | 1.198× |
| `cl100k_base` | `q1c_smooth_ascii` | 0.578× | 1.063× |
| `o200k_base` | `q123_sentinel` | **1.041×** | **1.307×** |
| `o200k_base` | `q123_smooth_ascii` | 0.811× | 1.098× |
| `o200k_base` | `q123_smooth_all` | 0.702× | 1.083× |
| `o200k_base` | `q1c_sentinel` | 0.992× | 1.206× |
| `o200k_base` | `q1c_smooth_ascii` | 0.755× | 1.090× |

**Frozen Selection:** `q123_sentinel` (`Q1_pure` Quotient Transducer + `Q2` Stratified `ArenaVocab` / Miss-Memo / Theorems 3a–3b + `Q3` Sentinel `K_eager_star` Theorem 4) won calibration cleanly for both vocabularies and is frozen prior to held-out evaluation.

Two explicit negative findings from calibration:
1. Speculative `G2` + `t1`-seeded `L`-bounded backtracking (`q123_smooth_*`) regressed heavily on multi-token pieces whose leading byte is `< 0x80` (notably leading-space Arabic/multilingual pieces such as `" ..."` where `b0 == 0x20 < 0x80`), invoking a second AC pass (`rust-gems`) before falling back to `K_eager_star`.
2. Absorbing-state SWAR coasting (`Q1_coast`) slightly accelerated isolated English frontend scans (`1.075–1.102×` vs `1.008–1.082×`), yet slowed end-to-end execution (`1.198–1.206×` vs `1.289–1.307×`) due to extra branch/loop state in `scan_raw`.

## 3. Held-Out Multi-Cohort Confirmation (`136 / 136` File Wins Across Both Runners)

Controls: `tiktoken`, `rust_gems`, `flat_fused`, `byte_eager`, `dense_a_bt` (prior `shared_batch` `A`), and `dense_a_eager` (strengthened composite control combining `DenseA` + `1024`-slot flat cache + `c.encoder` + `byte_eager`). Ratios $> 1.0\times$ favor our frozen operator (`P95 slow < 1.0\times` means even the slowest 95th-percentile file was faster than every tested control).

| Vocab | Held-out Cohort | n | Frozen arm | vs Best control | Wins | P95 slow | vs `DenseA+Eager` | vs `DenseA+BT` | `Q1` only | `Q12/Q1` | `Q123/Q12` | Runner medians (`401 / 973`) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `cl100k_base` | `confirmation_arb_Arab` | 4 | `q123_sentinel` | **1.278×** | 4/4 | 0.790× | 1.278× | 2.342× | 1.169× | 1.034× | 1.052× | 1.284× / 1.283× |
| `cl100k_base` | `confirmation_eng_Latn` | 4 | `q123_sentinel` | **1.605×** | 4/4 | 0.633× | 1.651× | 1.648× | 1.348× | 1.199× | 1.017× | 1.598× / 1.607× |
| `cl100k_base` | `confirmation_jpn_Jpan` | 4 | `q123_sentinel` | **1.065×** | 4/4 | 0.960× | 1.065× | 1.849× | 0.993× | 1.039× | 1.034× | 1.059× / 1.071× |
| `cl100k_base` | `confirmation_project` | 8 | `q123_sentinel` | **1.390×** | 8/8 | 0.755× | 1.390× | 1.542× | 1.203× | 1.122× | 1.012× | 1.401× / 1.381× |
| `cl100k_base` | `confirmation_zho_Hans` | 4 | `q123_sentinel` | **1.112×** | 4/4 | 0.917× | 1.112× | 1.648× | 1.042× | 1.041× | 1.026× | 1.109× / 1.115× |
| `cl100k_base` | `fresh_arb_Arab` | 4 | `q123_sentinel` | **1.266×** | 4/4 | 0.805× | 1.266× | 2.331× | 1.174× | 1.037× | 1.051× | 1.262× / 1.268× |
| `cl100k_base` | `fresh_eng_Latn` | 4 | `q123_sentinel` | **1.635×** | 4/4 | 0.639× | 1.643× | 1.653× | 1.387× | 1.176× | 1.011× | 1.641× / 1.629× |
| `cl100k_base` | `fresh_jpn_Jpan` | 4 | `q123_sentinel` | **1.065×** | 4/4 | 0.943× | 1.065× | 1.867× | 1.008× | 1.036× | 1.030× | 1.058× / 1.073× |
| `cl100k_base` | `fresh_zho_Hans` | 4 | `q123_sentinel` | **1.125×** | 4/4 | 0.917× | 1.125× | 1.611× | 1.057× | 1.045× | 1.019× | 1.135× / 1.114× |
| `cl100k_base` | `gutenberg` | 16 | `q123_sentinel` | **1.725×** | 16/16 | 0.626× | 1.748× | 1.733× | 1.375× | 1.226× | 1.024× | 1.710× / 1.739× |
| `cl100k_base` | `wtq_tables` | 12 | `q123_sentinel` | **1.525×** | 12/12 | 0.829× | 1.525× | 2.030× | 1.277× | 1.129× | 1.015× | 1.535× / 1.527× |
| `o200k_base` | `confirmation_arb_Arab` | 4 | `q123_sentinel` | **1.287×** | 4/4 | 0.793× | 1.287× | 2.005× | 1.179× | 1.062× | 1.023× | 1.273× / 1.299× |
| `o200k_base` | `confirmation_eng_Latn` | 4 | `q123_sentinel` | **1.658×** | 4/4 | 0.625× | 1.696× | 1.715× | 1.386× | 1.193× | 1.018× | 1.649× / 1.660× |
| `o200k_base` | `confirmation_jpn_Jpan` | 4 | `q123_sentinel` | **1.049×** | 4/4 | 0.976× | 1.049× | 1.686× | 1.016× | 1.025× | 1.005× | 1.048× / 1.052× |
| `o200k_base` | `confirmation_project` | 8 | `q123_sentinel` | **1.414×** | 8/8 | 0.731× | 1.414× | 1.642× | 1.218× | 1.142× | 1.017× | 1.420× / 1.408× |
| `o200k_base` | `confirmation_zho_Hans` | 4 | `q123_sentinel` | **1.093×** | 4/4 | 0.946× | 1.093× | 1.462× | 1.048× | 1.031× | 1.010× | 1.088× / 1.097× |
| `o200k_base` | `fresh_arb_Arab` | 4 | `q123_sentinel` | **1.272×** | 4/4 | 0.794× | 1.272× | 1.990× | 1.174× | 1.065× | 1.022× | 1.278× / 1.272× |
| `o200k_base` | `fresh_eng_Latn` | 4 | `q123_sentinel` | **1.676×** | 4/4 | 0.628× | 1.698× | 1.699× | 1.372× | 1.198× | 1.017× | 1.660× / 1.691× |
| `o200k_base` | `fresh_jpn_Jpan` | 4 | `q123_sentinel` | **1.051×** | 4/4 | 0.961× | 1.051× | 1.667× | 1.021× | 1.024× | 1.006× | 1.048× / 1.054× |
| `o200k_base` | `fresh_zho_Hans` | 4 | `q123_sentinel` | **1.091×** | 4/4 | 0.954× | 1.091× | 1.381× | 1.059× | 1.028× | 1.000× | 1.093× / 1.090× |
| `o200k_base` | `gutenberg` | 16 | `q123_sentinel` | **1.740×** | 16/16 | 0.619× | 1.757× | 1.805× | 1.383× | 1.234× | 1.030× | 1.741× / 1.730× |
| `o200k_base` | `wtq_tables` | 12 | `q123_sentinel` | **1.525×** | 12/12 | 0.810× | 1.525× | 2.098× | 1.278× | 1.135× | 1.008× | 1.525× / 1.525× |

## 4. Cache-Forced-OFF Held-Out Contrast & Scope Boundaries

Even with piece memoization completely disabled (`nc_*` arms), `nc_q123_sentinel` beats `nc_dense_a_eager` across every cohort (`1.040×–1.574×`), proving the speedups are structural rather than cache-driven:
- `cl100k_base`: `gutenberg 1.558×`, `eng_Latn 1.524–1.543×`, `wtq_tables 1.470×`, `project 1.317×`, `arb_Arab 1.285–1.290×`, `zho_Hans 1.121–1.143×`, `jpn_Jpan 1.073–1.075×`.
- `o200k_base`: `gutenberg 1.574×`, `eng_Latn 1.563–1.564×`, `wtq_tables 1.470×`, `project 1.350×`, `arb_Arab 1.293–1.294×`, `zho_Hans 1.080–1.097×`, `jpn_Jpan 1.040–1.041×`.

Note on isolated frontend-only measurements: in standalone pretoken-only microbenchmarks (`f_q1_pure` vs `f_dense_a`), `Q1` wins on `project` (`1.14–1.15×`), `gutenberg` (`1.08×`), and `eng_Latn` (`0.99–1.01×`), beats stock `meta::Regex::search_half` across nearly all cohorts (`1.58–2.20×` on non-CJK, `1.06–1.09×` on `zho`, `0.97×` on `jpn`), and trails `f_dense_a` in isolation on `zho`/`jpn`/`arb` (`0.81–0.94×`). End-to-end (`Q1` in Section 3), however, `Q1`'s L2-resident table (`756–973 KiB` vs `2.0–3.2 MB`) preserves L2/L3 capacity for `c.encoder` / `IncBpeTokenizer` and yields immediate end-to-end speedups (`1.17–1.39×` on `arb`/`eng`/`code`/`table`, `1.04–1.06×` on `zho`, `0.99–1.02×` on `jpn`). All timings exclude one-time vocabulary/DFA initialization.

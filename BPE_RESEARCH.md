# BPE Encoding — research scope (2026-12-07)

**Primary object: the exact BPE encoding algorithm inside a tokenizer.** Given fixed byte vocabulary/ranks D and input x, compute exactly the canonical token-ID sequence F_D(x), with the reference tie semantics. For full tokenizer claims, also preserve the actual pretokenization and special-token contract. Do not substitute an alternative segmentation objective, change ranks, retrain the vocabulary, or alter the model input contract to manufacture an advantage.

Research stays on BPE encoding. Its merge events, boundary elimination, canonical-token compatibility, competing occurrences, output representations, full-text algorithms, parallel/streaming/incremental encoding, and their complexity are legitimate perspectives on the same problem. Adjacent mathematics (automata, rewriting, algebra, compression, etc.) is a source of tools and explanations, not an invitation to expand the research object. Viewer Join/Delta, N-API transport, and rendering are separate application experiments; their bottlenecks do not dictate the encoding research direction.

No current hypothesis, representation, candidate, or branch is the privileged main line. In particular do not commit to double-axis factorization, rectangle compression, periodic dynamics, incremental editing, or a particular static event solver before evidence warrants it. Use established theory to understand mechanisms, derive results and open possibilities, not as a defensive novelty checklist. Aim for substantive new properties and genuinely different exact encoding algorithms. Investigate ordinary production vocabulary and realistic pretokenized pieces as well as counterexamples and stress inputs. Distinguish raw byte BPE from the entire tokenizer. Only compare algorithms under comparable output contracts; do not treat structural compression counts as measured speed.

Research is led by the user and assistant together in the active conversation. Background automation is an event observer for new experiment results and commits, not a scheduled scientific decision-maker. Neither a timer nor a new result obliges a new direction. A conversation or experiment may end with no breakthrough. Preserve evidence and negative results, do not manufacture progress, do not spend every round defending a previous hypothesis, and do not force unrelated findings into one paper. Mathematical conjectures, established results, derivations, empirical observations, and performance claims should be distinguishable.

## Existing evidence, not obligations
- [Boundary and event experiments](https://github.com/MKLEE222/NLP/tree/bpe-math-repro/math_probes)
- [Pretokenizer barrier equivalence](https://github.com/MKLEE222/NLP/tree/bpe-barrier-interval/probes)
- [Semantic rank changes and endpoint structure](https://github.com/MKLEE222/NLP/tree/bpe-semantic-endpoint-probes/structural_followup)
- [Lifted relations and residuals](https://github.com/MKLEE222/NLP/tree/bpe-lifted-relations-residuals/structural_lifted)
- [Independent block factorization](https://github.com/MKLEE222/NLP/tree/bpe-independent-block-factorization/structural_block)
- [Periodic length dynamics](https://github.com/MKLEE222/NLP/tree/bpe-periodic-length-dynamics/structural_periodic)
- [Published-kernel snapshot comparison](https://github.com/MKLEE222/NLP/tree/bpe-paper-snapshot-compare/paper_compare)
- [System-side transport holdout](https://github.com/MKLEE222/NLP/tree/bpe-typed-transport-holdout): not promoted.
- [Multi-island viewer](https://github.com/MKLEE222/NLP/actions/runs/47275444398): failed input validation, no algorithm result.

This file supersedes earlier broad research agenda language, not historical experiment protocols or results. The old bounded exploration workflow is an archived reproducibility entry point, not a continuing research mandate. No experimental baseline or other branch is changed by this scope correction.

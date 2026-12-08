# Phase1.3 wrapper robustness and separate calibration

Provisional synthetic development; all labels pending independent review. Plans committed65d00c9 before new scores. Base695fa6837e0cad31d34125b92ae723b6f4c0205d. Existing fixtures/plans/scores, app/master and normal database unchanged. MiniLM snapshot remains offline/checksum pinned; no new MiniLM weights or encoder training. The separately requested Ollama comparison is described separately.

## Frozen design and support

[Plan](PHASE1-3-PLAN.md). One conservative training-format preprocessor strips explicit SQ*/TST- framing only with complete marked reference/state tails; PAYPAL* removes only its prefix, preserving potentially useful unmarked numeric/state tails. POS, unknown layouts, nested/ambiguous framing and incomplete tails fall back to original text. No development gold spans/labels/row IDs or category lexicon in parsing. Gold cue/merchant spans are used only for retention tests/analysis, never as parser inputs. Core case, punctuation and activity words are preserved. No parser changes after results.

Same head recipe/C grid/merchant-grouped training folds as Phase1.2; both choose C10 on original576 train rows. Original raw Phase1.2 predictions reproduce exactly. Separate [calibration fixture](results/phase1-3/calibration.json):128 rows/32 new merchant groups;64 classifiable (8/class),32 opaque,32 ambiguous. Four original training formats reused equally, no calibration groups in fitting/prior development. Exact/normalized/near overlap audits all zero. Labels are agent-authored proposals. No independent annotations returned, no reviewed overlay/subset invented; no final holdout accessed/created.

One shared decision rule accepts max softmax>=threshold. Selection uses calibration only, grid0,.1,.2,.3,.4,.5,.55,.6,.65,.7,.75,.8,.85,.9,.95,.99. Qualifying policies require >=95% accepted accuracy counting excluded accepted examples as errors, and >=80% classifiable coverage. Greatest coverage, then accuracy, then lowest threshold breaks ties. Neither raw nor processed qualifies; both threshold1.01 abstain-all. Full grids retain opaque/ambiguous counts separately. Development scores never select thresholds. Softmax is not a calibrated probability claim. At >=80% calibration coverage, the best all-accepted precision is63.53% for raw (threshold.55,54/64 classifiable accepted;26 ambiguous and5 opaque false accepts) and60.67% for processed (threshold.5,54/64 accepted;28 ambiguous and7 opaque false accepts). At >=95% precision, maximum classifiable coverage is46.88% raw (30/64 at.9) and37.50% processed (24/64 at.9). Neither comes close to satisfying both requirements.

## Identical-row results

| Slice | N classifiable | Raw accuracy / macro-F1 | Processed accuracy / macro-F1 |
|---|---:|---:|---:|
| original/unseen_formats | 288 | 229/288 (79.51%) / 0.7998 | 228/288 (79.17%) / 0.7874 |
| diagnostic/novel_vocabulary | 64 | 56/64 (87.50%) / 0.8704 | 63/64 (98.44%) / 0.9843 |
| diagnostic/familiar | 64 | 61/64 (95.31%) / 0.9539 | 63/64 (98.44%) / 0.9843 |
| original/unseen_merchants | 192 | 63/192 (32.81%) / 0.3297 | 51/192 (26.56%) / 0.2748 |
| original/joint | 96 | 13/96 (13.54%) / 0.1151 | 15/96 (15.62%) / 0.1452 |

Raw argmax coverage is100% with accepted accuracy equal to accuracy; no invalid labels. Both argmax variants accept all64 opaque diagnostic rows, which are unsupported suggestions. New calibrated policies have0 classifiable coverage/accuracy/F1, accepted accuracy undefined, and abstain on all excluded rows. Neither meets the gate. The semantic improvement is conditional on these authored templates and only16 underlying matched merchant groups, not independent real-world evidence.

Both processed and raw preserve the activity cue in annotated matched examples. Unknown unseen-format text remains unchanged; retraining on less-framed text alone does not make those unknown wrappers robust. Help/harm predictions in [results.json](results/phase1-3/results.json) include full text before/after and proposed category, and paired both-correct/variant-only/neither counts. When unchanged text changes prediction, that is a head-fitting effect, not evidence of deleting its words. No useful gold cue was deliberately removed. Tests explicitly preserve bare `Route 1234 ONLINE` and fallback nested/ambiguous processor strings; marked `#` references are still an assumption that can remove a meaningful merchant identifier in unseen real text. This bounded rule must not be generalized into a production importer.

## CPU timing including preprocessing

Same M4 settings as Phase1.2:torch4 intra/inter1, BLAS1, tokenizer parallelism disabled;100 diagnostic rows×3 passes after10 warm-ups, batch1. Timer calls raw text through preprocessing (when enabled), tokenization, encoder and head, no embedding cache. Fit/scoring may cache embeddings, timing does not.

| Variant | p50 ms | p95 ms | rows/s |
|---|---:|---:|---:|
| preprocessed | 2.9261 | 3.4321 | 337.71 |
| raw | 3.1474 | 3.6155 | 315.06 |

## Rerun and evidence

From the branch, generate original fixtures per Phase1.2 instructions, then:

```bash
cd research/phase12
uv sync --locked --group dev --group model
uv run --group model ruff check .
uv run --group model pytest -q
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --group model python -m encoder_pilot.robustness --original ../phase1/generated --snapshot /tmp/ledger-phase12-minilm --output results/phase13
```

Verify the repeated output with `uv run --group model python -m encoder_pilot.phase13_verify --result results/phase13/results.json`.

Repeat to another output directory: all metrics/predictions reproduce exactly, and raw predictions match historical Phase1.2. Timings vary and are excluded from equality. [Results and calibration manifest](results/phase1-3/results.json) include groups/overlap, exact supports, all threshold grids, paired counts, source hashes, state verification and before/after examples. Existing eight-class scorer definitions preserved, with an additional all-accepted precision measure that counts accepted excluded rows as errors. No financial kind/accounting or production changes. CI tests remain weight-free.

Confirmed remaining errors: unrecognized wrapper sensitivity and inability of max-probability thresholding to separate classifiable/opaque/mixed cases at95/80. Next MiniLM experiment should independently review the calibration/diagnostic labels and test a separately frozen classifiability detector or broader independently specified wrapper invariance, rather than tune on these development outcomes. Negative calibration completes this bounded experiment; no deployment claim.

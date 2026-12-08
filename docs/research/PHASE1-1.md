# Phase 1.1 — diagnose unseen merchants before an encoder comparison

**Synthetic development evidence only. Independent human review is pending.** No encoder/LLM comparison, download, training, app integration, or final-holdout creation/access occurred. The eight-class taxonomy, Phase 1 fixtures, fitted recipe, scorer and historical scores remain unchanged.

Base `b527adc3e4166e8b7b08bcf4fa16ba34b4310111`; branch `codex/phase1-1-diagnostic`. The [plan](PHASE1-1-PLAN.md) was committed as `c31cfec` before supplemental generation/scoring. Work uses an isolated checkout and the existing separate research environment; master, production code, normal checkout and personal database are untouched.

## What the diagnostic establishes

An unfamiliar merchant brand is not sufficient to explain Phase 1's failures: the raw TF-IDF classifier gets **64/64** new brands with familiar cues correct, versus **17/64** when the activity is expressed using words absent from training. Matched inputs preserve the brand, wrapper, reference number, direction and case. They change only the activity cue, including its length/wording. This is not a claim that lexical novelty alone causes the same effect in real statements.

Read-only inspection of the original Phase 1 unseen merchants also finds **16/16 full business nouns absent from training word tokens**: Transit, Learning, Shoes, Care, Petrol, Provisions, Academy, Apparel, Bowling, Clinic, Energy, Diner, Mart, Playhouse, Bakery, Gasworks. The original split therefore combines merchant-identity and cue-vocabulary shift. Character substrings can still be familiar. This descriptive interpretation does not change any original data or score.

On opaque inputs, neither the business activity nor an eight-class category is justified. Raw TF-IDF nevertheless chooses a valid category for **64/64**; rules return invalid-in-scope Other for **64/64**, also not abstention. The unchanged threshold1.01 policy safely abstains on all opaque rows but also all classifiable rows. No new integration gate is met.

## Dataset, support and isolation

192 rows, **64 matched triplets**, only **16 underlying merchant groups**. Each of familiar, novel_vocabulary and opaque has 64 rows. Familiar and novel each have **8 proposed classifiable rows per category**. Opaque has zero classifiable gold rows; its 8/class intended sampling strata are metadata only, never scored as category labels. Each category/condition uses every one of four wrappers twice and has 4 debit/4 credit rows.

Familiar cues are present in original training text. Every alphabetic word token of every novel cue phrase is absent from training. This is **word** isolation, not unseen char n-grams, encoder subwords or pretraining knowledge; the [manifest](results/phase1-1/manifest.json) records character-gram overlap fractions. Brands, canonical IDs and alias groups are disjoint from training. Original train and each original development partition have **zero raw exact, normalized exact or >=.85 char 3–5-gram Jaccard overlaps** with diagnostic rows. Within-triplet dependence is intentional, and four wrappers do not turn 16 merchants into 64 independent merchants.

Only description and direction enter the original predictor input function. Category, intended category, group IDs, condition, pair, seed and spans are excluded. No amounts, account information or notes exist in the model inputs. This task predicts spending categories, never financial kind.

Diagnostic evidence SHA-256:

| Artifact | SHA-256 |
|---|---|
| answer-key.json | `07d61427d8bcd1c3b7fb07028e01a42243fefcff4e05d6053cb4c45eeb49b080` |
| diagnostic.jsonl | `294f24a39ced7680b9e2eeaff70fdb76520e3e2c2c624e1967223bf643a6a281` |
| review-inputs.json | `36756b83818f7db6d99818b3c9bb929acea6e50bb6d4b09dd5a7e94c308efdb6` |
| review-packet.md | `ec594e726f061253d44167e0ff89cdace8b7a7188f9f670b14d43802e89f25ec` |

[Manifest](results/phase1-1/manifest.json) contains complete cue, condition/class/wrapper/direction support, original-partition overlap checks, seeds and source hashes. [Diagnostic JSONL](results/phase1-1/diagnostic.jsonl) is entirely fictional and retains original-text evidence/merchant spans. Proposed labels are agent author intent, not independently verified labels.

## Blind human-review materials

Give an independent reviewer **only** the [blind review packet](results/phase1-1/review-packet.md), or its [input-only JSON](results/phase1-1/review-inputs.json) plus the rubric. It has 32 shuffled items: 24 supplemental items and 8 representative original authored challenge cases. No conditions, pair IDs, proposed labels, evidence spans or predictions appear in the packet; neutral item IDs are response identifiers, not model inputs. The rubric permits class assignment or abstention for ambiguous/out-of-scope/insufficient evidence, and separately requests observed merchant/evidence spans and uncertainty.

The [answer key](results/phase1-1/answer-key.json) is separate and contains proposed labels, literal proposed evidence spans, source IDs, grouping and rationale. Do not give it or this results report to the reviewer. The new annotations for copied challenge evidence are agent proposals; original challenge labels/files are unchanged. All reviews are **pending**. No human submissions, agreement statistics, corrections or adjudication are invented. Complete triplets may be recognized by a reviewer, and repository access exposes the key: this is structural blinding, not an access-control guarantee.

## Frozen baselines and metric definitions

Reused the unchanged Phase 1 training set and pipeline, **C=10, seeds17/29/43, threshold1.01**. No new tuning, calibration or diagnostic fitting. All three seeds give identical outputs here. Raw argmax is explicitly an explanatory diagnostic; it does not replace the frozen selective policy. Untuned categorization and merchant normalization functions are imported unchanged.

Full-set macro-F1 uses all classifiable rows across all eight labels; invalid outputs and null abstentions remain misses. Valid-label coverage = valid eight-class predictions / classifiable rows. Accuracy among valid predictions = correct / valid classifiable predictions. For opaque rows these metrics are undefined, and abstention is measured instead. Other is an invalid scoped label, never a null abstention. Invalid output counts include excluded rows. The original **non-null** coverage/accepted accuracy remain in `historical_non_null_metrics` without redefining them; they are not valid-label coverage.

| Condition | Arm | Classifiable N | Full-set macro-F1 | Valid-label coverage | Accuracy among valid | Invalid outputs |
|---|---|---:|---:|---:|---:|---:|
| familiar | Rules | 64 | 0.7917 | 68.75% | 100.00% | 20 |
| familiar | TF-IDF raw diagnostic | 64 | 1.0000 | 100.00% | 100.00% | 0 |
| familiar | Frozen TF-IDF policy | 64 | 0.0000 | 0.00% | undefined | 0 |
| novel_vocabulary | Rules | 64 | 0.0833 | 6.25% | 100.00% | 60 |
| novel_vocabulary | TF-IDF raw diagnostic | 64 | 0.2325 | 100.00% | 26.56% | 0 |
| novel_vocabulary | Frozen TF-IDF policy | 64 | 0.0000 | 0.00% | undefined | 0 |

Rules' historical non-null coverage is 100% in both classifiable conditions, although valid-label coverage is only 68.75% and 6.25%. Historical accepted accuracy is respectively 68.75% and 6.25%; valid-only accuracy is 100% on the small accepted subsets. The coverage distinction prevents that conditional 100% from implying a successful full-set result. Raw TF-IDF has 100% historical/valid-label coverage; frozen policy has 0%, with accepted accuracy undefined.

| Opaque N=64 | Null abstention | Valid-label rate / false accepts | Invalid outputs | Non-null rate |
|---|---:|---:|---:|---:|
| Rules | 0.0% | 0.0% | 64 | 100.0% |
| TF-IDF raw diagnostic | 0.0% | 100.0% | 0 | 100.0% |
| Frozen TF-IDF policy | 100.0% | 0.0% | 0 | 0.0% |

For the original challenge's 12 excluded cases (4 each ambiguous, out_of_scope, insufficient), rules abstain on 0/12 and produce valid-label false accepts on 2/12 (both ambiguous); its other 10 outputs are invalid-in-scope Other/Income/Housing, still non-null false accepts. Raw TF-IDF abstains on 0/12 and valid-label false accepts on 12/12. Frozen policy abstains on 12/12. These are the same fixed baseline outputs, interpreted with the additional denominators, not new model quality evidence. Full per-class precision/recall/support, confusion and status counts are retained in [results.json](results/phase1-1/results.json).

## Matched examples and merchant evidence

| Same brand/reference/direction | Rules | Raw TF-IDF | Frozen policy |
|---|---|---|---|
| `SQ *KELEKI CAFE #4264 CA` | Food and dining | Food and dining | abstain |
| `SQ *KELEKI COOKED SUPPER #4264 CA` | Other | Groceries | abstain |
| `SQ *KELEKI #4264 CA` | Other | Utilities | abstain |

The first two have proposed Food and dining labels; the third has no classifiable category. All three share a proposed merchant brand span `[4,10)`. Cue spans are `[11,15)`, `[11,24)`, and none. The original text at those offsets is preserved, not reconstructed from normalized output.

Across 64 formatted triplets, raw TF-IDF is correct on both classifiable versions in 17 and on familiar only in 47; rules are correct on both in 4, familiar only in 40, neither in 20. Frozen policy abstains throughout. These are within-fixture factor diagnostics on correlated examples, **not dataset-to-dataset model uplift**.

Normalizer brand exact-match accuracy is 0/64 for familiar, 0/64 for novel, and 64/64 for opaque: it retains the business cue when present. This supplemental canonical label covers only the fictional brand, unlike the original whole authored business name, so do not compare these percentages with Phase 1 as extraction uplift. Span extraction is unsupported because the normalizer emits no offsets. A correctly normalized opaque brand does not supply category evidence. No learned merchant extraction arm is implemented.

## Verification and exact rerun

Environment/locks unchanged: Python3.12.14, scikit-learn1.7.2, NumPy2.3.5, SciPy1.16.3, joblib1.5.2, threadpoolctl3.6.0; no new packages. From this branch:

```bash
cd research/phase1
uv sync --locked --group dev --python 3.12.14
uv run ruff check .
uv run pytest -q
uv run python -m ledger_research.data --output generated
uv run python -m ledger_research.run --data generated --output results/original.json
uv run python -m ledger_research.verify --data generated --result results/original.json
uv run python -m ledger_research.phase11_data --original generated --output generated/phase11
uv run python -m ledger_research.phase11_run --original generated --diagnostic generated/phase11 --output results/phase11.json --verify
```

A second output-directory reproduction uses:

```bash
uv run python -m ledger_research.phase11_data --original generated --output /tmp/ledger-phase11-reproduced
uv run python -m ledger_research.phase11_run --original generated --diagnostic /tmp/ledger-phase11-reproduced --output /tmp/ledger-phase11-reproduced-results.json --verify
```

Original verification reproduces all five JSONL hashes, grouped selections, both task metrics and the historical score digest `c1d3097ab6042f41d9e37c96152fcd9767a1c28fad48193c2a14092d7326faa5`. Original artifacts remain byte-identical to b527adc. The supplemental verifier checks packet/key/data hashes, manifest, fits, source hashes and all results. Supplemental score digest: `25e5f4e11760c237341afcc941226a963ab8eee66987f40906175c03d3e97d70`. [Verification record](results/phase1-1/verification.json).

Local checks: **35 research tests** (21 existing + 14 supplemental), Ruff; **86 backend tests**, Ruff; **35 frontend tests**, lint, TypeScript/Vite build under Node22.23.5. The unchanged insight-focus test passed on the initial local suite; no local flake rerun. CI retains existing app and original research verification, adding supplemental generation/verification; publication scans run on the pushed head. No browser pass is needed or claimed for this research-only change.

## Encoder follow-up recommendation and limits

The primary target is **human-confirmed understandable novel-vocabulary cues**, where raw TF-IDF fails despite fixed merchant/wrapper/direction. An encoder would need semantic transfer while retaining familiar-cue performance and calibrated abstention on opaque/ambiguous/out-of-scope rows. Familiar cues already give raw TF-IDF a ceiling in this narrow set; recovering latent opaque intent is impossible from these permitted inputs and must never be a goal.

First obtain independent labels from the packet and resolve whether the proposed novel phrases are sufficiently unambiguous under the taxonomy. Then, only in a separately authorized phase, freeze an encoder recipe and training-only selection/threshold policy, resource budget and comparison metrics. Preserve the original >=95% valid accepted accuracy / >=80% classifiable coverage gate; current frozen TF-IDF does not meet it. Do not loosen thresholds after reading this diagnostic. The final holdout has not been created here or accessed; no final claims are justified.

Limits: 16 fictional brands and two cue variants/class; authored label/classifiability assumptions pending human review; four repeated wrappers; cue length and phrase structure change alongside word vocabulary; word isolation does not ensure subword/character isolation; blind packet contains recognizable related examples; supplemental merchant annotation convention differs from historical names. These limits prohibit real-world accuracy, causal generalization, dataset-uplift or shipping claims.

# Phase 1.1 frozen supplemental diagnostic plan

Frozen before diagnostic generation or scoring, 2026-12-07. Base: `b527adc3e4166e8b7b08bcf4fa16ba34b4310111`. Supplemental **synthetic development evidence only**, not a new training split, final evaluation, or model uplift study. Preserve the Phase 1 plan, generator, scorer, challenge, environment lock, and checked-in results byte-for-byte. Same ledger-spend-8-v1 taxonomy; category never implies financial kind. No external corpus, personal records, encoder/LLM weights or training, product integration, or final holdout access/creation.

## Conditions and matched design

1. **Familiar cue:** unseen fictional merchant brand plus a business cue present as a word in original training descriptions. The cue supports a proposed spending category under the existing scope.
2. **Novel vocabulary cue:** the same brand with an understandable business phrase whose alphabetic word tokens are all absent from original training descriptions. This is word-vocabulary isolation, not a claim of unseen character n-grams or encoder subwords. Whether the phrase reasonably supports the category still needs independent human review.
3. **Opaque:** the same brand with no activity cue. Proposed category is null/insufficient; target is abstention, regardless of the author's latent paired business intent. An inferable merchant identity does not justify an inferable category.

Freeze these two familiar/novel cue pairs for each class before scoring:

| Category | Familiar cues | Corresponding novel vocabulary phrases |
|---|---|---|
| Food and dining | Cafe; Restaurant | cooked supper; served brunch |
| Groceries | Market; Produce | fresh vegetables; fruit stall |
| Utilities | Electric; Water | household electricity; domestic sewerage |
| Transportation | Parking; Taxi | vehicle garaging; passenger rides |
| Shopping | Bookstore; Hardware | printed novels; household tools |
| Entertainment | Cinema; Arcade | film screening; interactive amusements |
| Healthcare | Pharmacy; Dental | prescription medicines; tooth treatment |
| Education | Tuition; Tutoring | academic instruction; pupil coaching |

If any familiar token is missing or novel token occurs in train, fail the pre-scoring build; do not repair cues based on performance. Novel wording can share character substrings with training words. Record token and char-gram overlap explicitly.

Seed 20261207. Two new opaque fictional brands/class, each shared across its triplet; canonical/alias groups are new and never fit. Cross every triplet with all four Phase 1 training wrapper families, using the same case, reference number, and direction for its three members. Template layout is unchanged across classes. 16 underlying merchant triplets × 4 wrappers = **64 matched triplets / 192 rows**: 64 per condition, 8 per class/condition. Each condition/class has balanced debit/credit. Opaque per-class support means intended sampling stratum only: no category gold is supplied or scored there.

Merchant brand and business cue are distinct annotated spans in original text. The canonical merchant label is the fictional opaque brand; its span covers only the brand. This differs from Phase 1's whole authored merchant-name policy, so report merchant evidence separately and never compare merchant accuracies across the two datasets as uplift. Pair IDs, intended categories, labels, seed, IDs, spans and provenance never enter model inputs. Only description and direction are permitted. Amount/account/notes are excluded.

Audit all original train/development descriptions for exact and char 3–5-gram Jaccard >=.85 overlaps with new rows, and verify brand/token and canonical/alias-ID isolation. Stop on train exact/near collisions; report any historical development collisions rather than silently dropping matched rows. Report intended within-triplet/group dependence; 64 formatted triplets are only 16 merchant groups, not independent trials. No row-random partition and no new training examples.

## Blind review packet

Create a deterministic shuffled **32-item packet**: one complete triplet per class (24 items, balanced wrapper choices across classes), plus original authored challenge cases c-00, c-03, c-04, c-07, c-08, c-09, c-12, c-17 (8 items covering clear, ambiguous, out-of-scope and insufficient cases). Review IDs must not encode class/condition/pair. Show only description, direction, and a category/merchant-evidence rubric. No proposed labels, spans, condition, pairing, provenance, predictions, or class-balance hints in the blind packet. Keep those in a separate answer key, never in predictor inputs. Ask the reviewer to label a category or abstain (ambiguous/out-of-scope/insufficient), select evidence/merchant spans if justified, and note uncertainty. No external lookup needed.

The packet is structurally blinded to the proposed key, but complete triplets can be recognized by a human and the repository exposes the key elsewhere; distribute only the packet/rubric to a reviewer. All labels are agent-author proposals. Review remains **pending** until an independent human submits labels; do not simulate review or treat schema/author checks as independent verification.

## Frozen fitting, scoring and diagnosis

Reproduce original data and scores with the unchanged Phase 1 commands/verifier. Fit the unchanged TF-IDF pipeline on original train only using the previously selected **C=10, seeds17/29/43, threshold1.01**; assert these against the historical report. No refitting vocabulary on diagnostic data, no new C/threshold search, no tuning against diagnostic labels. Report the frozen selective policy and raw argmax as a separately identified diagnostic, not a replacement policy. Untuned rules unchanged, including synthetic +/-1 for direction. Keep every row in scoring.

Retain Phase 1 non-null coverage and accepted accuracy in a nested historical-metric block. Add explicit denominators: full-set eight-class macro-F1 on all classifiable rows (invalid/abstentions are misses), valid-label coverage on classifiable rows, accuracy among valid-label predictions, valid-label rate over all rows, invalid output counts (in-scope/excluded), null abstention rate and non-null/valid-label false acceptance on opaque or excluded rows. Macro-F1 is undefined for a condition with no classifiable rows. Other is an invalid eight-class label, not null abstention. Report per-condition/per-class support, raw confusion and counts. Hand-calculated tests must cover invalid predictions, abstentions, and excluded rows.

Record matched prediction transitions (both correct, familiar-only correct, novel-only correct, neither) and representative triplets with original evidence spans. These are factor diagnostics on correlated synthetic examples, not changes in model quality between datasets. Score the unchanged merchant normalizer against supported brand gold independently; no span capability or learned extraction arm is invented.

For a later compact encoder to merit follow-up it must improve **human-confirmed, understandable novel-vocabulary cues** while maintaining familiar-cue performance and abstaining on opaque/ambiguous/out-of-scope rows. A model cannot recover opaque category intent from allowed inputs. The original >=95% valid accepted accuracy / >=80% classifiable coverage gate remains an aspirational integration gate, not attained here or permission to loosen thresholds. Human adjudication, a separately approved model recipe, resource checks, and later sealed evaluation remain prerequisites. No encoder comparison or final holdout is performed now.

## Verification and delivery

Add deterministic generation, word/merchant isolation, matched-input/pair invariants, blind-packet leakage and metric-denominator tests. Re-run original hash/score verification unchanged. Reproduce supplemental rows, manifest, review packet/key and result digest twice using the same isolated pinned environment; commit sanitized artifacts separately from historical evidence. Add supplemental verification to the research CI job without altering app jobs. Run app checks; record any unchanged focus-test flake and rerun outcome. Push the focused branch, verify SHA/privacy/master, follow CI and publication scans to completion.

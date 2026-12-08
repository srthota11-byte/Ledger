# Phase 1.4 — blind classifiability review

**Review pending. No genuine independent annotations were supplied; no reviewed-subset model results are reported.** The historical labels, predictions and scores are unchanged. This phase prepares a review handoff and tests the future overlay scorer using synthetic contract fixtures only.

Base `d360a3611280988df2ea861b05b87ba8c2cf3ed1`, branch `codex/phase1-4-blind-review`. [Sampling and scoring plan](PHASE1-4-PLAN.md), [separate future abstention protocol](PHASE1-4-ABSTENTION-PROTOCOL.md). Production code, master, normal checkout and personal SQLite are untouched. No downloads, prompt changes, new model inference, training experiment, final-holdout access or app integration.

## Share only the reviewer bundle

[Download standalone ZIP](results/phase1-4/review-packet.zip). It contains exactly four small UTF-8 files, without repository links or the coordinator key:

- [packet.md](results/phase1-4/share/packet.md): eight category definitions, rubric,48 shuffled item IDs/descriptions.
- [annotations.csv](results/phase1-4/share/annotations.csv): blank annotation template.
- [instructions.md](results/phase1-4/share/instructions.md): completion and blind-exposure instructions.
- [inputs.json](results/phase1-4/share/inputs.json): exact descriptions/IDs only.

Send the ZIP or just the `share` folder. **Do not give blind reviewers the repository, this coordinator report, sampling plan, manifest or answer key.** Anyone who has seen labels, full merchant identities or predictions for these items must disclose exposure and cannot be reported as blind. No reviewer messages are sent by this phase.

Reviewers mark `supported` with one category and a literal evidence quote, or `mixed_cues`, `insufficient_evidence`, or `out_of_scope` with an empty category. Comments can capture uncertainty. Their judgment concerns the visible text, not the generator's hidden merchant intent or financial transaction kind. No external lookup. Return the completed CSV with a pseudonymous reviewer ID, ISO annotation date, and independent human blind-review attestation. Evidence validation checks that the quote occurs literally; it cannot certify semantic validity or reviewer independence.

## Coordinator sampling disclosure — not for reviewers

48 unique normalized descriptions,32 known merchant groups plus four rows without a merchant ID, seed1401. Missing IDs are not counted as a shared merchant group. Four mixed-cue and four out-of-scope authored challenge cases are a census. Opaque support12 comprises all four challenge insufficient cases and eight sampled diagnostic opaque descriptions. Twelve original abbreviated aliases are sampled;16 controls select one familiar and one novel-vocabulary item per proposed category. Stable source-ID ordering, seeded sampling and final shuffle produce R001–R048 without source IDs in the shared packet. Models saw exactly those descriptions: no direction or other fields are added.

The diagnostic is deliberately enriched: force one known opaque Qwen false accept and one abbreviated-merchant error into their pools, separately recorded as `forced_error_enrichment`. The mixed/out-of-scope census also includes known model errors. This is **not an overall model accuracy estimate**, and not a representative random sample of all development rows. Per-stratum/category/format support, source hashes and enrichment details live in the separate coordinator manifest/key. The key also retains full source rows, proposed categories, hidden names and saved Qwen/MiniLM predictions. Original authored challenge cases from the existing review packet are retained as source material, without changing that packet.

## Reproduce and validate (no model runtime)

From a fresh checkout, Python3.12.14 and the existing research lock suffice:

```bash
cd research/phase12
uv sync --locked --group dev
uv run ruff check .
uv run pytest -q
uv run python -m encoder_pilot.blind_review build --output /tmp/ledger-blind-review-v1
```

Use a new output directory; the generator refuses existing destinations. The output splits `share/`, `review-packet.zip`, and `coordinator/`. Files and ZIP metadata are deterministic; tests reproduce the checked-in artifacts byte-for-byte. Model weights, Torch and sentence-transformers are not needed.

Once a genuine completed CSV is returned, keep the source submission and its exposure/date information. Example commands (placeholders, **not executed on human annotations in this phase**):

```bash
uv run python -m encoder_pilot.blind_review validate --input /tmp/reviewer-a.csv
uv run python -m encoder_pilot.blind_review ingest --input /tmp/reviewer-a.csv --reviewer reviewer-a --date 2026-12-08 --attest-human-blind --output /tmp/reviewer-a.v1.json
uv run python -m encoder_pilot.blind_review score --overlay /tmp/reviewer-a.v1.json --output /tmp/reviewer-a.v1.results.json
```

Replace the example date with the actual annotation date. Inspect the attestation and eligibility before using that flag. Keep overlay/result files versioned and sanitized; ingestion/scoring refuse overwriting any existing file. If annotations later arrive, add them as separate reviewed overlays after checking provenance; do not overwrite historical labels or pending status retrospectively. Raw submission text is hashed after UTF-8/BOM/newline normalization; canonical annotation content and packet inputs are also hashed, and altered overlays/packet hashes are rejected.

Validator rejects missing/extra/duplicate IDs, malformed CSV, unknown decisions/categories, missing or invented evidence for a supported category, and categories on abstentions. The scorer compares saved Qwen, raw MiniLM and its original abstain-all policy on **identical reviewed IDs**, copying source rows in memory. It reports original-versus-review status/category agreement and full disagreements, per-class support/metrics, coverage, all-accepted precision, wrong categories, unsupported guesses, reasonable abstentions and missed classifiable abstentions. No saved output is regenerated. Report per-reviewer results separately, then any independently versioned adjudicated subset. Inter-reviewer agreement requires actual overlapping independent submissions and remains unmeasured here.

## Verification and limitations

[Verification record](results/phase1-4/verification.json) and [pending review status](results/phase1-4/review-status.json). Local checks passed: backend86 tests, frontend35 tests plus lint/build, original research35 tests, and weight-free research contracts45 tests, with Ruff. No focus-test flake occurred in this phase. Both native history/file publication scans passed; an initial checksum-name false positive was resolved by using `coordinator_sha256`, with no scan suppression.

Weight-free tests cover deterministic sampling/ZIP, exact shared schema and blank labels, source-description equality, fixed support/enrichment, malformed annotations, overlay hash/version checks, hand-calculated outcome counts, historical source/key immutability, and overwrite refusal. The synthetic annotations inside tests are explicitly marked as test fixtures; they are not published as review evidence. Historical source checksums are in the coordinator manifest. No reviewed-subset accuracy or agreement number is fabricated.

Pending: recruit eligible reviewers and collect independent labels. Small, enriched, correlated synthetic support cannot establish generalization. Abbreviations may expose insufficient original labels; a reviewer can reasonably disagree with generator intent. Preserve those disagreements rather than treating the hidden merchant as truth. The [future abstention protocol](PHASE1-4-ABSTENTION-PROTOCOL.md) requires a separately committed policy and new merchant-disjoint calibration before any Qwen changes or new scoring.

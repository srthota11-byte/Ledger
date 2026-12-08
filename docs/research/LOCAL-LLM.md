# Local Ollama category benchmark — M4 / 16 GiB

**Provisional synthetic development evidence. Neither candidate passes the frozen feasibility plus 95% accepted accuracy / 80% classifiable coverage gate.** Qwen is the only candidate that completed the workload within the memory limits; that is a feasibility result, not a quality winner or a shipping recommendation. Gemma's full quality remains unverified.

[Design](LOCAL-LLM-PLAN.md) committed in `65d00c9`; [exact prompt/schema/examples](../../research/phase13/prompt.json) committed in `416f88f`, before either smoke or development scoring. Harness and Gemma evidence committed in `97e1677`. No prompt or decoding changes after seeing outputs. [Machine-readable summary](results/local-llm/summary.json), [Qwen responses, metrics, paired comparisons and memory samples](results/local-llm/qwen/results.json), [Gemma smoke](results/local-llm/gemma/smoke.json).

## Runtime, identities and bounded workload

Apple M4, 10 hardware CPU cores, 17,179,869,184 bytes unified memory. Ollama client/server **0.34.4**, Metal-accelerated local inference: these LLM measurements are **not CPU-only**. MiniLM/TF-IDF measurements remain CPU-only. Isolated loopback server `127.0.0.1:11439`, cloud disabled, one loaded model and one sequential request at a time. The user's default Ollama server, normal Ledger checkout/database, master and production code were untouched. A real browser showed fictional Ledger on port5189, using an explicitly verified disposable SQLite path outside the repository. Its three records gave income100,000¢, expenses5,734¢, net94,266¢.

| Candidate | Exact downloaded manifest digest | Weight package bytes |
|---|---|---:|
| `gemma4:12b-it-q4_K_M` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | 8,021,618,941 |
| `qwen3.5:9b-q4_K_M` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` | 6,550,825,550 |

[Gemma identity](results/local-llm/gemma/identity.json) and [Qwen identity](results/local-llm/qwen/identity.json) record executable SHA256, prompt SHA256, quantization, model capabilities and every downloaded blob digest. Both are Q4_K_M. Library tags are mutable; these digests identify the measured downloads. Official tag descriptions: [Gemma](https://ollama.com/library/gemma4:12b-it-q4_K_M), [Qwen](https://ollama.com/library/qwen3.5:9b-q4_K_M). Weights stay outside Git; no redistribution, model training, cloud requests or product integration.

Description-only JSON input, original eight categories, eight original training examples (source IDs recorded), no amount, sign, account, notes, metadata, gold labels or evidence spans in evaluation inputs. Output is exactly one `decision` enum: category or `Needs review`; strict validation rejects other keys, unknown labels, malformed JSON and truncation. Context2048, maximum48 generated tokens, temperature0, seed20261208, runtime threads4, repeat penalty1, thinking=false. Both models support disabling thinking and no thinking was emitted in the recorded responses. No self-reported confidence or post-hoc policy selection. See [Ollama chat API](https://docs.ollama.com/api/chat).

Full evaluation is the identical **788 development rows** used for the description-only CPU baselines: original596 plus matched diagnostic192, of which712 are classifiable and76 require abstention. All labels remain pending independent review; no reviewed subset or overlay was supplied. Diagnostic has only16 underlying merchant groups, so its64 formatted rows per condition are not64 independent merchants. Final holdout was neither created nor accessed. Merchant extraction and financial transaction kind are outside this category-only experiment.

## Feasibility and latency

| Measurement | Gemma4 12B | Qwen3.5 9B |
|---|---:|---:|
| Cold smoke request | 17.401s | 9.447s |
| Three warm smoke requests | not run after stop | 2.808 / 2.822 / 2.814s |
| Peak sampled memory pressure | 4, critical | 1, normal |
| Smoke swap growth | 4,180,347,453 bytes (3.89GiB) | 0 |
| Peak Ollama process RSS | 8.26GiB smoke | 6.52GiB full run |
| Full development rows | not attempted | 788/788 |
| Warm full-run p50 / p95 | unverified | 4.359 / 5.479s |
| Full-run throughput | unverified | 0.2246 rows/s |
| Full-run swap growth / pressure | unverified | 0 / normal |

Gemma exceeded the precommitted1GiB growth limit on its first cold request, reaching critical pressure. The monitor flagged this during the blocking call; the stop takes effect when that in-flight request returns, which explains the overshoot. The model was immediately unloaded, no further requests made, and pressure returned to normal before Qwen. The one valid smoke answer is not a quality evaluation. This is an observed failure under this workload and machine state, not a claim that Gemma cannot run on any16GiB machine.

Qwen passed all four smoke calls and the full run, with zero invalid responses, runtime failures or thinking traces. Peak reported Metal allocation was6,129,681,693 bytes; RSS and Metal allocations overlap and must not be added as independent RAM. Gemma's pre-smoke swap was593,756,160 bytes; Qwen's full-run baseline was4,589,491,322 bytes left after the earlier test, and it did not grow. Candidate order was fixed, not randomized; OS caches, existing swap and other desktop workloads limit resource comparisons. No user apps were closed to manufacture a fit. Memory sampling ran approximately once per second and adds some overhead.

Warm request timings include prompt handling, generation and schema validation; no cached embeddings are substituted. Cold load is separate, and a new process does not guarantee cold disk cache. Ollama may reuse the common prompt KV prefix; cache counts were not supplied in these responses. Per-slice p50/p95 are in the summary. The different CPU-model timing sets/hardware execution paths prevent a strict same-workload speed ratio: Phase1.2 CPU timings used100 diagnostic rows repeated three times, while Qwen timings cover the full788 sequential rows.

## Identical-row quality comparison

All figures below are full-set accuracy / macro-F1 on classifiable rows; abstentions count as misses. CPU columns are the frozen **raw argmax** arms, not their abstain-all policies. Qwen uses its frozen prompted decision rule. No cross-dataset uplift claim.

| Slice (classifiable N) | TF-IDF raw | MiniLM raw | Qwen | Qwen valid coverage | Qwen accepted accuracy |
|---|---:|---:|---:|---:|---:|
| familiar cues (64) | 100% / 1.0000 | 95.31% / .9539 | 96.88% / .9748 | 63/64 | 62/63 (98.41%) |
| novel vocabulary (64) | 26.56% / .2307 | 87.50% / .8704 | 100% / 1.0000 | 64/64 | 64/64 |
| known merchants, unseen formats (288) | 100% / 1.0000 | 79.51% / .7998 | 72.57% / .8234 | 218/288 | 209/218 (95.87%) |
| unseen merchants (192) | 2.08% / .0323 | 32.81% / .3297 | 71.88% / .7859 | 158/192 | 138/158 (87.34%) |
| unseen merchants and formats (96) | 2.08% / .0250 | 13.54% / .1151 | 69.79% / .7789 | 76/96 | 67/76 (88.16%) |
| authored challenge (8) | 75% / .7083 | 100% / 1.0000 | 100% / 1.0000 | 8/8 | 8/8 |

Qwen overall: **548/712 correct (76.97%), macro-F1 .8423;587/712 valid coverage (82.44%),548/587 accepted classifiable accuracy (93.36%)**. Another5 excluded rows received unsupported categories, so all-accepted precision is **548/592 (92.57%)**. Both accuracy definitions miss95%; no candidate qualifies. Raw CPU arms have100% classifiable coverage but also guess on all76 excluded rows; their frozen selected policies abstain throughout and fail80% coverage. Phase1.3's separately calibrated MiniLM arms also abstain throughout. These are different frozen decision mechanisms, not identical calibrated confidences.

Paired Qwen/MiniLM raw counts (both correct / Qwen only / MiniLM only / neither): novel56/8/0/0; familiar60/2/1/1; unseen formats183/26/46/33. Against TF-IDF raw: novel17/47/0/0; familiar62/0/2/0; unseen formats209/0/79/0. All row-level disagreements and class supports/precision/recall are preserved in results. The paired helper's historical field names `encoder` and `tfidf` mean **Qwen and comparator**, respectively, in these saved comparisons.

Unsupported suggestions are reported separately:

| Excluded condition | Support | Qwen false accepts | Qwen abstentions | Each raw CPU arm false accepts |
|---|---:|---:|---:|---:|
| diagnostic opaque | 64 | 1 | 63 | 64 |
| challenge insufficient | 4 | 0 | 4 | 4 |
| challenge ambiguous | 4 | 3 | 1 | 4 |
| challenge out-of-scope | 4 | 1 | 3 | 4 |

Representative proposed-label errors: `POS Zanunu 8878 NY` elicited Food and dining despite insufficient evidence. `Fern Market Cafe`, `Orbit Books and Classes`, and `Summit Games Academy` elicited unsupported single categories despite mixed cues. `AUTORENEW: Papercloud Membership` elicited Entertainment despite the authored out-of-scope target. `POS VORAVI WATER 2269 NY` became Groceries instead of proposed Utilities. Qwen correctly handled all64 novel-vocabulary rows, including `served brunch` and `domestic sewerage`, but the small synthetic support and pending annotation prevent a real-world conclusion. Abbreviations such as `Harbor Car` can elicit Transportation while the generator's hidden merchant is Healthcare: an important label-sufficiency question for human review, not proof that the model should recover unavailable information.

## Reproduce and verify

Use the existing pinned snapshot and already downloaded Ollama store; no new download is needed. Generate the original checksum-verified fixtures per [Phase1.2](PHASE1-2.md). Ordinary CI uses `uv sync --locked --group dev`, lint, tests and saved-response verification, with **no model packages or weights**. Real local pilot used the existing locked optional model environment:

```bash
cd research/phase12
uv sync --locked --group dev --group model
uv run --group model python -m encoder_pilot.local_llm --model gemma4:12b-it-q4_K_M --original ../phase1/generated --output results/llm/gemma
uv run --group model python -m encoder_pilot.local_llm --model qwen3.5:9b-q4_K_M --original ../phase1/generated --output results/llm/qwen
uv run --group model python -m encoder_pilot.llm_verify --original ../phase1/generated --result results/llm/qwen/results.json
uv run --group model python -m encoder_pilot.llm_summary --folder results/llm --output results/llm/summary.json
```

Before those commands, run the dedicated server in its own terminal:

```bash
OLLAMA_HOST=127.0.0.1:11439 OLLAMA_MODELS=/tmp/ledger-phase13-ollama-models OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=2048 OLLAMA_NO_CLOUD=true ollama serve
```

Verify `/api/version`, `/api/tags` digests and that `/api/ps` is empty before starting; the harness records identities, unloads previous candidates, and unloads after completion. Do not run other model workloads concurrently. The script requires the recorded isolated store/port and runtime. Never substitute mutable tags silently. Actual pilot used an equivalent temporary FastAPI runner and three API-created fictional records; the included helper makes that setup repeatable from a fresh directory:

```bash
backend/.venv/bin/python research/phase13/disposable_app.py --directory /tmp/ledger-phase13-replay
# another terminal
cd frontend
VITE_API_URL=http://127.0.0.1:8019/api npm run dev -- --host 127.0.0.1 --port 5189
```

Open `http://127.0.0.1:5189` in a browser and verify the fictional totals above. Helper refuses existing databases and non-temporary destinations; never use the personal database. Use Node22 and the README dependency setup. Runtime weights, SQLite, journals and captures remain untracked. Saved results allow exact metric recomputation, not a guarantee of bit-identical future hardware generation. The full generation run was not repeated merely to optimize a score.

## Repository verification

[Verification record](results/local-llm/verification.json) contains commands and artifact hashes. Local backend86 tests, original research35 tests and weight-free encoder contracts32 tests passed with Ruff. Frontend initially hit the unchanged asynchronous insight-focus assertion at `frontend/src/insights/InsightsPage.test.tsx:47` (Close button expected focus while Compare records still had it); a full immediate rerun passed35/35, lint and build. Node22.23.5, Python3.12.14; `npm ci` reported0 vulnerabilities. This pre-existing intermittent test was recorded without expanding scope into production focus behavior. Native Gitleaks history and file scans passed. Original fixtures/reports, backend/frontend, normal checkout and master remain unchanged. Real local model execution is separate from weight-free CI; CI does not reproduce performance or download weights.

## Next experiment and limits

First obtain blind human review of existing opaque, ambiguous and abbreviation cases; retain proposed labels and report any reviewed overlay separately. If authorized later, freeze a mixed-cue/classifiability policy on an independent calibration set and test Qwen's unsupported guesses and unnecessary abstentions without tuning on these development failures. Prefer this bounded abstention study over a larger model or training run. MiniLM preprocessing alone improved the matched vocabulary slice but did not fix unknown wrappers or the calibration gate. No candidate is ready for automatic product categorization. No final-holdout, personal-record, deployment or independent-annotation claim is made.

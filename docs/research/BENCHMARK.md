# Reproducible application performance baseline

Measured 2026-12-06 on the actual Apple M4 / 16 GiB machine; application source SHA `65dfb0ebdfa6f12261e0274db27dd5cfee48abfa`. Exact clock samples, source digest, fixture hashes, intent counts, totals, SQLite pragmas and runtime versions are in [app-baseline.json](results/app-baseline.json). Correctness scenarios are separate in [functional-baseline.json](results/functional-baseline.json). These are measured values, not estimates or performance targets.

From repository root, set up the locked backend dev environment then run:

```bash
cd backend
uv sync --locked --group dev
uv run python -m benchmarks.run --sizes 1000 10000 --seed 20261206 --trials 3 --warmup 3 --repetitions 30 --output ../docs/research/results/app-baseline.json
```

## Measured result

All latency columns are **milliseconds**, p50 / p95 except the fresh-import median. Throughput uses fresh trials only.

| Rows | Fresh import p50 ms | Median fresh rows/s | Identical retry p50/p95 | Search p50/p95 | Dashboard p50/p95 |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 45.768 | 21,849 | 0.988 / 1.289 | 1.919 / 2.252 | 7.187 / 25.175 |
| 10,000 | 494.926 | 20,205 | 1.392 / 1.912 | 6.787 / 7.290 | 68.354 / 96.173 |

Fresh imports have only 3 samples per size; their p95 in JSON is just the slowest observation, not a robust tail estimate. Retry/search/dashboard each have 90 samples per size (30 per independent trial). Percentiles use nearest rank `sorted[ceil(p*n)-1]`; p50 is not an interpolated median for even counts. There are no CI timing thresholds. Keep all raw timing samples including slow ones; do not claim speedups from another machine/run without a controlled repeat.

## Workload and timing boundaries

- Deterministic seed **20261206**, Python stdlib `Random`, CSV writer with UTF-8/CRLF; fixed start date 2026-01-01, group dates cycle through that year. Generator and manifest are in [workload.py](../../backend/benchmarks/workload.py). No raw CSV or database is committed. Identical bytes are generated for each size/seed on this pinned implementation; a changed runtime/generator must check the hash rather than assume identity.
- Every ten rows: one +200,000¢ salary, one +500¢ cafe refund intent, one −25,000¢ transfer intent, one +12,000¢ ambiguous credit, four variable −100…−20,000¢ cafe expenses, and a pair of identical −1,750¢ purchases. Accounts are fictional. This is a synthetic load pattern, not a real population distribution or model-training corpus.
- Only signed mode is timed (`positive_is=credit`, Date/Description/Amount/Account exact headers). Both modes are covered by the separate correctness audit. The generated 1,000-row and 10,000-row files are below the actual 5 MiB byte limit; no extra import row limit is invented.
- Unmeasured warm-up creates a **separate** ten-row database and exercises one commit. Each measured import trial then gets a new file-backed SQLite database, a new router/client, and no batches. Input generation/schema creation/client construction are outside the timer. One measured fresh POST `/api/imports/commit` includes multipart serialization, request routing/validation, CSV parsing, categorization, ORM inserts, SQLite commit and response serialization; `perf_counter_ns` starts immediately before `client.post` and stops on return. JSON decoding/assertions occur after timing. Fresh throughput is rows divided by that time, never retry time.
- In each trial, immediately repeat the identical file/key 30 times, timing POST independently; all are already-processed responses. Assert stored count stays exactly n. The response's historical `imported_count=n` is not new imported rows. The correctness audit also checks the same bytes under a new key and a different overlapping file.
- CSV cannot supply explicit Refund/Transfer kinds. After import/retry timings, **outside all timers**, use ordinary PATCH endpoints to classify the generated refund/transfer intents. Negative automatic transfer intents initially store Expense; refund intents initially store Needs review. Do not mistake these synthetic authorizations for model inference. Search/dashboard therefore measure a ledger with 60% Expense and 10% each Income/Refund/Transfer/Needs review. Independently assert signed amount order, record count and expected dashboard cents before timing reads.
- Search: GET `/api/transactions?search=Fictional+Cafe&category=Food+and+dining&sort=amount_desc&start_date=2026-01-01&end_date=2026-12-31&page=1&page_size=25`. Expected matches: 700 / 7,000. Includes SQL count, LIKE merchant/description search, category/date filtering, deterministic ordering and page-1 response; not all pages or full-text indexing.
- Dashboard: GET `/api/dashboard?start_date=2026-01-01&end_date=2026-12-31`. Includes ORM loading, Python aggregation, recent/largest ranking and serialization. Query includes the entire generated date range. It does not invoke recurring/duplicate detection.
- Warm each read route with 3 unmeasured GETs in each trial; then take 30 samples. Run trials sequentially and sizes in the stated order, single client/request at a time. No competing benchmark process or test suite during measured trials. No OS cache flush, fsync instrumentation, thermal/power lock or true cold-machine claim. File-backed does not mean cold disk.
- Transport is **in-process Starlette TestClient HTTP/ASGI**, using the production `build_router` and real SQLAlchemy sessions/SQLite commit. CORS, sockets, uvicorn worker scheduling, browser rendering and file picker time are excluded. This avoids `app.main`'s default database side effect: harness creates only explicit temporary DBs. TestClient overhead is included; no mock handlers or direct service timing is substituted. No hosted service is launched by the harness.
- SQLite defaults observed: journal_mode=delete, synchronous=2 (FULL), foreign_keys=0, page_size=4096, cache_size=−2000 (KiB), temp_store=0. No benchmark-only WAL/index/cache optimization. Exact versions in JSON: SQLite 3.53.4, Python 3.14.7, FastAPI 0.165.0, SQLAlchemy 2.1.9, httpx 0.28.1, Starlette 1.10.0. The locked stack warns TestClient's httpx integration is deprecated; dependency migration is deferred.

## Fixture manifests and accounting

- **1,000 rows**, 58,207 bytes, SHA-256 `852b32eb44dde723b306c8de198a04935c2933f77af7c2e4a265e70707b818aa`. Intended identical purchase pairs: 100; total identical-row excess: 100 (larger fixture also cycles salary/credit/date combinations). All rows retained. Expected and observed income 20,000,000¢, expense 4,200,557¢, net 15,799,443¢; unresolved 100 credits / 1,200,000¢.
- **10,000 rows**, 581,845 bytes, SHA-256 `3a37b1d3a25296e73f0dd2ad363ac0ee25f336c08137c8ad8f7d2e26e9c3be6f`. Intended identical purchase pairs: 1000; total identical-row excess: 4175 (larger fixture also cycles salary/credit/date combinations). All rows retained. Expected and observed income 200,000,000¢, expense 42,876,519¢, net 157,123,481¢; unresolved 1,000 credits / 12,000,000¢.

The generated intent totals are independent of Ledger's categorizer: salary sum minus negative expense magnitude plus explicit refund credits; transfers and unresolved credits do not enter classified cash flow. Benchmark correctness assertions fail the run on mismatched API totals; timing never overrides correctness. This simple distribution does not exercise foreign currencies, transfer pairing, real data ambiguity, concurrent clients, enormous category lists or dense-window duplicate-detector complexity. Do not optimize based on a single run; establish controlled repetitions on the target machine first.

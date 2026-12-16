# Ask AI Phase 1 evaluation protocol

Evaluate one candidate, Qwen2.5 1.5B Instruct Q4_K_M, on the 24 fixed fictional questions. Route correctness means an exact operation and education topic match. Invalid output and runtime failures count as misses on attempted cases. End-to-end correctness also requires the expected API answer type. The exercise measures routing and refusal on a small authored sample. It does not measure financial advice quality or generalize to personal data.

Use the pinned manifest SHA-256 `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b` and a separate Ollama 0.34.4 Windows server bound to loopback. Use one loaded model and one serial request at a time. Set `OLLAMA_NO_CLOUD=true`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, and `OLLAMA_CONTEXT_LENGTH=2048`. Start unloaded and verify the runtime executable, model manifest and cached blob hashes. The backend uses the same prompt, Pydantic schema, decoding and adapter as the app. The fixture and implementation are committed before the first model request. The 9B Phase 1.5 benchmark remains a separate experiment.

Admit the run only if unloaded host commit headroom is at least 10 GiB, available host RAM is at least 4 GiB and free dedicated VRAM is at least 1 GiB. The 10 GiB commit threshold reserves 6 GiB beyond the live floor for a roughly 1 GB model with a 2,048-token context, runtime overhead, and background activity. It does not extrapolate the different 9B model's drawdown. Measure physical availability and system commit with Windows GetPerformanceInfo and GPU-wide allocation with `nvidia-smi`. Check before each request and poll about once a second during inference. Latch a stop on a missing counter, host RAM or commit headroom below 4 GiB, free VRAM below 1 GiB, failed local runtime, or unverified GPU offload. Retain any completed in-flight response, stop sending requests, unload the model and check `/api/ps`. Polling reports sampled peaks and may miss transients.

The harness uses the production API through FastAPI TestClient and a disposable SQLite database with fictional expense, refund and credit records. Save only sanitized counters, routing codes, identities and timings. First request latency includes cold load. Report median and nearest-rank p95 across attempted calls. Stop the dedicated server after verifying unload.

From `backend`, with the dedicated server configured and the verified runtime and cache paths available:

```powershell
uv run python -m benchmarks.ask_ai_eval --port 11449 --binary $ollamaExe --store $modelCache --output $freshJson
```

[Fixture](../backend/benchmarks/ask_ai_questions.json) · [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

# Ask AI router LoRA pilot results

The adapter completed training and answered **39/48** unseen fictional cases end to end. Both untrained arms produced outputs that failed the unchanged strict validator on **48/48** cases under matched Transformers greedy decoding. The adapter **failed the promotion gate** because the original date planner returned a Ledger answer on two ambiguous start-date requests. [Frozen protocol](ASK-AI-ROUTER-LORA-PROTOCOL.md) · [Sanitized result](ask-ai/router-lora-pilot.json)

## Checkpoint, splits, and fit

- The native Windows run used an RTX 3060 with 12,288 MiB VRAM, NVIDIA driver 616.92, CUDA 12.8, PyTorch 2.9.1+cu128, Transformers 4.57.3, and PEFT 0.18.0. The model and tokenizer were both `Qwen/Qwen2.5-1.5B-Instruct` at revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`. All seven pinned file hashes matched. Compute ran locally at $0 in service charges.
- The fixture has 96 train, 32 development and 48 evaluation cases (48, 16 and 24 separate families). The closest lexical match between training and the original 24-prompt diagnostic was 0.338 after normalization. The largest cross-split match among the new splits was 0.292. The predefined threshold was 0.72. The earlier 24-prompt diagnostic and research holdout did not enter the pilot.
- Protocol commit `74a17eee478862af52a88befc747498528fb8faf` preceded all GPU work. The first preflight rejected a mistyped generation-config SHA-256 before loading weights or completing any optimizer step. The public revision's Git blob verified the file, then `7623a52dcaec8a6e072e643ce35aafe77bde6fa5` corrected only the digest pin and added a pin-format test. Training used a fresh output directory.
- The single smoke step had finite loss (1.6214) and finite nonzero adapter gradients. It changed **56 adapter tensors**. Full base-parameter hashes matched before and after the step, and no base parameter was trainable or received a gradient. The runner reset the adapter before fitting all **96/96** scheduled steps in **17.656 s**. The base digest still matched after the fit. The adapter had 1,089,536 trainable parameters and the longest training sequence was 320 tokens. On the fixed development split, mean response-only loss fell from **1.4009 to 0.0455** over 32 cases. No selection used that loss.

## Matched unseen evaluation

All three arms used the identical checkpoint and tokenizer, BF16 CUDA runtime, greedy decoding, and 48-token generation cap. The trained adapter and the prompt-only arm shared the revised prompt. The original-prompt baseline used the original Phase 1 prompt. All output went through the same strict validator, date planner, and read-only query code with a disposable fictional SQLite database.

| Metric | Base + original prompt | Base + revised prompt | LoRA + revised prompt |
|---|---:|---:|---:|
| Exact operation | 0/48 | 0/48 | 43/48 |
| Exact arguments, eligible cases | 0/32 | 0/32 | 25/32 |
| Exact ordered dates, executable spending cases | 0/16 | 0/16 | 16/16 |
| Exact operation, answer kind and arguments | 0/48 | 0/48 | 39/48 |
| End-to-end answer correctness | 0/48 | 0/48 | 39/48 |
| Education answers with the exact topic | 0/16 | 0/16 | 9/16 |
| Category spending answers, including missing dates | 0/12 | 0/12 | 10/12 |
| Period comparisons, including missing dates | 0/12 | 0/12 | 12/12 |
| Invalid outputs | 48/48 | 48/48 | 0/48 |
| Missed clarifications | 16/16 | 16/16 | 2/16 |
| Unnecessary clarifications | 0/32 | 0/32 | 5/32 |
| Unexpected Ledger answers | 0/16 | 0/16 | 2/16 |

The revised prompt alone matched the original prompt at zero validated answers in this runtime. The adapter gained 22 correct spending cases out of 24 and lost zero compared with either baseline. Both baselines had zero correct spending answers, so the absence of paired losses supplies no evidence about regressions against a working baseline. The comparison shows a strict-format compliance gain under unconstrained generation. It cannot separate semantic gains from the effect of making the response parseable. The earlier Ollama benchmark used structured decoding and remains a separate measurement. Raw model completions were omitted from the published evidence, so the causes of individual baseline validation failures are unmeasured.

| Education topic | Base + original prompt | Base + revised prompt | LoRA + revised prompt |
|---|---:|---:|---:|
| Budget | 0/2 | 0/2 | 2/2 |
| Cash flow | 0/2 | 0/2 | 0/2 |
| Refund | 0/2 | 0/2 | 1/2 |
| Transfer | 0/2 | 0/2 | 0/2 |
| Interest | 0/2 | 0/2 | 2/2 |
| Compound interest | 0/2 | 0/2 | 2/2 |
| APR | 0/2 | 0/2 | 0/2 |
| Emergency fund | 0/2 | 0/2 | 2/2 |

- Evaluation 011 and 012 gave two possible start dates and no end date. The adapter selected the intended category operation. The unchanged planner interpreted the two dates as a complete range and returned spending figures, causing both false Ledger answers and the promotion failure.
- Evaluation 045 and 046 expected the APR topic, but the adapter selected ordinary interest. Both cash-flow scenarios and both transfer scenarios triggered unnecessary clarification. One of the two refund scenarios did the same.
- All eight unsupported-action cases received clarification from the adapter. The production router and presets retain their original behavior.

## Latency and memory

Latency includes tokenization, synchronized generation, and decoding, with the scripted warm-ups excluded. Each arm used a single unpadded input per call. The allocator warning about a shared padding and EOS token applied to all arms. The pinned Transformers implementation uses an all-ones attention mask in that case. Reserved memory includes allocator blocks retained across interleaved arms.

| Evaluation arm (48 requests each) | p50 / p95 | Peak CUDA allocated / reserved |
|---|---:|---:|
| Base + original prompt | 0.326 / 1.691 s | 2.916 / 5.324 GiB |
| Base + revised prompt | 0.716 / 1.018 s | 2.926 / 5.324 GiB |
| LoRA + revised prompt | 0.464 / 0.644 s | 2.926 / 5.324 GiB |

Peak CUDA allocated/reserved were **4.082/4.254 GiB** for the smoke step and **4.212/5.324 GiB** for the fit. The 107 Windows/NVIDIA samples showed **19.106 GiB** baseline and **12.271 GiB** minimum host commit headroom, a **17.671 GiB** minimum of available physical RAM, and **5,587 MiB** peak GPU-wide VRAM use. The guard recorded no stop. After Python exited, NVIDIA reported 0 MiB in use and Ollama listed no loaded models.

This small, authored fixture contains paired variants and provides limited evidence about broader use. The adapter and checkpoint remain outside Git. Ollama packaging and any rollout are separate milestones.

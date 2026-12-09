# Phase 1.5 RTX 3060 retry preflight

**The host did not qualify for a retry.** The lowest unloaded commit headroom was **13.536 GiB**, below the **24.272 GiB** preflight requirement. Repeating just the previously observed drawdown would leave **3.900 GiB**, below the existing 4 GiB runtime floor. Calibration and comparison made zero calls. The dedicated server was not started, Qwen remained unloaded, and the final holdout stayed sealed. [Sanitized preflight data](results/phase1-5/rtx3060-retry-20261209/preflight.json) · [First attempt](PHASE1-5-RTX3060.md)

## What stopped the first attempt

The saved Windows trace shows a fixed commit limit of 35,555,504,128 bytes (33.114 GiB) throughout the run. System committed memory increased from 21.284 to 30.920 GiB while headroom fell from 11.830 to 2.194 GiB. At the minimum, 12.736 GiB of physical RAM and 5,788 MiB of dedicated GPU memory were still available. The observed stop was a shortage of system commit headroom. The first attempt recorded system-wide counters without per-process commit history, so the growth cannot be assigned to Ollama, another process, or the kernel from that trace. A read-only query found no Windows Resource Exhaustion Detector event 2004 in the 02:45–02:55 CST window covering the attempt. [First attempt trace](results/phase1-5/rtx3060-20261209/calibration-stop.json)

Windows calculates available system commit from the current commit limit minus committed memory. Available physical RAM and pagefile occupancy answer different questions. Automatic pagefile management can change the limit, but the observed limit was flat during the first run and throughout the retry preflight. The preflight credits only the measured limit. [Microsoft commit counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information) · [Microsoft pagefile sizing guidance](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/how-to-determine-the-appropriate-page-file-size-for-64-bit-versions-of-windows)

## Unloaded Windows measurements

On December 9, 2026, from 04:35:10 to 04:36:10 CST, native Windows 11 Home x64 build 26300 returned 13 `GetPerformanceInfo` readings at five-second intervals. The spread was 0.082 GiB. A separate Windows performance counter snapshot agreed on the commit limit.

| Counter | Idle observation |
|---|---:|
| Commit limit | 33.114 GiB throughout |
| Committed memory | 19.496–19.578 GiB |
| Commit headroom | 13.536–13.618 GiB |
| Available physical RAM | 15.909–15.972 GiB |
| Visible physical RAM | 31.114 GiB |
| Paged kernel memory | 1.615–1.617 GiB |
| Nonpaged kernel memory | 1.060–1.062 GiB |

CIM reported automatic pagefile management, one active non-temporary C: pagefile allocated at 2,048 MiB, 114 MiB current use, and 166 MiB reported peak use. CIM returned no explicit per-file initial or maximum size settings. No pagefile setting was changed and no unrelated application was closed.

The leading `PrivateBytes` groups in a nearby CIM process-counter snapshot were ChatGPT (1.737 GiB), the WSL host process (1.625 GiB), Python processes (1.073 GiB), Codex (0.861 GiB), and Discord (0.858 GiB). The next four groups were Windows service hosts (0.656 GiB), Chrome (0.650 GiB), Parsec (0.548 GiB), and Microsoft Defender (0.501 GiB). The 332 processes with positive readings accounted for 13.512 GiB of observable private bytes against 19.664 GiB of system commit in that snapshot. Private bytes are only one component of system commit. This inventory identifies current consumers and does not attribute the earlier increase or establish which individual Python workloads were active. [Counter snapshot](results/phase1-5/rtx3060-retry-20261209/preflight.json) · [Microsoft memory counter definitions](https://learn.microsoft.com/en-us/windows/win32/memory/memory-performance-information)

## Go/no-go calculation

For this retry, require the lowest stable idle reading to cover the **4 GiB runtime floor**, the observed **9.636 GiB drawdown**, a further **9.636 GiB reserve** for the unobserved half of calibration, and **1 GiB** for idle variation. The variation reserve is the larger of 1 GiB and the observed idle spread. The second drawdown block is a conservative allowance for an incomplete trace, not a prediction of linear model memory growth. The result is **24.272 GiB required**, with a **10.736 GiB shortfall**. Even the simpler floor-plus-one-drawdown requirement of 13.636 GiB exceeds the lowest observed headroom. The 4 GiB live stop and GPU offload policy are as recorded. [Frozen Windows execution policy](PHASE1-5-RTX3060-POLICY.md)

The RTX 3060 was present with NVIDIA driver 616.92, 12,288 MiB total VRAM and 12,069 MiB reported free. Offline checks matched the previously verified Ollama 0.34.4 executable hash, the pinned Qwen manifest digest, and all six cached blob digests and sizes. The installed Ollama server reported zero loaded models, and the dedicated loopback port had no listener. This preflight produced no model load or fresh offload measurement.

## Results and verification

The retry produced **0/96 calibration** and **0/96 comparison** evaluation responses, with zero warm-ups for both. Accepted accuracy, classifiable coverage, all-suggestion precision including unsupported suggestions, quote validity and support, paired correct gains and losses, inference latency, and inference memory were unmeasured. The 95% precision and 80% coverage gate has no retry verdict. The first attempt's 24 observed pairs and Windows inference measurements remain available in its report. [First attempt results](PHASE1-5-RTX3060.md)

Ruff and the 28 focused evidence, stop, and offload tests passed. Offline verification reproduced the stopped Windows artifact with 48 evaluation records and incomplete status, and verified all four historical Mac preflight artifacts. The retry branch starts from `6d48d546a2e122f19a2e9d753c9b7b9c025d2312`. The retry adds the report and sanitized measurements.

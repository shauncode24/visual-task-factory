# Model Registry

Phase 0 results (steps 0.11-0.15 of `IMPLEMENTATION_STEPS.md`).
Availability and free-tier limits change; everything below is what was observed on the date shown.
Probe time: 2026-12-04T18:18Z (4 Dec 2026, 11:48 PM IST). Script: `scripts/probe_models.py`.

Requirements (spec §7): at least 3 models, at least 2 distinct providers, at least one small/local model if hardware allows.

## Selected models

| # | Provider | Exact model id | Vision works? | Free? | Date verified | Notes |
|---|---|---|---|---|---|---|
| 1 | Google Gemini API | `gemini-3.6-flash` | Yes | Free-tier key | 2026-12-04 | 2.1 s |
| 2 | Groq | `qwen/qwen3.8-27b` | Yes | Free-tier key | 2026-12-04 | 0.7 s. Verbose answer even to a one-word question |
| 3 | OpenRouter | `nvidia/nemotron-3.5-super-vl:free` | Yes | `:free` model, free-tier key | 2026-12-04 | 2.1 s. Tight daily cap |
| 4 | Ollama (local) | `gemma3:4b` (digest `a2af6cc3eb7f`, Ollama 0.40.21) | Yes | Local | 2026-12-04 | Small/local model. 83 s cold load, 3.1 s warm |

Added 2026-12-06: **NVIDIA `nvidia/nemotron-3.5-super-vl-120b-a12b`** (hosted catalog at
`https://integrate.api.nvidia.com/v1`, free key, "Up to 40 rpm" on the account page; run with
`VTF_RPM_NVIDIA=30`). Model id in `MODELS`: `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b`
(provider `nvidia`, then NVIDIA's own id). It is a reasoning model: a 10-item test used 314 to
1,574 output tokens for a one-word answer, and 14 of the first 234 chart answers used the whole
2,048-token cap and came back empty. Its adapter therefore asks for up to 16,384 output tokens
(D37); temperature 0, prompt `p1` and the images are unchanged. Cap history: chart attempt 0 ran
at 2,048 tokens for the first 234 items and 8,192 for the rest; the cut-off answers were asked
again as attempt 1 (8,192) and, for 4 still cut off, attempt 2 (16,384). Spatial attempt 0 ran at
8,192 and every answer completed. The newest attempt is the one analysed; earlier attempts stay
stored (18 superseded unparseable rows). Result: 260 chart and 200 spatial items, all completed,
0 API errors.

Evaluation set from 2026-12-05 (see change log): `gemini/gemini-3.1-flash-lite` (replaces #1; probed 2026-12-04 and again 2026-12-05, daily limit unknown), `groq/qwen/qwen3.8-27b` and `ollama/gemma3:4b`. #3 (OpenRouter) is not in the full runs.

## Observed limits

| Model | Requests/min | Requests/day | Tokens | Source / rate-limit behaviour |
|---|---|---|---|---|
| `gemini-3.6-flash` | Unknown | Unknown | Unknown | No rate-limit headers on a 200 response. Check the AI Studio rate-limit page |
| `qwen/qwen3.8-27b` | Not reported | 1000 (window inferred from reset time 1m26.4s per request) | 8000 per minute (window inferred from reset time) | `x-ratelimit-*` headers. 2195 tokens counted against the limit after one probe, so tokens are likely to bind before requests |
| `nvidia/nemotron-3.5-super-vl:free` | Unknown | 50, shared allowance for free models on this key | Unknown | `GET /api/v1/key` field `free_model_daily_requests`: used 5, remaining 45 after the probe |
| `gemma3:4b` | None | None | Context 4096 as loaded | Local; 54% CPU / 46% GPU, so throughput is the limit |

Maximum image size was not probed for any model (test image: 256x256 PNG).

## Run configuration (identical for all models)

| Setting | Value |
|---|---|
| Prompt version | p1 |
| Temperature | 0 (accepted by all four selected models) |
| Max output tokens | To be fixed with the M4 adapters (the probe used 1024) |
| Image format / size | PNG; render size to be fixed in step 2.14 |
| Retry policy | exponential backoff, max 4 attempts |

## Probe results

```
Probe run 2026-12-04T18:18:32+00:00
Question: 'What colour is this square?' (expected: red)

=== gemini/gemini-3.8-flash
latency : 83.0s
http    : 200
limits  : none reported
response: 'The square is **red**.'

=== gemini/gemini-3.7-flash
latency : 62.9s
http    : 200
limits  : none reported
response: 'The square is **red**.'

=== gemini/gemini-3.6-flash
latency : 2.1s
http    : 200
limits  : none reported
response: 'The square is **red**.'

=== gemini/gemini-3.5-flash
latency : 2.5s
http    : 200
limits  : none reported
response: 'The square is **red**.'

=== gemini/gemini-3.5-flash-lite
latency : 9.4s
http    : 200
limits  : none reported
response: 'This square is **red**.'

=== gemini/gemini-3.1-flash-lite
latency : 1.8s
http    : 200
limits  : none reported
response: 'The square is red.'

=== gemini/gemini-2.5-flash
latency : 0.2s
http    : 404
limits  : none reported
ERROR   : { "error": { "code": 404, "message": "This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).", "status": "NOT_FOUND" } }

=== gemini/gemma-4-31b-it
latency : 9.2s
http    : 503
limits  : none reported
ERROR   : { "error": { "code": 503, "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.", "status": "UNAVAILABLE" } }

=== groq/qwen/qwen3.8-27b
latency : 0.7s
http    : 200
limits  : {'x-ratelimit-limit-requests': '1000', 'x-ratelimit-limit-tokens': '8000', 'x-ratelimit-remaining-requests': '999', 'x-ratelimit-remaining-tokens': '5805', 'x-ratelimit-reset-requests': '1m26.4s', 'x-ratelimit-reset-tokens': '16.462s'}
response: 'The square in the image is **red**.\n\nIt appears as a solid, bright red color against a white background. The image shows multiple instances of this red square (likely due to tiling or repetition), but all are the same shade of red.\n\n✅ Final Answer: **Red**'

=== openrouter/nvidia/nemotron-3.5-super-vl:free
latency : 2.1s
http    : 200
limits  : none reported
response: 'red'

=== openrouter/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free
latency : 2.4s
http    : 200
limits  : none reported
response: 'Red'

=== openrouter/google/gemma-4-31b-it:free
latency : 0.3s
http    : 429
limits  : none reported
ERROR   : {"error":{"message":"Provider returned error","code":429,"metadata":{"raw":"google/gemma-4-31b-it:free is temporarily rate-limited upstream. Please retry shortly, or add your own provider key to use your own limits: https://openrouter.ai/workspaces/default/byok","provider_name":"Google AI Studio","is_byok":false,"provider_error_code":"429","limit_source":"upstream_provider_shared_pool","remedy_hint":"Retry shortly, add your own provider key to use your own limits (https://openrouter.ai/workspaces/default/byok), or route to another provider with provider routing: https://openrouter.ai/docs/features/provider-routing."}},"user_id":"<redacted>"}

=== openrouter/google/gemma-4-26b-a4b-it:free
latency : 0.3s
http    : 429
limits  : none reported
ERROR   : {"error":{"message":"Provider returned error","code":429,"metadata":{"raw":"google/gemma-4-26b-a4b-it:free is temporarily rate-limited upstream. Please retry shortly, or add your own provider key to use your own limits: https://openrouter.ai/workspaces/default/byok","provider_name":"Google AI Studio","is_byok":false,"provider_error_code":"429","limit_source":"upstream_provider_shared_pool","remedy_hint":"Retry shortly, add your own provider key to use your own limits (https://openrouter.ai/workspaces/default/byok), or route to another provider with provider routing: https://openrouter.ai/docs/features/provider-routing."}},"user_id":"<redacted>"}

=== openrouter/particle-ai/particle-1:free
latency : 8.4s
http    : 200
limits  : none reported
response: 'The square is red.'

=== ollama/gemma3:4b
latency : 83.1s
http    : 200
limits  : none reported
response: 'The square is red.'
```

Warm re-run of the local model:

```
Probe run 2026-12-04T18:23:09+00:00
Question: 'What colour is this square?' (expected: red)

=== ollama/gemma3:4b
latency : 3.1s
http    : 200
limits  : none reported
response: 'The square is red.'

=== Vision OK: 1/1
  ollama/gemma3:4b
```

## Candidates not selected

| Model | Provider | Reason | Date |
|---|---|---|---|
| `gemini-2.5-flash` | Gemini | HTTP 404: no longer available to new users | 2026-12-04 |
| `gemma-4-31b-it` | Gemini | HTTP 503: high demand | 2026-12-04 |
| `google/gemma-4-31b-it:free` | OpenRouter | HTTP 429: upstream shared pool rate-limited | 2026-12-04 |
| `google/gemma-4-26b-a4b-it:free` | OpenRouter | HTTP 429: upstream shared pool rate-limited | 2026-12-04 |
| `gemini-3.8-flash` | Gemini | Works, but 83 s on the single probe | 2026-12-04 |
| `gemini-3.7-flash` | Gemini | Works, but 63 s on the single probe | 2026-12-04 |
| `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` | Gemini | Work; backups if `gemini-3.6-flash` quota runs out | 2026-12-04 |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, `particle-ai/particle-1:free` | OpenRouter | Work; backups, but expected to draw on the same daily free allowance | 2026-12-04 |

## Change log

| Date | Change | Reason |
|---|---|---|
| 2026-12-04 | Initial selection of 4 models; `ollama/gemma3:4b` added to `MODELS` | Spec §7 asks for a small/local model; it has no request quota |
| 2026-12-05 | `gemini-3.6-flash` replaced by `gemini-3.1-flash-lite`; OpenRouter dropped from `MODELS` | Observed free limits of 20 requests/day (`gemini-3.6-flash`) and 50/day (OpenRouter) cannot cover the dataset |
| 2026-12-05 | `qwen/qwen3.8-27b` run stopped after 18 answers (10 `api_error`) | Groq free tier limit of 200,000 tokens per day reached (HTTP 429, TPD); about 2,350 tokens per request |

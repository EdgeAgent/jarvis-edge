# The swappable brain — Kevin's Qwen as Jarvis's language model

Jarvis's conversation core (brain.py: routing, gating, repeat-back,
memory grounding) is deterministic. The *language model* behind it
is a replaceable part (llm.py), the same way ears and mouth are.
Kevin's call, 2026-12-14: the default brain is **his own local
Qwen** — no hosted model, no outside service.

## The model on file

`~/workspace/models/qwen4-35b-a3b/UD-Q4_K_M/` — Qwen4-35B-A3B,
Unsloth Dynamic v3.1 GGUF, quant **UD-Q4_K_M**, two shards
(~23.7 GB + ~11.5 GB, **~35.2 GB total**), Apache-2.0.

## Serving it (llama.cpp)

On a host with enough memory (see the hardware note below):

```bash
llama-server \
  -m ~/workspace/models/qwen4-35b-a3b/UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf \
  --host 127.0.0.1 --port 8080 -c 8192
```

(Pointing llama-server at the first shard loads the whole split
model.) It then speaks the OpenAI chat-completions API at
`http://127.0.0.1:8080/v1` — exactly what `QwenLocalLLM` talks to.

## Hardware note — read before promising it a home

The Q4_K_M weights are ~35 GB on disk and need roughly that much
RAM (plus context/KV headroom) to serve. That means:

- **Not this VM** (~7 GB RAM), **not the Acer hub** (8 GB), **not a
  Pi**. The integration is built and tested with a mocked endpoint
  so it runs the moment the model is served on a capable host
  (~40 GB+ RAM, or a GPU host with enough VRAM/RAM split).
- Until then Jarvis runs exactly as before: when the endpoint is
  unreachable the Brain falls back to its deterministic answers.
  Nothing fakes a model answer.

## Config

In the Jarvis config JSON (all optional; defaults shown):

```json
{
  "llm_backend": "qwen",
  "llm_base_url": "",
  "llm_model": "",
  "llm_temperature": 0.7,
  "llm_api_key": "",
  "llm_timeout_s": 120.0
}
```

- `llm_backend`: `"qwen"` (default — local Qwen via llama-server),
  `"openai-compatible"` (any OpenAI-shaped endpoint, e.g. the same
  model served on a LAN host — set `llm_base_url` / `llm_model`,
  and `llm_api_key` if it asks for one), or `"none"` (no model:
  the deterministic Brain alone, the pre-swap behaviour).
- Empty `llm_base_url` / `llm_model` mean the backend's own
  defaults (`http://127.0.0.1:8080/v1`, `qwen4-35b-a3b-ud-q4_k_m`).
  Serving on another machine = set `llm_base_url` to that host.

## What the model is — and isn't — allowed to do

Grounded or silent (brain.py principle 4) still governs. The Brain
asks the model only to *phrase* answers from recalled
Memory-in-a-Box context, with the context as its only source. If
memory has nothing, the Brain admits it and the model is never
consulted — it never answers from its own weights.

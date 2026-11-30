# xwing llama.cpp server smoke test

`tools/smoke-servers.sh` is a small read-only probe for llama.cpp-compatible HTTP
servers on xwing. It sends only `GET /health` and `GET /v1/models`. It never sends
generation requests, and it never starts or stops a service.

Exit status is 0 when every probed endpoint is reachable and `/health` returns
HTTP 200, otherwise 1. A reachable endpoint that answers `/v1/models` with 401 or
403 is reported as such but does not fail the run: pass a key file to check the
model list too.

## Run it

```sh
bash -n tools/smoke-servers.sh                  # syntax check only

tools/smoke-servers.sh                          # both defaults below
tools/smoke-servers.sh 127.0.0.1:1234           # loopback only
tools/smoke-servers.sh 127.0.0.1:1235           # forwarded endpoint
tools/smoke-servers.sh '100.108.99.47:18302|/home/scott/.config/kipnerter-canary/api-key'
SMOKE_API_KEY_FILE=/home/scott/.config/kipnerter-canary/api-key tools/smoke-servers.sh
SMOKE_TIMEOUT=10 tools/smoke-servers.sh 127.0.0.1:1234
```

Endpoint syntax is `[http://]HOST[:PORT][|KEY_FILE]`. The optional `KEY_FILE`
holds a Bearer token; it is read locally and never printed. The script accepts
`http://` URLs as well as bare `HOST:PORT`. There is no dependency beyond `curl`
and common coreutils.

Defaults:

- `127.0.0.1:1234` - LM Studio REST front end (loopback, no auth required).
- `100.108.99.47:18302` - locally built ROCm `llama-server` (tailnet address,
  `/v1/models` requires the API key).

## Serving flags observed on xwing

Captured from the running process command lines on 2026-11-28. Secret values are
redacted; only the key file path is shown.

### LM Studio backend (Ornith 35B)

LM Studio 0.4.28+2 runs as `lm-studio --run-as-service` and listens on
`0.0.0.0:1234`. Its bundled llama.cpp backend listens on `127.0.0.1:41477`:

```sh
--model /home/scott/.lmstudio/models/mudler/Ornith-1.5-35B-A3B-APEX-MTP-GGUF/Ornith-1.5-35B-A3B-APEX-MTP-Compact.gguf
--host 127.0.0.1 --port 41477
--api-key <redacted> --verbosity 3 --no-webui --jinja
--chat-template-file /home/scott/.lmstudio/.internal/temp/lmstudio-chat-template-XHU3SG/chat-template.jinja
--lazy-mode auto
--ctx-size 65536 --ctx-checkpoints 32
--n-gpu-layers 0 --n-cpu-moe 0 --main-gpu 0 --tensor-split 0 --split-mode layer
--batch-size 2048 --ubatch-size 512 --threads 9 --parallel 4
--cache-type-k f16 --cache-type-v f16 --flash-attn on
--kv-offload --kv-unified --load-mode mmap+mlock
--spec-type draft-mtp --spec-draft-n-max 3 --spec-draft-n-min 0 --spec-draft-p-min 0
```

Backend binary:
`/home/scott/.lmstudio/extensions/backends/llama.cpp-linux-x86_64-amd-rocm-avx2-2.83.0/llama-server`.

### Local ROCm build (MiniCPM5 1B)

`/home/scott/git/llama.cpp/build-rocm/bin/llama-server`, listening on the tailnet
address only (`100.108.99.47:18302`), so `127.0.0.1:18302` is not a valid probe
target on xwing:

```sh
--model /home/scott/.lmstudio/models/openbmb/MiniCPM5-1B-GGUF/MiniCPM5-1B-Q4_K_M.gguf
--host 100.108.99.47 --port 18302
--api-key-file /home/scott/.config/kipnerter-canary/api-key
--ctx-size 2048 --threads 2 --threads-batch 2 --parallel 1
--batch-size 128 --ubatch-size 128
--device ROCm0 -ngl 99 --no-webui
```

The live MiniCPM process uses `-ngl 99 --device ROCm0` (full GPU offload), not a
CPU-only `-ngl 0` launch. Flags above are from the running process, not from a
saved launch script.

## Caveat: the NPU on :1236 is a different runtime

`127.0.0.1:1236` is served by `/home/scott/bin/npu-qwen-api.py` under
`/media/scott/data/ryzen-ai-venv/bin/python` (Ryzen AI NPU), not by llama.cpp.
It may answer `/health`, but its model list and flags are not comparable to the
llama.cpp servers above. Do not treat a probe of `:1236` as a llama.cpp check.
Keep `:1234` and `:18302` as the llama.cpp endpoints for this smoke test.

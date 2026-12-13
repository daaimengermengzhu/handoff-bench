# Handoff

[Replay the 13:31 arrival](https://daaimengermengzhu.github.io/handoff-bench/#case/A11/receipt) · [All results](https://daaimengermengzhu.github.io/handoff-bench/#results) · [Run plan](lab/protocol.md)

A print shop's van arrives one minute after a cutting bay starts. A local Qwen model returned the old start time even after its tool found a later bay. Handoff lets you step through that exact conversation, change one constraint and compare four agent designs.

Open `index.html` directly or use the link. No build, login, telemetry or live inference runs in the reader. Each replay comes from an actual recorded agent run on fictional data. Click a span to inspect the tool result, token counts or model choices. “Download this run” exports both the order and the measured events. The first two tickets also served as exploratory cases.

| Design | Exact / 24 | False promises / 12 | Tokens | Median wall time |
| --- | ---: | ---: | ---: | ---: |
| Split reads | 2 | 10 | 25,966 | 3.895 s |
| One read | 2 | 10 | 23,710 | 3.183 s |
| Copy receipt | 20 | 3 | 24,470 | 3.171 s |
| Direct result | 24 | 0 | 8,160 | 0.974 s |

Direct result only asks the model to choose a service. A calculation supplies the final fields. In 12 separate routing controls, 11 succeeded. The other one attempted two tools, so the program declined to issue a quote. All outcomes, including failures, are in [runs.js](runs.js). Source hashes, trace IDs, span IDs, model usage, observed outputs, event timings and the exact execution order are included. The Sentry workspace remains private.

## Run the agent

Use Python 3.12 and a local llama.cpp server. The browser, Sentry dashboard and model server do not depend on one another. The agent's only application endpoint is loopback. From this directory in a fresh virtual environment:

```sh
python -m pip install -r lab/requirements.txt
python -B lab/test_lab.py
```

The reference run used [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) for Windows with Vulkan, 28 GPU layers and [Qwen3-4B-Instruct-2507 Q4_K_M](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9). The GGUF has SHA-256 `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`. Bring your own copy under the applicable model license. The model and server are not redistributed.

```sh
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --alias Qwen3-4B-Instruct-2507 --offline --host 127.0.0.1 --port 18489 --cors-origins http://127.0.0.1:18489 --no-ui --no-slots --jinja --cache-ram 0 -t 4 -c 8192 -b 512 -ub 128 -ngl 28 -fa on --cache-type-k q8_0 --cache-type-v q8_0 --temp 0 --seed 22 --parallel 1 --timeout 95 -n 512
```

In a second terminal, try one ticket, then run the complete blocks. The study warmed up the server with a short completion before each block. For strict reproduction, restart it between the primary block and controls. The lab refuses to overwrite a run.

```sh
python -B lab/bench.py --only A11 --out pilot.jsonl
python -B lab/bench.py --out primary.jsonl
python -B lab/bench.py --controls --out routing.jsonl
python -B lab/summarize.py primary.jsonl routing.jsonl comparison.js
```

To browse new results, open the generated data with a copy of the reader pointing to `comparison.js`. The narrative in this published reader describes the supplied run. Do not reuse its conclusions without rechecking the numbers. Timing and model decisions may vary across hardware, inference builds and prompt formats.

## Sentry instrumentation

The default transport discards envelopes locally. To send the synthetic spans, configure your own lab project's `SENTRY_DSN` outside the repository and add `--send` to a bench command. The code applies an attribute allowlist and disables automatic application integrations, exception uploads and session tracking. Use only the supplied fictional workload. No customer input is needed. A successful envelope response means accepted for processing, not guaranteed indexing.

[Manual instrumentation](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/) in [capture.py](lab/capture.py) and [worker.py](lab/worker.py) starts a fresh trace and a conversation per agent run. Model requests, normalized synthetic tool calls, tool results and token counts sit under `gen_ai.invoke_agent`. Open Explore → Agents in Sentry. Filter a conversation by batch, ticket and design. Compare `read_order.checked` with the arguments for `report_pickup`. The parent has `bench.exact`, `bench.mismatch` and `bench.false_promise`. A valid HTTP response can still be a wrong quote.

## Verification and credit

The independent minute replay and the receipt agree on the full workload and on 10,000 additional generated scheduling checks. The reader was exercised in Chromium, Firefox and WebKit at ten viewport widths. Each browser also rendered every primary run. The study comprises 96 primary runs and 12 controls, with 180 measured model calls in total. Earlier exploratory runs and warmups are excluded.

The shop scenario borrows fictional rates from [PressFit](https://github.com/daaimengermengzhu/pressfit). This is a separate Python tool agent, benchmark and offline reader. Codex implemented the experiment and wrote the report. Test evidence comes from executed inference calls, not generated measurements. Code is MIT. Bricolage Grotesque and IBM Plex Mono are bundled with their SIL Open Font Licenses under [fonts](fonts/).

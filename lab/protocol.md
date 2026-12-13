# Handoff bench · primary run plan

The exploratory A10/A11 runs showed a model using a 13:30 bay after a 13:31 arrival, even with a checked receipt. Those trials informed this test. No claim of a blinded or production evaluation. The two pilot cases stay in the 24. Pilot calls themselves stay out of the scores.

## Workload

Each of six boundaries is tested on both sides at two clock offsets. All work is fictional. Every pair flips between MEETS and a non-MEETS result. This is a deliberately adversarial timing sample, not a shop's mix of real orders. Availability means an exact start, capacity and duration, in that order. A feasible slot can still miss pickup. NO_STOCK precedes NO_SLOT. For blocked results both time fields must be "-".

## Comparisons

1. Split. Read ticket and bays with separate tools. The model may issue both calls at once. Ask it to report the three fields.
2. Joined. One read delivers the same two documents. The reporting step stays.
3. Receipt. Same joined read, plus an exact checked result and reasons. The model still reports the fields.
4. Dispatch. The model chooses a service out of three. A tool returns the answer directly. The model no longer transcribes it. This is an end-to-end alternative design with a different prompt and schema. It is not an improvement to arithmetic inside the model.

The first three use the same instruction and reporting schema. Dispatch can also select a paper count or a bay timetable. A wrong route, omitted tool call or malformed reply counts as a miss. No retries or edits to answers. The grade compares the complete returned object with an independent minute-by-minute replay. The agent never sees that replay. A false promise means the returned status is MEETS when the reference is anything else.

## Measurement

- 96 primary runs in one process. Order is fixed in `bench.schedule`. All 24 permutations occur once. All methods use the same local model and same user question. Server startup, warmup, file writes and final Sentry flush fall outside the agent timer. Timings include tool execution and SDK work inside the agent turn. Network delivery is asynchronous.
- Report exact matches, false promises out of twelve non-MEETS orders, paired successes, median elapsed ms, total prompt plus completion tokens reported by the inference server and model call count. Sum all turns. Local inference has no provider token invoice. GPU time and power are not priced here.
- Separately route 12 different questions through Dispatch, four per tool, with fresh process and warmup. These control for an agent that always picks quote_pickup. Do not include them in the primary score.
- One greedy generation per decision, no sampling intervals and no claim of out-of-distribution accuracy. Relevant limitations include shared scenario templates, rigid schemas, deliberately small model, host load, a single machine and the absence of multi-job contention.

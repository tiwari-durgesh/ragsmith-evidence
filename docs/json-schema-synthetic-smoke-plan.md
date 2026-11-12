# One-request synthetic schema and log-probability smoke plan

Prepared after publication of the restart plan at public commit
`c21a6ea448a5435656de4d8ea766b232a4ae0ced`. The published plan's exact-file SHA-256
is `3bc9406feb3eba6ee41418ffd5f7355ce8d2ce7bcee59b641fbe232134eec57b`.

The author approved only this one-request smoke on November 12, 2026, and asked
to execute it manually with Codex and VS Code closed. The plan and script are
committed and hash-locked first. Preparation starts no model. This smoke does
not consume the calibration restart allowance and does not authorize that
restart or evaluation release.

## Fixed request and scope

Use `scripts/smoke_json_schema_once.py` with one invented requirement, one
invented document and one invented evidence identifier. The question asks for
an invented stock balance in 2026. Its invented canonical source row contains
23 invented units. No development or evaluation case, label, source excerpt,
coordinator assignment or answer record is read. There is no correctness score
or calibration. The existing production prompt and exact accepted schema recipe
are used with one required answer and the supplied synthetic identifier enum.

## Execution after approval

Verify the frozen code, pinned Qwen2.5-1.5B Q4_K_M, llama-server and tokenizer
hashes. Require at least 2.41 GiB Available RAM before startup. Use the recorded
loopback-only server settings, including six threads, one slot, context 4096,
batch and microbatch 128, greedy decoding, seed 1729, 384 output tokens, and raw
pre-sampling log-probabilities. Retain the recorded runtime memory guards.

Send exactly one `/completion` request containing `json_schema`. Preserve its
schema/hash and exact request before sending, then preserve the raw response.
Use the real strict parser to check the response and compute the value-token
confidence from returned log-probabilities. This tests acceptance of the schema
request and the returned contract. It does not establish answer quality or
guarantee successful formatting for every subsequent request.

Save all records under the separate Git-ignored folder
`data/evaluation/generated/json-schema-one-request-smoke/`. A private
`smoke.claim` prevents automatic repeated model-start attempts. The script
touches neither the original calibration `run.claim` nor the reserved restart
namespace. HTTP readiness polling is permitted; completion retries, repairs,
alternate schemas and parameter changes are excluded. On refusal or failure,
preserve the records and stop for review.

After separate approval, the command from the repository root will be

```powershell
.\.venv-api\Scripts\python.exe .\scripts\smoke_json_schema_once.py --approved-one-request-smoke
```

The approval flag records the operator's acknowledgement of the author's
one-request smoke approval. No script execution or model start is part of this
preparation. The calibration restart continues to require separate approval.

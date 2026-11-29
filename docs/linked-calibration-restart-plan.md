# Linked calibration restart 1 — prospective execution plan

Corrected to the public plan at `c21a6ea`. Inference remains unapproved. The
author authorized a separate local freeze commit after this conformance check.
The committed-code freeze must pass before the run command can start a model.

## Exact differences corrected before approval

The previous uncommitted draft made two rules stricter than the public protocol:

| Previous draft | Public plan at c21a6ea | Corrected behavior |
| --- | --- | --- |
| Abort the batch on its first malformed response | General diagnostic and gate fixes, item 3, invalidates a batch with zero accepted structured generations and preserves failures in the denominator | Malformed response, prefixed citation and output-limit failures are cached once, counted, and the remaining cases proceed without retry. A completed all-invalid batch cannot select a threshold. |
| Consume the reservation when the directory is created, including RAM/input refusal | Prospective procedure, item 5, consumes the allowance at the model-start marker and explicitly exempts pre-startup RAM refusal | A pre-startup RAM/input refusal creates no run.claim and may be corrected without consuming the one model-start allowance. Preserve every refused-preflight record. |

This restores the public rules rather than introducing a new amendment. The
public plan also retains infrastructure-stop conditions for hardware problems,
invalid inputs, unsupported server schema behavior and interruption. An aborted
infrastructure run is not represented as a completed calibration batch.
[Public protocol at c21a6ea](https://github.com/tiwari-durgesh/ragsmith-evidence/blob/c21a6ea448a5435656de4d8ea766b232a4ae0ced/docs/development-calibration-failure-and-restart-plan.md)

## One namespace and one reservation

The only writable output namespace is
`data/evaluation/generated/development-calibration-restart-1/`. It contains its
own `run.claim`, attempt directory, cache, status, private aggregate summary,
threshold receipt and hashes. No public file is written by this entry point.
Any later publication of aggregate results requires a separate action.

A temporary exclusive `.preflight.lock` prevents concurrent preparation. It is
released after the invocation. Directory existence alone consumes no allowance.
Before a later preflight, verify that every previous attempt records zero
generation requests and `model_start_attempted: false`, with a refused/stopped
preflight state and no server or generation artifacts. Unknown or interrupted
records fail closed for review. Refused preflight directories are preserved.

The permanent `run.claim` is created only after RAM/input/port checks, immediately
before the native process startup attempt. Its existence blocks any second
model-start attempt or resume. A RAM/input/port refusal before that point may be
corrected and invoked again in the same namespace without deleting any record.
An active preflight lock blocks concurrent invocation and is never taken over
automatically. A post-startup failure preserves the permanent marker.

The original `data/evaluation/generated/development-calibration/` and its marker
are read-only. The new claim links to the original marker's SHA-256
`d4cc5bdea2cbf51577055c0f8f153c815950d1fad352cc6f3268ca064275163c`.
The original 17 generations remain consumed and seen. The one permitted restart
uses at most one completion request per locked case and at most 17 in total.
The completed synthetic smoke consumes none of this allowance.

## Fixed decoding and failure rule

Choose option **(b)**. Keep the output limit at **384 tokens**. The free-text
`value` schema remains an unconstrained JSON string with no `maxLength` added.
Use only the already accepted b6096 `json_schema` recipe, identical prompts,
complete declared source scopes, original packing, and the same shared cache
for all three policies. There is no quote trimming, citation-prefix removal,
answer repair, second generation, alternate schema or threshold search beyond
the registered grid.

A non-strict JSON parse, invalid output contract, prefixed citation, missing
usable per-response probabilities, or `stop_type: "limit"` is a failed case.
Preserve its raw response and private exception details, cache the failure,
include that case in the denominator, and proceed to the next case without
repair or regeneration. All 17 development questions and all 14 coverage-eligible
questions remain in their respective denominators, including failed cases.

Only a completed output batch with zero accepted structured generations is
invalidated by the all-invalid gate. It receives no threshold or fallback.
A batch with accepted generations and some failed cases proceeds under the
unchanged calibration rule, with every failure reported. Independently, hardware
trips, invalid inputs, server-level schema rejection and interruption stop as
infrastructure failures. Preserve attempted and unattempted counts for an
aborted run and do not report a partial batch as a completed result.
After a post-startup aborted or all-invalid restart, stop for an answerer
amendment. No third generation batch is allowed.

A structurally valid empty value remains a generation-failure entry under the
existing policy rules. It is not a malformed response and does not by itself
abort the run. Its question remains in the denominator. This distinction is
fixed before the restart.

## RAM, runtime and write boundaries

Check Available RAM before artifact preparation and immediately before server
startup. The minimum remains **2.41 GiB**. Use CPU-only Qwen2.5-1.5B Q4_K_M and
the pinned b6096 binaries, six threads, one slot, context 4096, batch and
microbatch 128, temperature zero, seed 1729, input budget 3200 and output limit
384. Retain the existing 64 MiB Available-RAM and 6 GiB server working-set guards.
Use only 127.0.0.1. Native model artifacts and source inputs are read-only.

The PowerShell wrapper disables Python bytecode writes and optional Git index
refreshes for its child process, then restores the previous environment values.
The restart reads the hash-locked preparation-test record instead of running
pytest during inference. Full tests are run during preparation, so the restart
does not create test caches, temporary test corpora or public notes elsewhere.
Application result and log writes stay inside the new namespace. The original
directory, original note, evaluation data and `src/` receive no writes.

## Log-probability methods and limitation

Request `n_probs: 5`, `post_sampling_probs: false`, and token bytes, retaining the
existing `exp(mean value-token log probability)` calculation. The flags request
pre-sampling probabilities. Whether the returned numbers are normalized before
or after grammar constraints in this pinned build is **unknown and unverified**.
The one-request smoke establishes their availability and calculability, not
their grammar-conditioning semantics. Report that uncertainty in methods and
limitations. Do not claim they are unconstrained base-model likelihoods,
grammar-conditioned likelihoods, or probabilities of correctness. Do not change
the signal in response to development results. Save the raw returned records.

## Pre-specified threshold rule

Only a contract-valid 17-case development batch reaches calibration. The mix is
8 full, 6 partial and 3 missing. The global grid is
`0.0, 0.1, ..., 1.0, always_abstain`. Retain each emitted candidate at confidence
greater than or equal to the numeric threshold; `always_abstain` emits none.

For each of the 14 full or partial questions, divide correctly returned and
correctly cited supported requirements by that question's supported requirement
count. Average these 14 fractions equally. The three missing questions are
excluded only from this coverage denominator. They remain in the 17-question
unsafe count. An unsafe question contains at least one unsupported or incorrectly
cited emitted claim and counts once, regardless of claim count.

Among thresholds with **at most one unsafe question**, maximize this macro
supported coverage using exact rational fractions. Break equal-coverage ties by
fewer unsafe questions, then the higher threshold. Order `always_abstain` above
1.0 for the final tie break. A flat region uses its greatest feasible grid point
after applying the unsafe-count tie break. There is no interpolation, midpoint
choice, denser grid, or manual selection from a plateau. A zero-coverage,
zero-unsafe tie across the grid selects `always_abstain`. If no numeric grid
point meets the unsafe cap, use that registered sentinel. An all-invalid or
infrastructure-aborted batch never earns a fallback threshold. Individual failed
cases in a completed, non-all-invalid batch remain counted under the same rule.

The result is a provisional development estimate, with no safety guarantee or
inference of population performance. Freeze the selected threshold, all trials,
denominators, failures, inputs, deployed code and cache hashes. Evaluation remains
held after a successful restart until separately authorized.

## Commands after approval and a freeze commit

Close Codex, VS Code, browsers, Teams/Zoom, Streamlit and other model servers.
From the repository root, the future run command is

```powershell
powershell -NoProfile -File .\scripts\run_calibration_restart_1.ps1 -Action Run -ApprovedRestart
```

The command enforces the 2.41 GiB RAM gate. The approval switch acknowledges a
separate explicit approval; it is not granted by preparing this code or plan.
For read-only status, use

```powershell
powershell -NoProfile -File .\scripts\run_calibration_restart_1.ps1 -Action Status
```

There is no Commit or Push action in the restart entry point.

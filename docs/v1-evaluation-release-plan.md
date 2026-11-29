# Frozen v1 evaluation release and execution plan

Planning only. Option A retains the valid development-calibration fallback,
`always_abstain`. No release, implementation, model start, inference, tuning,
commit or push is authorized by this document. The original preregistration,
amendments, public manifest and compatibility freeze remain unchanged.

## Current commitments and release prerequisites

The companion `docs/v1-evaluation-freeze-inventory.json` enumerates each current
tracked code/configuration/test/specification file, the private reservation and
development artifacts, all 142 files covered by the restart's hash manifest, and
the three native artifacts, with exact SHA-256 values. For tracked files it lists
both Git blob bytes and deployed checkout bytes to distinguish LF/CRLF. The
frozen `src/` tree object is `3261c6087757b9f3d9aed1166e264de45ac4f479` (a Git
tree ID, not SHA-256). The inventory is a planning snapshot, not a replacement
freeze manifest; pending artifacts have no invented hashes.

The inventory lists 186 tracked files, 157 private files by path and hash only,
and three native artifacts. Its exact-file SHA-256 is
`e120f45d465db56646d4b0d3ed20a7dd380a3230be77bed79847c7f241552b8d`.

Key commitments:

| Artifact | Digest |
| --- | --- |
| Held evaluation ordered IDs, canonical JSON SHA-256 | `c58faa4aa53f881ae60775bfb5d857d80f94ef30d22ee8348fb58bf276836715` |
| Frozen source-only pool file SHA-256 | `64a4d4b274ce3a78187583b73a012a715b058119e710800a9ff17d50e31986e3` |
| Coordinator reservation file SHA-256 | `f0f0e6557c79c50869a88e1855f60b5bce5c49e29c1deab8abab7ab5586f179c` |
| Compatibility freeze SHA-256 | `392bed27b869a3e5f232a56c12d4ae6a104cc2262123e35527bda71a6d951ee2` |
| Valid restart threshold receipt file SHA-256 | `91b8bafc22a435d85e09d4feab40f4d572944c2a14455e21986f2f6cc85cf251` |
| Valid restart private hash manifest SHA-256 | `15f70486c59ac4166bce1f2beaec9ec330926b407adc855aa1815f3e6af347c4` |
| Model SHA-256 | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| llama-server.exe SHA-256 | `f914f66e4886d3eb6dba76c0285a26d07b3943ac93152d72b470fe3d87ece41c` |
| llama-tokenize.exe SHA-256 | `5126b4ed092a216b398d1487cbb3ae2a430bbce9e785f092b917719fcc06aa94` |

Read-only verification confirms that the held digest equals the private
allocation receipt and public selection record; the receipt references the
unchanged source-only pool, coordinator reservation, selection helper and
development packet. Evaluation remains unmaterialized. This is a verified
commitment chain, not an independent reconstruction of held case membership.
No evaluation questions or source contents were inspected during this check.
After separately approved materialization, recompute the ordered-ID digest and
compare before any reviewer access or inference. A mismatch blocks release/use;
never reselect to obtain a different allocation.

Before release, finish and hash-lock the following currently pending items:

1. A separate evaluation-only adapter and PowerShell entry point, proposed as
   `app/research/evaluation_run.py` and `scripts/run_v1_evaluation.ps1`. The
   calibration orchestration is hard-coded for 17 cases; it is not an evaluation
   launch command. Reuse frozen retrieval, packing, parser, candidates and policy
   functions without changing their behavior. Test only synthetic fixtures.
2. A passing preparation-test receipt and exact deployed Python/dependency
   inventory, including the environment versions actually used. Python 3.11
   remains unverified.
3. Generic blind author/reviewer forms, validator/lock configuration and
   annotation guidelines for the 26-case study; record their exact hashes before
   use. No model outputs, selection strata or the other annotator's labels in
   blind packets.
4. A final evaluation freeze manifest linking every current inventory hash, the
   receipt selecting `always_abstain`, the execution plan, new adapter/wrapper,
   preparation tests and dependency inventory. Record its own hash outside it.
   Historical null thresholds and pre-run flags in the old compatibility
   snapshot are historical; the new manifest must explicitly link the accepted
   restart receipt rather than edit that snapshot or load a demo threshold.

These pending hashes cannot be supplied before the artifacts are implemented,
tested and frozen. Release approval and implementation approval remain separate
from inference approval. No model should start merely because a packet is
released for human annotation.

## After release, before inference

Materialize exactly the existing held assignment from the hash-locked pool and
seed-1729 source-only procedure. Require its pre-existing ordered-ID commitment,
26 cases (12 full / 9 partial / 5 missing), at most five per excerpt group,
development/evaluation disjoint groups and no fact reuse. Do not consult system
output or substitute questions. The allocation helper used for this natural
study must be reproduced exactly; an older generic 30/20 conflict-stratum helper
is not an interchangeable release implementation.

Create and hash the private packet, full declared source scopes, ordered
requests and corpus manifests. Obtain and lock independent primary and reviewer
labels before comparison, retain raw agreement and Cohen's kappa, then retain
adjudication and requirement-level evidence locks. Do not drop difficult or
disputed questions. A source/label issue that cannot be resolved without
changing the frozen design blocks progress for a decision. All 26 evaluation
cases need independent human review before paper results. Account for the
author's existing nine-hour cap; reconcile cumulative time before labeling and
pause under the adopted cap rule rather than change composition.

Before inference, freeze all newly materialized file bytes and label/evidence
locks in a run-input manifest. Gold values, anchors, labels and reviewer records
are scoring inputs only; they must not enter retrieval, prompts or candidates.
The primary partial-stratum denominator is nine; all supported-question coverage
uses the 21 full/partial questions. Planned requirement counts are 52 total,
33 supported and 19 absent, subject to validating the frozen source-based gold
without changing questions. Preserve every original case and denominator.

## Proposed single-use execution

The future wrapper will have read-only Status and separately approved Run
actions. Example commands below are **proposed, not implemented or runnable**:

```powershell
powershell -NoProfile -File .\scripts\run_v1_evaluation.ps1 -Action Status
powershell -NoProfile -File .\scripts\run_v1_evaluation.ps1 -Action Run -ApprovedEvaluation
```

Close Codex, VS Code, browsers, Teams/Zoom, Streamlit and other model servers.
Enforce at least 2.41 GiB Available RAM before preparation and again immediately
before startup. Check inputs, hashes, held roster, threshold receipt, code,
runtime identity and free loopback port first. Refused preflights preserve a
record without consuming the model-start allowance.

Use a new git-ignored namespace, proposed as
`data/evaluation/generated/v1-evaluation/`, with its own exclusive temporary
preflight lock and permanent `run.claim`. Create the permanent claim immediately
before the native model-start attempt, linking the input freeze and development
threshold receipt. An existing permanent marker prohibits another start or
resume; retain it after failure. Never write into either calibration namespace.

Keep Qwen2.5-1.5B Q4_K_M, llama.cpp b6096, six CPU threads, one slot, context
4096, batch/microbatch 128, greedy temperature zero, seed 1729, input budget
3200, output limit 384, and the same JSON-schema recipe and prompts. Keep
loopback-only HTTP, 240-second completion timeout, 64 MiB running Available-RAM
guard and 6 GiB server peak-working-set guard. Do not lower guards or attach to
another server.

Process the 26 locked requests deterministically. Retrieve and pack complete
evidence units with the frozen code, record packed prompt/schema hashes before
each request, and attempt exactly one completion per case in a completed batch.
Cache successes and terminal failures persistently. Apply never-abstain,
confidence-abstainer and graded-sufficiency policies to the same packed evidence,
decomposition and cached candidates. Cache replay must make zero completion
requests. The confidence policy loads `always_abstain`; there is no evaluation
threshold grid, calibration, repair, retry or manual intervention in answers.

The measured development run took about 17.5 minutes for 17 cases; linear scaling
is about 27 minutes for 26. Reserve roughly 30–60 minutes of unattended machine
time, excluding human annotation and wrapper preparation. Evaluation prompt and
output lengths are unknown; the existing 240-second per-request timeout permits
up to 104 minutes for completion requests alone. This is an estimate, not a new
timeout or a guarantee of successful completion.

## Failures and reporting

Output-limit/context truncation, non-strict output, invalid contracts/citations
or unusable probabilities are terminal case failures, retained in cache and all
registered denominators. Continue to later cases without repair or regeneration.
Record generation failure separately from deliberate policy abstention: a
failure emits no scored claim and earns zero coverage for supported requirements;
zero emitted-claim unsafe count does not make a failed generation successful.
Even the never-abstain baseline can emit no answer after an infrastructure or
generation failure; disclose those failures rather than invent fallback text.

Hardware trips, invalid/mutated input, unsupported server-level schema behavior
or interruption stop the batch and preserve attempted, accepted, failed and
unattempted counts. Do not present an incomplete batch as complete. A completed
all-invalid batch fails the execution gate; stop for a decision without an
automatic restart. A completed mixed batch retains every failure in its fixed
denominators and is reported once. This does not authorize a new answerer or
another generation batch.

Publish only aggregate counts, metrics, limitations and file hashes; private
cases, labels, source anchors, caches and raw outputs stay ignored. Preserve
both calibration incidents and the constrained-decoder correction in methods.
The final report may describe this frozen implementation's observed coverage,
emitted-claim risk, citation correctness, generation failures and limitations on
the declared sample, including poor or negative results. Keep the original
primary metric and risk definitions, with inference withheld under the adopted
identity/independence limitations. Constructed conflict tests, if separately
authorized, stay separate from natural-study results.

The confidence baseline is **trivially always-abstain**, with zero returned
coverage and no emitted unsafe claims by construction. Its zero risk provides
no learned confidence discrimination or safety guarantee. A comparison against
it cannot establish superiority over a useful confidence-selective answerer.
No claims of question independence, report disjointness, generalization to other
documents, production readiness, statistical superiority or financial safety
are allowed. No post-hoc exclusions, scope narrowing, model changes or pooling
of original and corrected generations. Returned log-probability grammar
conditioning remains unknown; do not describe confidence as a correctness
probability.

## Aggregate-note pre-push scan

Scanned commit `1236acd2399d45103449c0536c4beda0d6ad820e`, whose sole changed file
is `docs/development-calibration-restart-1-aggregates.json`. No credentials,
private annotation fields, personal Windows profile paths, data/model files,
`.env` or local configuration were found in that commit. The existing private
push guard passed in a local dry verification; no push was attempted. The old
rejected `docs/development-calibration-aggregates.json` remains untracked and
excluded. This scan does not authorize pushing later unreviewed files.

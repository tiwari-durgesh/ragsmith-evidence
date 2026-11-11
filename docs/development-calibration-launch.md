# Local development calibration commands

The original completed batch has been rejected as an invalid calibration gate.
Its generated public summary stays uncommitted and the existing run marker
blocks another Run. Read the prospective incident and single-restart procedure
in [the incident plan](development-calibration-failure-and-restart-plan.md).
The restart requires separate explicit inference approval and its own linked
namespace. The original Commit action rejects legacy summaries lacking proof
of an accepted structured generation.

Run from the repository root in Windows PowerShell. Close Codex, VS Code,
web browsers, Teams or Zoom, Streamlit, and any other model servers first.

```powershell
powershell -NoProfile -File .\scripts\run_development_calibration.ps1 -Action Run
```

The wrapper checks for at least 2.41 GiB Available RAM before input preparation
and again immediately before server startup. It verifies the code freeze,
development labels, requirement evidence, model, server, and tokenizer hashes.
It preserves complete source scopes and uses the same decomposition, retrieval,
packing, and generated candidates across the three policies. The local server
uses six threads, one slot, context 4096, batch and microbatch 128, greedy
decoding, seed 1729, and at most 384 generated tokens on 127.0.0.1 only.

There is one completion attempt per development case. Policy scoring and replay
read the saved candidates. The fixed threshold grid and original tie breaks
apply to all 17 cases with macro supported coverage over the 14 full or partial
cases and at most one unsafe question. The explicit always-abstain grid entry
is the fallback. The full test suite runs after the server is stopped and
before the threshold receipt is finalized.

In another PowerShell window at the repository root, inspect progress with

```powershell
powershell -NoProfile -File .\scripts\run_development_calibration.ps1 -Action Status
```

Status is read-only and reports the current stage, completed cases, generation
attempts, and completion or failure state. It also works with Codex closed.

After a completed run, commit the explicit aggregate file locally with

```powershell
powershell -NoProfile -File .\scripts\run_development_calibration.ps1 -Action Commit
```

This command requires an empty Git index and branch `codex/public-progress`,
checks the source tree and the completed summary hash, and stages only
`docs/development-calibration-aggregates.json`. Keep other work unstaged.

## Outputs and failure handling

Private records are under the Git-ignored directory
`data/evaluation/generated/development-calibration/attempt-*/`. They include
status, RAM preflight, runtime and dependency inventory, source snapshots and
index, requests, packing, raw completion requests and responses, the generation
cache, failure records, all policy outputs, grid results, test log, threshold
receipt, and hash manifest. The threshold receipt includes denominators,
failure counts and input/output hashes. Evaluation material stays held.

The public file is `docs/development-calibration-aggregates.json`. It contains
aggregate counts, scores, the threshold, grid results, and hashes, including
aggregate graded behavior on prose and fiscal-quarter requirements. Labels,
sources, case IDs, anchors, and generated text stay in private storage.

If RAM preflight fails, close more apps and run again after memory improves.
If a hardware guard, invalid input, or interruption stops a model-start attempt,
read Status and return that result for review. Preserve the private run folder
and `run.claim`. An existing model-start marker blocks rerunning or resuming
the generation batch. A malformed model completion is retained as one terminal
generation failure, with its case in the denominator, and receives no retry.
During execution, the recorded guards stop the server below 64 MiB host
Available RAM or above a 6 GiB server peak working set. The 2.41 GiB startup
threshold remains fixed.

Python 3.11 remains unverified. Labels and development results are provisional,
single-annotator. The fixed year-only graded verifier leaves periods or prose
it cannot certify unverified. This command prepares no evaluation packet.

# V1 evaluation wrapper preparation

Preparation only. Evaluation remains held. No inference or release authorization
is granted by this file or by the wrapper's approval switch. The accepted v1
model, prompts, output budget, parser, verifier, contradiction policy, schema and
threshold remain unchanged. The confidence policy is `always_abstain`.

## Implemented entry points

From the repository root, read-only status is:

```powershell
powershell -NoProfile -File .\scripts\run_v1_evaluation.ps1 -Action Status
```

Only after separate release and inference approvals and the final input freeze:

```powershell
powershell -NoProfile -File .\scripts\run_v1_evaluation.ps1 -Action Run -ApprovedEvaluation
```

The second command is deliberately blocked by the current preparation freeze:
`release_authorized` and `inference_authorized` are false and no run-input
manifest is supplied. Neither the command-line switch nor a materialized packet
can override those gates. There is no materialization, selection, calibration,
Commit or Push action in this entry point.

Close Codex, VS Code, browsers, Teams/Zoom, Streamlit and other model servers
before any separately authorized inference. Available RAM must be at least
2.41 GiB before preparation, after corpus preparation and immediately before the
model-start marker. The pinned shared server retains the existing running
memory guards, loopback binding, one slot, six threads, context 4096,
batch/microbatch 128, input budget 3200, greedy seed 1729 and output budget 384.

## Future input contract, not created during preparation

A later committed final freeze must contain an explicitly authorized
`run_inputs_manifest` path and its exact file SHA-256. Paths must be relative to
the repository, ignored and untracked under `data/evaluation/generated/`.
The JSON manifest has:

- `schema: v1-evaluation-inputs-v1`, `partition: evaluation`;
- `evaluation_selection_sha256` equal to
  `c58faa4aa53f881ae60775bfb5d857d80f94ef30d22ee8348fb58bf276836715`;
- `source_only_pool_sha256` equal to
  `64a4d4b274ce3a78187583b73a012a715b058119e710800a9ff17d50e31986e3`;
- `threshold: always_abstain`;
- `files`, with `{path, sha256}` entries named `evaluation_packet`,
  `ordered_requests`, `threshold_receipt`, `allocation_receipt`,
  `source_only_pool`, `development_packet`, `author_labels_lock`,
  `reviewer_labels_lock`, and `adjudicated_evidence_lock`.

The packet preserves the source-only pool's complete case records and exact
declared source scopes for the reserved groups; it adds partition, seed and
ordered-selection digest metadata. It must have 26 distinct IDs with the held
ordered-ID digest, the fixed 12/9/5 mix, six excerpt groups, at most five cases
per group, and 52 distinct fact IDs. Every case and source scope is compared
against the hash-locked pool. No new selection search occurs in the wrapper.
Development groups and underlying facts must be disjoint from evaluation.

The separate ordered-requests file contains exactly the source-bound
`StudyRequest` records in packet order, two requirements per case, exact
question/group binding and complete context scopes. Its decomposition must be
prepared, checked and hash-locked before inference; this wrapper does not author
requirements or infer new mappings from answers. All three policies receive the
same requests. The accepted restart receipt is checked by its exact pinned file
hash, payload digest, accepted-generation count and historical compatibility
freeze link. There is no threshold selection on evaluation.

Label/evidence lock files are required and hash-checked but never loaded as
model input. This runner does not build annotation packets, validate annotation
judgments, adjudicate, score outputs or generate public results. Those remain
separate stages under the accepted release plan. A trusted, separately reviewed
final input freeze is required; supplying arbitrary files is not a substitute
for completing and locking independent human annotation.

## Persistence and failure behavior

All application outputs stay under the ignored namespace
`data/evaluation/generated/v1-evaluation/`. A temporary exclusive preflight lock
prevents concurrent preparation. Proven RAM/input/port refusals before startup
are preserved without consuming the allowance. Unknown prior records fail
closed. A permanent `run.claim` is written immediately before the native
model-start attempt and blocks any second start or resume, including after
startup failure. No calibration namespace is writable by this module.

The wrapper rechecks input hashes and the held packet digest just before the
start marker. Each of 26 requests gets one completion attempt and one immutable
cache record. All three policies operate on that same cache/candidate list;
applying them adds no model requests. Strict-parser, output-limit, citation and
probability failures are retained without repair and later cases continue.
Structurally accepted empty values still count as generation failures under the
existing policy rules. Both accepted-structured and failed-question counts are
reported so these two concepts are not confused.

Operational/server-schema failures or a hardware guard stop the run, preserve
attempted and unattempted denominators and consume the marker if startup was
attempted. A completed batch with zero accepted structured generations fails
the evaluation gate. No automatic retry is possible. Preserve the directory and
use Status if anything fails; do not delete a marker, regenerate a case, change
settings or restart without a new protocol decision.

Successful completion locks a private run receipt and hash manifest, together
with raw requests/responses, schemas, packed prompts, corpus, cache, three-policy
outputs, settings, environment and denominators. No public note is generated
automatically. Coverage/risk scoring and reporting require a separate action
against locked source-based gold. Failed generations are never relabeled as
successful abstentions.

## Preparation provenance

Tests use invented packets, invented facts, mocked HTTP and a mocked server,
exercising the actual `LocalRuntime.generate` parser and the existing policy and
cache code. No development/evaluation cases are used by the new tests. The
preparation freeze records exact committed/deployed file hashes, dependency and
Python/native runtime identities and the full-suite result. The prior calibration
receipt remains linked to the historical compatibility-freeze hash at which it
ran; adding this preparation section does not rewrite that receipt or its inputs.

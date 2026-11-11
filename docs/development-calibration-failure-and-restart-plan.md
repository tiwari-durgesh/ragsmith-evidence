# Development calibration failure and proposed restart procedure

Status recorded on November 11, 2026. The author rejected this batch as a failed
calibration gate and authorized diagnostic fixes and this prospective restart
plan. A new inference batch requires separate explicit approval after review.
The generated aggregate summary and threshold receipt are preserved incident
artifacts and remain excluded from the local commit.

## Read-only incident findings

| Aggregate | Count |
| --- | ---: |
| Completion requests recorded by the server | 17 |
| Saved completion responses with generated text | 17 |
| Saved responses with raw token log-probabilities | 17 |
| Generated tokens reported by the server | 4075 |
| Strict JSON parsing failures | 13 |
| Trailing quote after the JSON document | 9 |
| JSON delimiter error | 1 |
| Unterminated JSON string at output limit | 3 |
| JSON-valid responses rejected for prefixed citation identifiers | 4 |
| Accepted structured candidate records | 0 |
| Hardware guard trips | 0 |

The four JSON-valid responses contained citation strings formatted as
`evidence_id:<supplied-id>`, while the supplied identifiers were the bare hashes.
The first parser exceptions were `Generated output is not strict JSON; no
repair/retry` and `Invalid generated requirement/value/citation contract`.
The strict parser rejected those outputs after inference. Each case consumed
its original generation attempt. A new generation batch would require another
17 inference attempts.

The cache retained exception types without their messages or traceback. The
messages above are identified from saved response structure and the frozen
parser's first applicable guard. The wrapper also allowed an all-invalid batch
to reach the threshold fallback and completion state. Its tests mocked the
answerer above the real completion parser, leaving this end-to-end failure
classification untested.

The runtime checked `stopped_limit`, while the pinned server recorded the three
output-limit stops using `stop_type: limit`. This missed an earlier truncation
classification. Strict JSON parsing subsequently rejected all three responses.

| Preserved incident artifact | SHA-256 |
| --- | --- |
| Original run marker | `d4cc5bdea2cbf51577055c0f8f153c815950d1fad352cc6f3268ca064275163c` |
| Server log | `079d61142c54bd0413f3f38f5fd88d4e524f0b935567a300b516635669d76958` |
| Private output hash manifest | `19e27bffc9fe0296795643ad4fce503b303081bc526c716374fd8fe162ee97e6` |
| Rejected threshold receipt | `a47e33fae9ec8c66790d71db34a8b951b333939b761035d061439c671834ab7e` |
| Uncommitted generated public summary | `f00ef3f5a8115d67d7d010f245a2457c22d6a7cbf9d62071f7dab8783a4fd8d1` |

All 126 entries in the private output hash manifest matched their stored files
during the incident inspection. Raw responses, labels, prompts, case identities,
source excerpts and anchors remain private.

## General diagnostic and gate fixes

1. Preserve exception message, stage and traceback in the private failure record.
   Public reporting continues to use aggregate failure categories and hashes.
2. Recognize the pinned server's `stop_type: limit` alongside the existing
   truncation fields. Preserve the response as an output-limit failure.
3. Stop the calibration gate before threshold selection when the batch contains
   zero accepted structured generations. Preserve its full denominator and
   failure record and leave the evaluation gate closed. Record the accepted
   structured generation count for a valid batch. Reject the original legacy
   summary in the results-commit helper so it cannot be committed as calibration.
4. Exercise the real `LocalRuntime.generate` and strict parser through a mocked
   HTTP transport using invented completions. Include a trailing quote, malformed
   delimiter, prefixed citation, output-limit response, valid JSON with finite
   raw log-probabilities, and the all-invalid batch. Assert one HTTP attempt per
   case, zero output repairs, and no threshold receipt for the failed gate.

These fixes are tested with invented responses through the real runtime bridge
and parser, with HTTP and model artifact access mocked. The saved development responses
must not be trimmed, unprefixed, salvaged, rescored, or used to adjust the prompt,
token budget, model, verifier or confidence rule. Model execution is excluded
from this preparation. The formatting correction below is the sole prospective
decoding choice. Its fixed schema recipe is implemented and tested with invented
fixtures through mocked HTTP. A new inference batch still requires separate
explicit approval under the recorded plan.

## Single pre-specified formatting correction

Choose JSON-schema-constrained decoding through the pinned llama.cpp b6096
`/completion` request's `json_schema` parameter. This is the only formatting
correction permitted for the restart. The official pinned interface documents
this parameter as grammar-based sampling. Its schema converter supports JSON
objects, required properties, enums, and bounded arrays.
[Pinned server documentation](https://github.com/ggml-org/llama.cpp/blob/b6096/tools/server/README.md)

Build one schema mechanically for each already packed request using this exact
recipe, fixed before further inference:

- The root is an object with only the required `answers` property and
  `additionalProperties: false`.
- `answers` is an array with `minItems` and `maxItems` equal to the number of
  question-only requirements, which is two in this study.
- Each answer is an object with exactly the required `requirement_id`, `value`,
  and `citations` properties and `additionalProperties: false`.
- `requirement_id` is a string enum containing the request's supplied requirement
  IDs. `value` is an unconstrained string within JSON syntax. It receives no
  source value or gold-label restriction.
- `citations` is a string array whose item enum contains the complete, bare
  evidence IDs from the shared packed input. If that set is empty, use a string
  array with `maxItems: 0`. The schema receives no supporting-anchor filter.

The unchanged strict parser still checks requirement order and uniqueness,
duplicate citations, maximum value length, complete output, and raw token
probabilities. Schema constraints control JSON syntax and permitted identifiers
during generation. They do not select correct values or supporting evidence.
No quote trimming, prefix removal, regeneration, or response repair is allowed.
Save each schema and its SHA-256 in the private request record before its one
completion call. Include the schema digest in the generation cache identity.
Test this one schema recipe using synthetic requests and a mocked transport
before another runtime freeze. Unsupported schema behavior is a stop condition,
with no fallback to another grammar, prompt, or decoder.

The reason for choosing this correction is to enforce the existing output
contract at decoding time, including complete JSON and bare in-scope citation
identifiers. All prompt text and source packing remain byte-identical for the
same request. The model, runtime binaries, seed, greedy setting, six threads,
one slot, 4096 context, 3200 input budget, 384 output limit, question wording,
requirements, labels, source scopes, retrieval, verifier, contradiction policy,
assessment schema, policies, metrics, threshold grid and tie breaks stay fixed.
All three policies use the same newly constrained generation cache.

This correction changes the decoder's permitted token distribution. The
restart's outputs therefore belong to a prospectively corrected protocol and
must not be pooled with the original unconstrained outputs. Keep the same
`exp(mean raw value-token log probability)` signal and request pre-sampling
log-probabilities with `post_sampling_probs: false`; numerical confidence and
generated answers can change under the constrained decoder. No correctness,
independence, generalization, or performance claim follows from this repair.

## Prospective procedure and single restart allowance

1. All 17 original generations were consumed, and their outputs have been seen
   during incident diagnosis. Preserve the original run folder, marker, hash
   manifest, rejected receipt and generated aggregate file in place. Commit
   this public-facing incident/protocol record before any further inference.
   Exclude the original fallback from valid calibration results and keep the
   original generated public note out of the commit.
2. Publish a protocol record acknowledging that all 17 cases produced outputs
   and consumed their generation attempts. State the prospective correction,
   the retained original attempt, permitted new attempt count, and the limits
   this creates for a one-generation study claim. A diagnostic-only fix does
   not itself justify expecting a new batch to satisfy the output contract.
3. Exactly one restart is allowed in the plan, conditional on the author's
   separate explicit approval of the new inference batch after reading this
   record. The preparation authorization does not start that batch. The
   original failed batch is a post-inference contract failure, so an unseen or
   pre-inference recovery rationale does not apply.
4. Implement the approved changes outside `src/`, test only invented fixtures
   through a mocked transport, run the full tests, and commit the revised code
   and public incident/protocol record. Hash-lock the complete deployed code
   before another model start.
5. If approved, reserve the single private namespace
   `data/evaluation/generated/development-calibration-restart-1/` and its own
   `run.claim`, linked to the original marker's SHA-256 recorded above. Use
   `docs/development-calibration-restart-1-aggregates.json` for aggregate results.
   A marker for a model-start attempt consumes the restart allowance and blocks
   resume or a second restart. The new batch permits at most one completion per
   locked case, at most 17 total. A RAM preflight refusal before model startup
   creates no generation allowance consumption. Original markers and records
   are never deleted, moved or overwritten to obtain permission to run.
6. Apply the 2.41 GiB Available-RAM preflight and the recorded runtime guards.
   Keep evaluation held until a valid calibration lock and a separate release
   authorization exist.
7. If this restart aborts, has no accepted structured generations, or cannot
   supply the required raw token log-probabilities, stop and seek an answerer
   amendment. There is no third attempt, output repair or alternative formatting
   search. The registered always-abstain fallback remains available for a valid
   batch under its original grid rule. Poor coverage alone authorizes no extra
   generation batch or tuning. Preserve all failures and denominators.

The current preparation includes the diagnostic fixes, fixed schema recipe,
synthetic tests, hash recording and local commit. The linked restart allowance
remains conditional. Separate explicit approval remains required before any new model
start, and evaluation release and pushing remain outside this authorization.

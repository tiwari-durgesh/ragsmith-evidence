# V2 ideas

**NOT part of v1, not to be applied to the v1 study.**

V1 retains its frozen model, 384-token output budget, prompts, verifier,
contradiction policy, schema, candidate handling and locked always-abstain
confidence policy. This list authorizes no implementation, inference, selection,
calibration, evaluation release or change to the current study.

| Idea | Possible future investigation | Required safeguards |
| --- | --- | --- |
| Larger or different answerer | Assess whether another local model improves extraction and evidence use. No replacement has been certified to fit the 8 GB host. | Verify official license and checksums, perform synthetic hardware/log-probability checks, amend the protocol prospectively, freeze artifacts and perform new development calibration. |
| Prose and exact-date support in the verifier | Define source-bound rules for prose, calendar dates and fiscal periods, with explicit limits on what counts as certifiable evidence. | A separate v2 implementation and specification, synthetic tests and independent review. No edits to the frozen v1 verifier or retroactive reinterpretation of v1 outcomes. |
| Higher output budget | Investigate a prospectively fixed budget for structured responses to reduce truncation. It does not establish answer or citation correctness. | New decoding/runtime freeze, synthetic memory and timeout checks, an approved amendment and new development calibration. Preserve all v1 failures. |
| Citation matching | Investigate accurate selection of supporting cells or prose spans, and clearly defined locator equivalence. | Keep generation, source evidence and adjudication separate; no repair of v1 responses, no broadening accepted anchors after seeing v1 outputs, and new synthetic tests and calibration for any changed pipeline. |

All v2 work must acknowledge the development outcomes already inspected. Freeze
its objectives and protocol before new data access or inference. Do not pool v1
and v2 generations or describe an adapted design as an untouched preregistered
test. A genuinely fresh evaluation is preferable for any follow-up adaptation.

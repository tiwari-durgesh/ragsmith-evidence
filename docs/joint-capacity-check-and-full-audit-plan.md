# Joint capacity check and proposed full-capacity audit

**The joint reservation is not feasible on the recorded evidence.** This is a
record-only check, not a finding that the corpus lacks enough full questions.
No source packets were opened, no roles or questions were assigned, and no
system ran. The future audit below requires separate approval.

## What the record-only check found

The check used the frozen authoring-audit dispositions and the
[missing-capacity checkpoint](missing-capacity-audit-results.md). There are
23 provisional partial drafts in 15 groups and 16 fact-disjoint missing capacity
pairs across five other groups. The authoring audit marked 112 mechanical pairs
as having both source slots populated, but recorded **zero full pairs attested
as source-screened capacity**. The populated-slot flag does not certify both
values, their scopes, units, versions and source anchors. Those pairs were not
promoted or checked against raw sources here.

The adopted target is evaluation **12/9/5** and development **8/6/3**
(full/partial/missing). The zero recorded full pairs leave deficits of 12 and
eight. Consequently there is no best complete allocation to report. The
count-only check used the existing fact-deduplicated partial counts, the
disjoint missing-group capacities and residual slots under the five-question
cap. It retained aggregate bounds only, not a feasibility witness or a
candidate assignment.

| Role | Partial groups required | Missing groups achievable | Full-bearing groups required if enough capacity is verified | Maximum full-bearing groups by slot count only |
| --- | ---: | ---: | ---: | ---: |
| Evaluation | 5 | Exactly 1 | 4 | 5 |
| Development | 3 | Exactly 1 | 3 | 4 |
| **Across disjoint roles** | **8** | **2** | **7** | **9** |

With at most two proposed partials per group, nine evaluation partials occupy
at least five groups and six development partials at least three. All recorded
missing capacity is outside those groups. Under the six/four role limits, the
maximum missing diversity is therefore **one excerpt group per role**. The
existing records have the capacity for that 5/3 missing split and enough
disjoint partial-bearing groups for the 9/6 split; these are necessary checks,
not proof of joint feasibility.

Five evaluation missing cases saturate their group. The nine evaluation
partials use the other five groups as 2/2/2/2/1, leaving 3/3/3/3/4 slots for
full cases. The three largest capacities sum to 10, below 12. In development,
three groups with two partials each leave three slots apiece and the missing
group leaves two. The two largest capacities sum to six, below eight. Thus
**at least seven additional distinct groups must yield verified full capacity**:
four evaluation and three development. Seven can suffice by slot arithmetic;
it is not a guarantee that auditing seven groups will yield it. A design with
the maximum possible full diversity needs five plus four positive groups. None
of these group counts proves independence or disjoint original reports.

## Bounded full-capacity audit, not run

Use a fixed frame of **18 additional groups**: all 15 partial-bearing groups and
the three other groups with missing capacity of at least three that can play the
development missing role. The sole five-pair group is needed for evaluation
missing and has no residual full slots there; the one-pair group cannot fill
either missing role. This is the entire potentially full-bearing frame under
the recorded layout. No group is assigned a role by entering the audit frame.

1. Freeze graph, scope hashes, roster and stable fact IDs before source review.
   Retain all existing pilot/issuer/near-duplicate exclusions. Visit the frozen
   roster by SHA-256 of canonical `[1729, "source-screen", stable_group_id]`,
   with stable ID as tie break. No replacements or group expansion.
2. In each group, freeze up to ten plausible direct fact slots from its fixed
   source inventory, in canonical entity/metric/period order, using related
   source-attested facts compatible with T1/T2/T3. Existing full-looking rows
   can supply leads but must be rechecked. Verify exact values, original
   anchors, units, signs, versions and headers in the complete scope; check
   notes and narrative for resolving qualifications or contradictions. No
   arithmetic, system outputs, question wording or partition IDs. Record
   private verified/not-verified dispositions and reasons. Keep candidate
   compatibility so that overlapping facts are not counted twice across
   strata or roles; only complete, distinct pairs count as full capacity.
3. Cap the source audit at **four active hours**: up to 12 minutes per group
   (3 h 36 min for 18) plus 24 minutes for freeze, deduplication and reporting.
   Record incomplete checks as unresolved or unreviewed. Publish only
   aggregate counts and the count-only joint feasibility and diversity results
   under all quotas and caps. No source review, selection or confirmation is
   authorized by this plan.

## Options if missing diversity is unacceptable

| Possible future amendment | Effect on claims |
| --- | --- |
| Allow more excerpt groups in each role, or verify missing capacity inside partial-bearing groups | Can spread missing cases while preserving the 5/3 counts and the paired partial endpoint. Requires a new joint feasibility check; more excerpt groups do not establish report independence or generalization. A broader audit without a protocol change may suffice if within-group missing capacity can be verified under the existing rules. |
| Raise the per-group allowance for missing cases | May ease slot pressure if a group would otherwise saturate, but cannot create a second missing-bearing group while the current partial inventory and role limits hold. It can increase concentration, so it does not strengthen claims about missing behavior across sources. |
| Reduce the natural missing quotas | Makes the required capacity easier to reach and can preserve the partial endpoint if 9/6 stays fixed. It does not by itself increase missing diversity. It yields fewer observations of wholly unsupported requests and changes pooled risk denominators and development calibration context. |

For the current inventory, prefer adding eligible group capacity if diversity
is the objective. Keep the existing design until explicitly amended. All
claims remain descriptive for the declared excerpt scope.

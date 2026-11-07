# Bounded source-only audit for missing capacity

**Plan only; separate approval required to execute.** This note changes no
quota, amendment or recorded result. It does not reopen the feasibility gate,
select questions, or authorize confirmation, allocation, or a system run.

## Target and what the current bound means

The adopted design needs **eight distinct missing candidates**: five for
evaluation and three for development, alongside nine and six partials. The
frozen authoring audit had 11 pairs with two unfilled slots. At most five of
those can coexist with 15 of the 23 proposed partials without reusing requested
facts, even before imposing the partition and group constraints. **Three is
therefore the minimum additional supply in the optimistic case** that all five
usable pairs pass the absence checks and fit the eventual roles. None of those
five is certified as missing by that bound. Budget this audit to find **eight
new source-verified pairs** rather than assuming any old pair qualifies. If a
later authorized check verifies `k` compatible old pairs, the minimum new count
is `8 − k`; the 5/3 split and joint feasibility still govern.

Eight scattered positives are not enough. In a 6/4-group design, with at most
two existing proposed partials per group, nine evaluation partials need at
least five partial-bearing groups and six development partials need at least
three. That leaves **at most one group per partition** outside the existing
partial-bearing groups. If all missing capacity comes from outside those
groups, one eligible group must supply five distinct missing pairs and a
different group must supply three. If usable old missing capacity is later
verified, the split can be less concentrated, subject to the same limits. This
is a necessary capacity check, not an assignment. The five-per-group cap and
the 12/8 full-question capacities must still fit together with the partials
and missing cases. Do not count empty slots as full or missing capacity.

## Proposed bounded procedure

1. **Freeze the audit frame before reading new source.** Use the pinned Option C
   training-source projection, the frozen eligible excerpt graph and existing
   pilot, issuer and near-duplicate exclusions. Exclude every group that contains
   any of the 23 proposed partial drafts; if an issuer link or graph update joins
   a candidate to one of those groups, it is ineligible. Freeze the graph hash,
   frame sizes, ordered roster and full excerpt scopes. Do not use upstream
   question/answer labels, pilot annotations, system outputs or retrieval hits.
2. **Screen at most 24 groups.** Take 12 fresh eligible groups outside both prior
   partial-audit rosters, six of the 11 completed negatives from the 40-group
   audit, and six of its 14 unresolved groups. Within each tier take the first
   eligible groups by the existing SHA-256 priority over canonical JSON
   `[1729, "source-screen", stable_group_id]`, breaking ties by stable ID. Visit
   the combined frozen roster in that same source-screen order. If a tier is too
   small or a later exclusion applies, record the shortfall; no substitutions,
   top-ups or early success stop.
3. **The 14 unresolved groups may be reviewed only if execution approval
   explicitly covers this bounded tier.** Their old judgments remain intact.
   Look for other valid fact slots under the same fixed group scope, or resolve
   an earlier ambiguity using evidence already present. An unreadable entry,
   missing resolving note or uncertain scope still cannot support absence. Do
   not fetch extra sources to rescue a group, reinterpret a dash, revise the old
   audit, or treat these groups as partial reserves. If this tier is not approved,
   audit at most the other 18; do not refill the six slots.
4. **Inventory material, not study questions.** Before absence searching, freeze
   up to ten plausible fact slots per group, ranked canonically by entity, metric,
   period, unit/version and source anchor. Use source-attested entities and
   periods and related metrics grounded in the source terminology. Both slots
   in a pair must form a plausible two-fact T1/T2/T3 request in the same fixed
   excerpt scope. Do not invent entities or out-of-range periods, narrow scopes,
   remove data, or use arithmetic to create missingness. Freeze each slot's
   literal terms, synonyms, period and unit variants before checking it. No
   final question wording or development/evaluation IDs are produced.
5. **Verify each absence independently across the full scope.** Search the
   frozen vocabulary without requiring a year hit, then check period and unit
   variants separately. Inspect all hits, original table cells and headers,
   continuations, notes, cross-references, versions and narrative. Independently
   scan all in-scope tables and relevant prose even if keyword search is empty.
   Explicit zero or nonoccurrence can answer a fact; missing coverage, damaged
   values and unresolved versions cannot certify absence. Record full coverage,
   hits and reasons privately. A passing pair needs two separately verified
   absent slots, no reuse of either fact, and no alias collision with other
   capacity pairs or partials that would be used alongside it. Count at most
   five fact-disjoint capacity pairs per group. Retain compatibility information
   for the aggregate check, without selecting any study question.
6. **Record yes/no per group** in an ignored private file: yes means at least one
   qualifying source-verified capacity pair; no means none certified under the
   bound. Distinguish completed negatives, unresolved checks, exclusions and
   unreviewed work with reason codes. Retain private source hashes, fact IDs,
   checks and pair capacities; publish only aggregate counts by tier, number of
   compatible pairs, cap usage and gate status. No source excerpts, IDs or
   question text go in public docs. Run a count-only feasibility check for the
   5/3 missing split with the 9/6 proposed partials under the 6/4 group limits,
   fact uniqueness and group cap. Do not persist a partition assignment or
   select full or missing questions. Even a pass on that check does not release
   confirmation until the full capacities and the complete joint gate pass.

**Hard cap: six active hours for the source audit.** Allow up to 12 minutes per
group (4 h 48 min at 24 groups) and up to 72 minutes for roster/packet preparation,
deduplication and aggregate reporting. If a complete scan does not fit, mark it
unresolved or unreviewed and stop; do not shorten the absence check or replace the
group. No user confirmation or independent label review is charged or performed
in this audit. These are caps, not measured throughput or a promised yield.

## If supply is still short

Stop at feasibility. Report the number of verified compatible pairs, the
remaining shortfall, whether it is a group-capacity rather than a raw-count
problem, and unresolved work separately. Leave nominations and confirmation
closed. Do not extend the search, change quotas or draft an amendment in this
step. Options for a later explicit decision:

| Possible amendment | Effect on the study and claims |
| --- | --- |
| Reduce the natural missing quota | Preserve the strict partial definition and paired partial coverage endpoint if the 9/6 quotas stay fixed. Fewer fully unsupported cases give less descriptive evidence of whole-question abstention; changing the mix or totals changes the pooled risk denominator and development calibration context. Report the revised counts and per-stratum risk. |
| Drop the natural missing stratum and, if useful, use a separate constructed absence diagnostic | Keep the partial endpoint, but the natural study would no longer measure behavior on requests with neither fact supported. Constructed cases would show behavior on specified inputs only and could not fill natural quotas, enter calibration or pooled natural risk, or support claims about real missing-question performance. |
| Use a different source corpus or expand the approved source frame | May preserve all quotas and definitions if feasibility is established. Requires fresh source identity, pilot exclusion, licensing, ingestion, annotation and calibration checks. Results would describe the revised source scope; a corpus change alone does not establish independence, generalization or safety. |

No option takes effect automatically. Until separately approved, keep the adopted
design, seed, model, metrics, baselines and `src/` unchanged.

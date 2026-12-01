# V1 evaluation packet tooling — preparation only

`scripts/v1_evaluation_packets.py` is source-only tooling outside `src/`.
No model, evaluation release, materialization or push is authorized by preparing
or committing it. Both independent human locks and adjudicated source evidence
remain required before the evaluation wrapper can start a model.

## Future private files

All generated files stay git-ignored under
`data/evaluation/generated/v1-evaluation-inputs/`:

- `evaluation-packet.json`, `ordered-requests.json`, `materialization-receipt.json`;
- `coordinator/opaque-id-crosswalk.json`, never given to annotators;
- `author/` and `reviewer/`, each with `review.html`, `template.json`,
  `labels-template.json`, mutable `labels.json`, `instructions.md`, `glossary.md`;
- per-role `labels-lock.json` and `time.json`, created on explicit actions;
- `pre-adjudication-agreement.json`, created after both independent locks.

Neither calibration directory nor the original reservation is writable here.
The tooling does not adjudicate or create a final inference-input manifest.
Those remain separate steps after returns and agreement.

## Materialization after separate approval

```powershell
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py materialize --approved-materialization
```

This verifies committed/deployed code and source-only input hashes. It loads
only the original private allocation helper's definitions and calls its
first-feasible function with the existing pool/roles, never its main function.
Both the released development roster and held evaluation digest must match:
`c58faa4aa53f881ae60775bfb5d857d80f94ef30d22ee8348fb58bf276836715`.
A mismatch blocks packet writes. No alternative allocation is attempted.
The target folder must not exist. Preserve a partial folder after a filesystem
failure; do not delete and retry automatically.

The builder mechanically maps two requirements using the frozen development
adapter's metric/period rules. Dictionary requirements retain metric/period;
string requirements use the frozen source-check metric and exact time-scope plus
period. Ambiguity or invalid periods stop preparation; no guessing or model
output is used. All policies receive the same ordered requests. Later, verify
the already built requests without changing them:

```powershell
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py requests
```

Only a sanitized view goes to annotators: opaque IDs, questions, requirements
and full table/paragraph contents. No strata, source checks, fact/group/case IDs,
reviewed anchors or expected answers are embedded. Coordinates label all cells
and paragraphs neutrally; none are highlighted. IDs use a private random salt;
separate seed-1729 role streams determine presentation, not selection. Each
role's HTML embeds only its blank return. Browser drafts use that role's template
hash. Copy/send only the reviewer folder, never author/coordinator files.

## Returns, locks and agreement

Cases use `full`, `partial`, `missing` or `unsure`, with a reason and source
address/checked scope. Each requirement uses `supported`, `missing` or `unsure`;
supported requires a copied value/unit/address; missing requires blank value,
search terms and a full-scope confirmation. Unsure is unresolved, not a new
stratum. It stays in agreement and must be resolved before final gold.

After saving your download over your own mutable `labels.json` and pausing the
timer, validate and lock (substitute `reviewer` for the other role):

```powershell
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py validate --role author
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py lock --role author
```

Validation rejects missing/extra/duplicate/reordered rows, null or mistyped
fields, inconsistent categories and incomplete absence checks. A lock preserves
the exact saved UTF-8 bytes, including a BOM, and template/materialization hashes.
It never compares labels to strata. Locks cannot be overwritten.

After both human returns are independently locked, before any discussion:

```powershell
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py agreement
```

Agreement pairs exactly 26 opaque IDs, not row positions. It rejects mismatched
rosters or the same annotator ID; computes raw agreement, confusion counts and
unweighted Cohen's kappa; and privately lists case and 52 requirement-status
disagreements. Undefined kappa stays null with a reason. The frozen agreement
function's legacy `abstain`/`not_adjudicable` strings are serialization aliases
only for `missing`/`unsure`; reports translate them back. No labels change.
Human independence is declared, not proven by software. No LLM substitutes for
the reviewer. Only aggregates and hashes may later go in public notes.

## Active-time commands

First reconcile unlogged development labeling, practice and review time. The
confirmation timer and any completed development-labeling timer are included
automatically; do not count them twice. There is currently no development-labeling
timer record, so the author must explicitly supply additional unlogged hours on
the first start. Use zero only if there truly was no unlogged work.

```powershell
$priorUnloggedHours = [double](Read-Host 'Prior study hours not recorded by the confirmation/development timers')
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py timer --role author --action start --prior-unlogged-hours $priorUnloggedHours
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py timer --role author --action status
.\.venv-api\Scripts\python.exe -B .\scripts\v1_evaluation_packets.py timer --role author --action pause
```

On later starts omit `--prior-unlogged-hours`; the saved baseline is immutable.
Use the same timer for later candidate checks/reconciliation. Reviewer commands
use `--role reviewer`; start before training or supply prior reviewer practice
hours on the first start.

Status is read-only. Start/pause preserve intervals. New starts are blocked at
nine cumulative hours; status/pause report reaching the cap. A timer cannot
physically stop a person: stop work immediately at the cap and ask for a
decision. Use about two-hour sessions. No case is dropped/replaced/reselected to
fit time. Availability of 5–10 reviewer hours does not override the nine-hour
pause rule.

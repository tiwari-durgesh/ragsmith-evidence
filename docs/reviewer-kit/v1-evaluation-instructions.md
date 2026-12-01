# V1 independent source review

For an engineering student; finance expertise is not assumed. There are **26
questions**, each with two requirements. Expect approximately **4.0–5.5 hours**
including training, labeling, later candidate checks and reconciliation. Work
in sessions of about two hours over one or two days. Stop at nine cumulative
hours and tell the coordinator if work remains. Do not shorten checks to finish.

## Before you begin

Use only your reviewer folder. Do not open author/coordinator files, selection
records, expected categories, model outputs or another person's answers. The
opaque Q-identifiers carry no intended meaning. Do not try to infer the category
counts. Judge the supplied sources, not what a system might answer. Do not use
web searches, remembered financial facts, arithmetic or repaired table headers.

Read the glossary below. The practice kit's five worked examples and two-case
practice exercise use invented sources; they are not keys to this packet. The
older practice guide mentions a historical 30-question design: this task has
**26**, not 30. In this natural study, record `unsure` for ambiguous or incompatible
evidence, explain the issue, and leave it for source-based adjudication.

## For each question

1. Read the two requirements separately. Match company/scope, metric, period
   and unit. Revenue is not profit; cash is not revenue. An annual value is not
   automatically a quarterly value or a balance on a particular date.
2. Read every supplied table and paragraph. Addresses are one-based, including
   header rows and row-label columns. Write `Excerpt 1, R3 C2` for a cell or
   `Excerpt 1, P2` for prose.
3. Mark **supported** only when the value is directly and unambiguously stated
   for the requested scope. Copy the exact value and unit and record its address.
   Do not calculate, sum, round, convert units or infer synonyms or periods.
4. Mark **missing** only after the full declared excerpt scan. Search/read for
   the metric name and its words, period/year and relevant source wording;
   inspect every header, row label, cell and paragraph. Enter the search terms
   and checked scope, tick the complete-scope checkbox and leave the value blank.
   This means absent from these excerpts, not from the company or its report.
5. Mark **unsure** if a header, unit, scope, dash or statement is ambiguous, or
   incompatible values cannot be resolved from the supplied source. Record the
   relevant address and explain. A dash or blank does not establish zero.
6. Question label: **full** = both supported; **partial** = one supported and
   the other verified missing; **missing** = both verified missing; **unsure** =
   either requirement unsure. Add a short reason and source addresses/scan scope.

The form has no preselected answers or supporting-anchor hints. Ordinary table
contents are evidence, not an answer key. Label source truth even if you suspect
the software cannot handle that evidence type.

## Saving and returning

Open `review.html`. Enter a reviewer nickname, tick the independent-work
statement and save `labels.json` regularly. A browser draft is only a convenience;
keep downloaded backups. Replace only your own role's mutable `labels.json`
with the saved download. Do not edit the template or review page.

Start the supplied timer before training/work, pause for breaks and before
locking, and report untracked work. Validate and lock after completing all 26
returns. Keep your independent original unchanged. The coordinator computes raw
agreement and Cohen's kappa before discussion or adjudication. Disagreement is
useful information, not something to remove. Unsure returns stay counted and
must be resolved before inference.

Both human locks are required before any model inference. Candidate/citation
review is a separate later task; this initial packet contains no model output.
Return only the reviewer folder through the agreed private channel. The tooling
sends nothing automatically. Never commit completed labels or notes publicly.

The HTML works without installing Python or the repository. If reviewing on a
different machine, use your own stopwatch, report active minutes for each
session, and return your saved JSON privately. The coordinator can validate and
lock those exact bytes and record reported prior reviewer time; do not invent
zero minutes for untracked work. You do not need access to author/coordinator
files or the model to complete this task.

## Glossary from the practice kit

The following reading aids come from `docs/reviewer-kit/glossary.md`. For this
task, a citation may also be an excerpt/paragraph address; contradictions or
unclear evidence should be recorded as unsure with a reason. Definitions do
not authorize inference of unstated answers.

| Term | Meaning for this task |
|---|---|
| Metric / fact | A named quantity, such as Revenue or Cash. Match the supplied row label and scope. |
| Revenue | Money earned from sales during a stated period; not automatically profit or cash. |
| Cash | Money reported as cash for the stated date; not the same as revenue. |
| Profit / net income | A reported earnings measure after the stated expenses. Do not calculate it here. |
| Assets / liabilities | Things the entity owns/controls, and obligations it owes. They are different metrics. |
| Property and equipment, net | A reported carrying value after stated deductions such as depreciation; not necessarily market value. |
| Noncontrolling interest | The portion attributable to owners other than the parent company; do not substitute total equity. |
| Year / period | The column's reporting year or date. A year mentioned in text may not label the adjacent value. |
| Unit | The scale/currency, e.g. USD millions. Printed 12 means 12 in that scale; preserve it without conversion. |
| Parentheses | Often a negative amount, e.g. (3). Preserve the raw text rather than guessing context. |
| Dash / blank | May mean not applicable, not reported or another convention. It does not establish zero. |
| Scope / segment | Which entity, division, version or class the value concerns. Different scopes need not conflict. |
| Requirement | One explicitly requested metric and year, judged separately before a question-level decision. |
| Citation | A source-cell address supporting a value, not simply a cell that mentions the same year. |
| Contradiction | Incompatible eligible values with the same metric, year, unit and scope, with no source resolution. |
| Abstention | A policy withholds an answer. The reviewer judges source evidence independently of that policy. |
| Provisional | A label awaiting independent review/adjudication; not established research gold. |
| Calibration | Choosing a confidence threshold using authorized development data. Not part of reviewer practice. |

You may write “unit unclear” or “row meaning unclear” in notes. Financial
arithmetic, external lookup and header repair are outside this task.

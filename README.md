# lds.datapoints

Framework repository for the **Data Points** service on the London Data Service (LDS). Analysts in partner organisations (ICBs, providers and LDS) author **phenotypes**: dbt models that produce standardised data points about entities (patients) from OLIDS and commissioning datasets. LDS builds, governs and presents them.

The repository is moving to the vocabulary of the OneLondon Shared Analytics Framework (OLAF): a phenotype is the rule, a data point is its value for one person on one date. `docs/olaf-crosswalk.md` maps our terms to OLAF's; `docs/design/olaf-alignment.md` is the plan.

> [!WARNING]
> **Status: v0 scaffold.** Everything here runs locally on DuckDB with synthetic data. The Snowflake
> targets and pipelines are untested placeholders. See `docs/known-gaps.md` before relying on anything.

## 🧩 Six phenotype types

A phenotype is the rule; each row it produces is a data point, the answer for one patient. Every
type has a fixed column contract ([docs/reference/columns.md](docs/reference/columns.md)). Each of
the five base types lands in its own canonical table, `dp_canonical_<type>`; a convergence produces
the status contract and lands in `dp_canonical_status`. Constellations and convergences combine other
phenotypes: OLAF calls them composite phenotypes; the other four are phenotypes.

### 🔁 Status: what was true, from when to when

A state of the patient over a period: has diabetes, is a current smoker, CKD stage 3a, is homeless.
Each row is a period (`presumed_start` to `presumed_end`, open while null) with a `status_value`
from a **status group** and an `end_reason` saying why it ended: a move up or down an ordered
scale (`progression`, `regression`), a different value (`contested_or_countermanded`), a terminating
event, expiry or death. Authors usually write **assertions**, one row per clinical record, and the
engine builds the periods ([status resolution](docs/concepts/status-resolution.md)).
*Example:* `renal.ckd_stage.gp`: p21 is stage 3a from 2018-05-01, 3b from 2022-02-01, 4 from 2023-09-01.

### 📏 Measurement: a value at a moment

A single measured value with its time: body weight, HbA1c, blood pressure. The original value and
unit are kept beside a standardised UCUM/SI value (`std_value`, `std_unit`), with numerator and
denominator for ratios. *Example:* `clinical.body_weight` keeps p4's 176 lb as recorded and
gives it as 79.83 kg.

### 🔗 Relational: a dated link between two entities

A relationship from one entity to another, with a start and an end: patient to registered practice,
patient to carer. `entity_key` is the source, `target_entity_key` the target, `relationship_type`
the kind. *Example:* `pds.registered_practice`, the dated history of a patient's GP registrations.

### 🧮 Accounting: a tally over a rolling window

A count or sum over a rolling window: A&E attendances in the past 12 months, bed days in the past
year. The definition emits events (`event_at`, `event_amount`); the engine stores the periods over
which the answer is the same, each with its `measure`, `valid_from`, `valid_to` and `tally_value`.
*Example:* `urgent_care.ae_attendances_12m`: 2 attendances from 3 March, 3 from 9 September.

### ✨ Constellation: different concepts combined

A result built from other data points that are about different things: "diabetes **and** two or
more A&E attendances". It reads its inputs with `ref()`, lists them in `meta.dp.inputs`, and gives a
`flag`, a `segment` label or a `score`, valid from a date. *Example:*
`nel.segmentation.diabetes_frequent_ae`, NEL's own segment: p1 and p5 qualify.

### 🔀 Convergence: one concept across sources

The same concept combined from several per-source phenotypes (**components**): the diabetes
register from GP, hospital and community data. You choose the rule: `any_of` (any source),
`min_n` (at least n agree), `all_of` (every source) or `pooled` (one history in which any source can
start, change or end the status). The engine writes the SQL; rows land in the status table with
`derivation = converged` ([convergence](docs/concepts/convergence.md)). *Example:* p2 is on
`qof.diabetes.register` from 2019-01-15 under `any_of`, but from 2021-05-05 under `all_of`.

| Type | Answers | Key columns | Canonical table |
| --- | --- | --- | --- |
| 🔁 status | What was true, and when? | `status_value`, `presumed_start`, `presumed_end`, `end_reason` | `dp_canonical_status` |
| 📏 measurement | What was measured, and when? | `std_value`, `std_unit`, `measured_at` | `dp_canonical_measurement` |
| 🔗 relational | Who was linked to whom, and when? | `target_entity_key`, `relationship_type`, `start_date`, `end_date` | `dp_canonical_relational` |
| 🧮 accounting | How many in the window, over which period? | `measure`, `tally_value`, `valid_from`, `valid_to` | `dp_canonical_accounting` |
| ✨ constellation | Which patients meet a combination? | `result_kind`, `result_value`, `valid_from` | `dp_canonical_constellation` |
| 🔀 convergence | What do the sources say together? | as status | `dp_canonical_status` |

## 🚀 Quick start
```bash
make setup && . .venv/bin/activate   # pinned tools (requirements-dev.txt) and the pre-commit hook
make ci                              # lint, engine tests, guards, DuckDB build as nel and sel
dbt build --profiles-dir . --vars '{dp_subscriber: sel}'   # the presentation layer as another subscriber
```
`make help` lists every target. `CONTRIBUTING.md` is the contributor workflow; `docs/checks.md`
lists every check and guardrail.

## 🧭 How it fits together
- `models/definitions/` : what contributors write: one folder per phenotype, under its owner: `lds/<domain>/<id>/` (shared by every subscriber) or `<icb>/<domain>/<id>/`. Each carries an OLAF `provenance` (national, london, local) and a `lifecycle` (draft, uat, released, retired). Domains are listed in the generated `docs/catalogue.md`. A SQL model plus a `meta.dp` block in the YAML.
- `status_groups/` : status groups (values, order, terminal values, implausible-evidence rules). `seeds/value_sets/` : interim value sets.
- `engine/` : `dpengine`, validates phenotype definitions and generates the registry, canonical unions, convergence SQL, status resolution, opt-outs, latest data points and the PMI.
- `macros/` : contracts (generated), helpers, `dp_value_set`, `dp_resolve_status` (status periods from evidence), `dp_converge_status`, `dp_present`.
- `models/canonical/` : one table per type, prod and uat streams. `models/presented/` : per-subscriber secure views.
- `governance/` : partner organisations, subscribers, subscriber-owned opt-outs, approving authorities and their approvals (`assurance/`), amendments to frozen versions, platform settings (`platform.yml`) and quorum rules. Every setting is in `docs/reference/governance.md`.
- `data/synthetic/`, `seeds/expected/`, `tests/` : worked examples with expected results.
- `docs/design/` : the requirements, architecture and briefing documents, and the OLAF alignment plan. `docs/principles.md`, `docs/open-questions.md`, `docs/placeholders.md` : rules with their checks, undecided questions, placeholder values.
- `CLAUDE.md` (and scoped ones in `models/definitions/`, `engine/`, `governance/`), `.claude/settings.json` : context and guardrails for Claude Code.

Start with `docs/overview.md` (the system in plain English, one patient followed through it) and `docs/README.md` (what to read for your role). Authors then read `docs/authoring-guide.md`, the smoking and CKD examples (`lifestyle.smoking`, `renal.ckd_stage`: evidence from several sources, resolved by the engine) and the QOF diabetes example (hand-written periods plus convergence).

## 📦 Delivery
Pipelines start in Azure DevOps (`azure-pipelines/`); GitHub Actions equivalents for the PR checks are in `.github/workflows/`. Governance (CODEOWNERS, rulesets, quorum) is described in `docs/governance-setup.md`.

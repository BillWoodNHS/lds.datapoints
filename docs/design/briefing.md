# lds.datapoints: briefing (v0.2)

Dec 10, 2026. v0.2 replaces v0.1 (Dec 4, 2026) so that the settled decisions, rules, commands and
worked examples match the decisions in force (R1 to R44 in `docs/open-questions.md`). What changed
from v0.1 is listed at the end.

## Read this first

This briefing gives a new engineer or a Claude Code session the context to work on
`lds.datapoints`. For the system in plain English, read [the overview](../overview.md) first; for
terms, [the glossary](../glossary.md).

- **Intent** is in [Requirements](requirements.md) and [Architecture](architecture.md), with the
  later proposals in this folder ([README](README.md)). Parts of each are superseded; each says which.
- **The repository is the source of truth for what is built.** Where a design document differs,
  follow the repository and the pages in `docs/` outside `design/`.
- **The owner is the Head of Data Engineering, LDS.** Ask before changing a decision marked settled
  here. Undecided items are in `docs/open-questions.md`: put them behind configuration, never invent
  values.

## What Data Points is

Analysts in partner organisations (ICBs, providers such as GSTT, and LDS itself) write
**phenotypes**: dbt models, via pull requests, that produce standardised **data points** about
entities (patients) from OLIDS and commissioning datasets. LDS validates, builds and presents them
to each **subscriber** (the ICBs, and GSTT with SEL's cut). The vocabulary is OLAF's
([olaf-crosswalk.md](../olaf-crosswalk.md)).

**Six types.** Each lands in its own canonical table.

| Type | What it is |
| --- | --- |
| status | A state of the entity over a period (`presumed_start` to `presumed_end`, null end = open) |
| measurement | A single measured value, original kept plus UCUM/SI standardised |
| relational | A dated relationship between two entities (patient to practice) |
| accounting | A tally over a window (A&E attendances in 12 months) |
| constellation | Different concepts combined (diabetes and 2+ A&E attendances); an OLAF composite phenotype |
| convergence | The same concept combined across sources; lands in the status table with `derivation = converged`; an OLAF composite phenotype |

## Settled decisions (do not reopen without asking)

Each names the decision it comes from.

**Phenotypes and folders**

- OLAF's vocabulary: definitions are phenotypes, rows stay data points (R23).
- Folders follow the **owner**, a partner organisation in `governance/organisations.yml`: `lds/`
  for phenotypes shared by every subscriber, `<org>/` for an organisation's own (R28, R33, R34).
  Ids are `<domain>.<name>` for LDS, `<org>.<domain>.<name>` otherwise (R19). Domains are open (R6).
- `provenance` (`national`, `london`, `local`) is OLAF's level of the body responsible for the
  definition, fixed by the definition authority's organisation kind (R28, OQ43). QOF and PDS
  phenotypes are national, owned by LDS (R25). Published sources are `citations` (R29).
- **Lifecycle** `draft`, `uat`, `released`, `retired`; a draft is OLAF's draft provenance (R24). One
  released version per id.
- Adoption of an organisation's phenotype for London is a new LDS-owned phenotype that `supersedes`
  it (R5, R19).

**Status and convergence**

- Statuses use the evidence model: definitions emit assertions, the engine builds the periods and
  applies contesting, progression, regression, terminal values, `ended_by`, expiry and death (R8,
  R22). Status groups hold the values and rules, one file per group version (stage E).
- Convergence rules: `pooled`, `any_of`, `all_of`, `min_n` (R11). Components are ranked (R10); each
  has `can_reopen` (R14). Components are ordinary per-source phenotypes with `role: component`,
  visible unless `visibility: hidden`.
- Contested, progressed or regressed periods end the day before the new value (R12). Same-day
  conflicts in a source: later recorded date, then value order (R13). Each point sets its own expiry
  and clock (R15). End precedence is per point (R3). Implausible evidence: declared `remap`,
  `ignore`, `accept` rules, flagged into `dp_quality_flags` (R17).
- An LDS-owned point is ended only by LDS-owned points; an organisation's point by LDS-owned points
  or its own (R4, R9). Death comes from `demographics.deceased` (R16, R18).
- Time vocabulary: `clinically_first_dated`, `recorded_date`, `lds_first_seen` (from source load
  metadata, never build time), `presumed_start`, `presumed_end`.
- End reasons: progression, regression, contested_or_countermanded, entity_terminated, expiry,
  terminating_clinical_event, terminating_non_clinical_event. `departure_of_entity` is
  presentation-only and per subscriber; it never appears in the canonical record.

**Presentation**

- A subscriber's sphere is patients registered with a practice OR resident in an LSOA in its
  commissioner's area, from dated PDS histories, with the current practice-to-ICB and LSOA-to-ICB
  mappings. It sees a patient's points up to the maximum end date of that relationship.
- Only ICBs receive data, and GSTT with SEL's cut (R35). Subscribers are organisations (R34).
- **A subscriber may opt out of any phenotype visible to it**, in its own file (R37, which reversed
  v0.1's "local only"); an opt-out hides only that phenotype's rows (R40).
- Keys are remapped per **key set**; every subscriber shares one set to begin with (R39).
- Lineage is mandatory at record level, with evidence sets. No source-based filtering of converged
  points in v1.

**Assurance and change**

- Assurance is OLAF levels 1 to 4, recorded per approving authority in
  `governance/assurance/<authority>/`, each approval its own pull request (R31, R32, R36, R38).
- A version freezes at its first approval or release (R41); an amendment, decided by LDS and agreed by
  every approving authority, is the only change in place (R42). An approval whose hash no longer
  matches still counts, with a warning (R44).
- A minimum level to release exists behind a setting that is off (R26). Direct care is not refused
  as a use (R27).

**Build**

- Full recompute first; no dynamic tables; incremental later, on the stable `data_point_key`.
- `dpengine` stays in this repository (R1).

## Repository map

| Path | Purpose | Edit by hand? |
| --- | --- | --- |
| `models/definitions/<owner>/<domain>/<id>/` | Phenotypes: SQL model plus `meta.dp` YAML | Yes (the owner's team) |
| `status_groups/<owner>/<id>/v<N>.yml`, `seeds/value_sets/<owner>/<domain>/` | Status groups and value sets, versioned | Yes (the owner's team) |
| `engine/dpengine/` | `contracts.yml`, `dp_meta.schema.json`, validate, generate, scaffold, guards, assurance, freeze, scope, CLI | Yes (engine team) |
| `macros/` (except `generated/`) | Keys, lineage, status resolution, convergence, presentation | Yes (engine team) |
| `macros/generated/`, `models/generated/`, `models/canonical/`, `tests/generated/`, `docs/catalogue.md`, `docs/status-groups.md`, `docs/phenotypes/` | Generated | **No: `make generate`** |
| `models/foundation/` | Entitlement timeline, quality flags | Yes |
| `models/presented/` | Per-subscriber secure views calling `dp_present` | Rarely |
| `governance/` | Organisations, subscribers, opt-outs, authorities, approvals, amendments, platform settings, quorum | Yes (each file's owner, `docs/reference/governance.md`) |
| `sources/`, `data/synthetic/`, `seeds/expected/`, `tests/` | Sources, synthetic data, expected results, singular tests | Yes |
| `azure-pipelines/`, `.github/` | ADO pipelines, Actions PR checks, CODEOWNERS | Yes (platform) |

## Commands and definition of done

```bash
make setup && . .venv/bin/activate   # pinned tools, pre-commit hook
make ci                              # lint, test, check, build (nel), build-sel
make scope                           # one owner per change, CHANGELOG entry, frozen versions
```

| Command | What it does |
| --- | --- |
| `dpengine validate` | Schema, contracts, naming, folders, owners, lifecycle, governance, assurance and guards ([checks](../checks.md)) |
| `dpengine generate` (`--check`) | Write generated files (fail if stale) |
| `dpengine new-definition --type <t> --owner <org> --id <id>` | Scaffold a draft phenotype |
| `dpengine new-version --id <id>` | Copy the latest version to a draft `_vN+1` and list its readers |
| `dpengine approve --authority <a> --id <id> --level <n> --use <u> ...` | Record an approval with its hash |
| `dpengine export-record --id <id>` | A version's OLAF minimum record as JSON |
| `dpengine scope --base origin/main --require-changelog` | One owner per change; frozen versions unchanged |

A change is done when `make ci` and `make scope` pass.

## Rules that must not be broken

The root [`CLAUDE.md`](../../CLAUDE.md) holds the rules (generated files, contracts, naming,
sources and refs, lineage, `lds_first_seen`, no `departure_of_entity` in canonical data, opt-outs,
portable SQL, untrusted SQL, public repository). [principles.md](../principles.md) gives each with
the check that enforces it.

## Worked examples and expected results

Treat `seeds/expected/` as the specification. The concept pages walk through each:

| Example | What it shows | Where explained |
| --- | --- | --- |
| QOF diabetes (p1 to p7): `qof.diabetes.gp`, `.sus`, `.css` and three registers | `any_of`, `min_n`, `all_of`; entitlement and departure closure | [overview](../overview.md), [convergence](../concepts/convergence.md), [presentation](../concepts/presentation.md) |
| Smoking (p11 to p16), group versions 1 and 2 | assertions, transition rules, a new group version | [status resolution](../concepts/status-resolution.md) |
| CKD stage and register (p21 to p25) | ordered groups, `max_regression`, terminal values, `can_reopen: false`, death | [status resolution](../concepts/status-resolution.md), [convergence](../concepts/convergence.md) |
| Death (p25 to p27) | `pooled` with `start_from: highest_rank` | [convergence](../concepts/convergence.md) |
| `nel.segmentation.diabetes_frequent_ae`, `gstt.diabetes.weight_recorded` | constellations, opt-outs, GSTT's cut, weakest input | [presentation](../concepts/presentation.md), [assurance](../concepts/assurance.md) |

Expected results in brief: the `any_of` register has p1 from 2018-03-01, p2 from 2019-01-15, p3 from
2022-09-09, p5 from 2023-02-01, p6 from 2015-01-01 to 2017-06-30 (regression) and from 2021-04-01,
p7 from 2021-05-01. Presented to NEL, p2 and p3 close on 2022-12-31 and 2023-06-30 with
`departure_of_entity`; p7 is not visible.

## Known gaps and open decisions

[known-gaps.md](../known-gaps.md) (nothing verified on Snowflake; `partner-quorum`,
`comparison-report` and `lineage-check` not built) and [open-questions.md](../open-questions.md).

## What changed from v0.1

| v0.1 said | Now | Decision |
| --- | --- | --- |
| Partner **ICB** analysts | Partner **organisations** (ICBs, providers, LDS) | R33, R34 |
| `certified/` and `local/<icb>/` folders; `class: certified \| local` | Folders by owner (`lds/`, `<org>/`); `provenance: national \| london \| local` | R28 |
| `stage` (`local`, `certified`, `uat`, `deprecated`) | `lifecycle` (`draft`, `uat`, `released`, `retired`) | R24 |
| `new-definition --class` | `new-definition --owner`; `new-version`, `approve`, `export-record`, `scope` added | stages A to E |
| Rule 8: opt-outs apply to local definitions only; certified ones cannot be excluded | Any phenotype visible to the subscriber; hides only its own rows | R37, R40 |
| Convergence rules `any_of`, `all_of`, `min_n` | Plus `pooled`, with ranks and `can_reopen` | R10, R11, R14 |
| Per-subscriber key remap | Per key set; one shared set to begin with | R39 |
| No assurance; no freeze | OLAF levels by approving authority; frozen versions; amendments | R31, R41, R42, R44 |
| Baseline 58 dbt tests and 10 engine tests | Counts change with every stage; `make ci` is the measure | |
| Suggested next work, steps 1 to 9 | Steps 1 and 2 done; the rest are open issues or in known-gaps.md | |
| `nel.diabetes_frequent_ae` | `nel.segmentation.diabetes_frequent_ae` | R19 |

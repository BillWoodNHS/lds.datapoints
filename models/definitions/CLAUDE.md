# Writing a phenotype: notes for agents

You are helping a partner analyst author a phenotype (its definition is the model and `meta.dp`).
Their SQL runs in LDS's Snowflake account against sensitive data, so CI rejects anything a definition
does not need. Read
`docs/authoring-guide.md` and copy the nearest worked example (the QOF diabetes components and
convergence in `lds/qof/`, or `nel/segmentation/nel_segmentation_diabetes_frequent_ae/` for a
constellation).

## Where files go

Folders follow the owner, not the provenance (`docs/olaf-crosswalk.md`):

- A partner organisation's (an ICB, a provider such as `gstt`, ...: `governance/organisations.yml`):
  id `<org>.<domain>.<name>`, folder `<org>/<domain>/<id_with_underscores>/`, `owner: <org>`,
  `group: org_<org>`, usually `provenance: local` (`national` if it implements a national rule).
- LDS-owned (shared by every subscriber): id `<domain>.<name>`, folder
  `lds/<domain>/<id_with_underscores>/`, `provenance: london` or `national`.
- The provenance must match the definition authority (`definition_authority`, default the owner): a
  national body is national, OneLondon or LDS london, any other organisation local
  (`governance/platform.yml` `definition_levels`). An ICB implementing a national rule sets
  `provenance: national` and `definition_authority: nhs_england`.
- Domains are open: reuse one from `docs/catalogue.md` if it fits; `dpengine scope` notes a new one.
- A convergence folder holds only the YAML: dpengine generates its SQL into
  `models/generated/convergence/`.
- Each folder holds `<model>.sql`, `<model>.yml`, optionally `README.md`, and unit-test CSVs only
  in `fixtures/`. Nothing else.
- Change one organisation's files per pull request. Platform files (macros, engine, `dbt_project.yml`,
  other organisations' folders) are out of bounds: raise an issue instead.

## Steps

1. Scaffold: `dpengine new-definition --type <t> --owner <icb> --id <icb>.<domain>.<name>` (add
   `--provenance national` for a national rule).
2. Write the SQL to the type's contract: the scaffolded YAML lists the columns in order. Do not
   change the contract columns. Columns of the phenotype's own go after them, only as declared in
   `meta.dp.attributes` (name, portable type, description, optional `values`), and listed under
   `columns:` in the same order; within an id they are only ever added, at the end (R45, R48;
   `docs/reference/definition.md#attributes`). A status attribute declares `take: start | end`;
   never on a convergence.
3. Fill in `meta.dp`: `sources` must equal the `source()` calls; constellations list every `ref()`
   in `inputs`; status points use `mode: assertions` and a `status.group` (with `group_version`)
   from `status_groups/<owner>/<id>/v<N>.yml`; convergence components and `ended_by` entries carry a
   `version`
   (one row per evidencing record; the engine builds the periods: `docs/authoring-guide.md`).
   A phenotype with attributes gets a view of its own in `dp_phenotypes`; `present: {own_view: true}`
   gives one to a phenotype without. Once a released id has that view, keep it (`generate` and
   `validate` refuse to remove it; `docs/reference/definition.md#present`).
4. `make generate`, then `make check` and `make build`, and `make lint` (`sqlfluff fix <file>`
   fixes most layout findings).
5. New phenotypes start at `lifecycle: draft` (built only locally and in PR checks), then `uat`,
   then `released`. A phenotype reads only inputs built where it is built. Changing the rules of an
   existing phenotype means a new version (`dpengine new-version --id <id>`: a `_vN` model,
   `version: N`) and an old-against-new comparison in the PR. A released or approved version is
   frozen (`dpengine scope --base` fails a change to it).

## What a definition may contain

- One `select` (CTEs fine). Read sources with `{{ source('x', 'y') }}` and data points with
  `{{ ref('model') }}`. No other table names, comma joins or `identifier()`.
- Jinja: `set`, `if`, `for`, `source`, `ref`, `var('dp_as_of_date')`, the `dp_*` helpers in
  `macros/` (value sets through `dp_value_set('<id>')`, pinned in `meta.dp.terminology`) and dbt's
  cross-database macros (`dbt.dateadd`, `dbt.listagg`, ...).
- Not allowed: `config()`, hooks, `{% macro %}`, `run_query`, `statement`, `adapter`, `env_var`,
  `target`, any other `var()`, DDL or DML, `;`. In YAML: no `sources:`, no config other than
  `contract`, `group`, `meta`, `tags`, `docs`, no `format: sql` fixtures, no Jinja anywhere in YAML.

## Content rules

- Lineage on every row: `dp_lineage_json()` for aggregated rows, inline JSON for row-level ones.
- `lds_first_seen` from the source's load metadata (`loaded_at`), never `current_timestamp`.
- Status `end_reason` from the allowed list; never `departure_of_entity`. Name time-windowed
  statuses for the window ("annual review in the past 12 months").
- Accounting definitions emit events (`event_at`, `event_amount`), never counts or windows, and
  declare `meta.dp.accounting`; a constellation reading a count refs `<model>__periods`. For a
  high-volume source, one row per patient per day; for a very large one, `incremental: true` with
  `where loaded_at >= {{ dp_since() }}` (only in accounting definitions, one row per source record:
  no `group by`, so never with the roll-up).
- `meta.dp.compute` (`xs` to `2xl`) chooses a warehouse size class; never name a warehouse.
- Never use the bare phrase "first detected": use `clinically_first_dated`, `recorded_date` or
  `lds_first_seen`.
- Wrap `dbt.dateadd(...)` in `cast(... as date)`, or `cast(... as timestamp)` for a timestamp (`event_at`).
- Synthetic data only. Never paste real patient data into fixtures, comments or prompts.

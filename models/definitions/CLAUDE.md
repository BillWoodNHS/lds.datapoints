# Writing a data point definition: notes for agents

You are helping a partner analyst author a definition. Their SQL runs in LDS's Snowflake account
against sensitive data, so CI rejects anything a definition does not need. Read
`docs/authoring-guide.md` and copy the nearest worked example (the QOF diabetes components and
convergence in `certified/qof/`, or `local/nel/segmentation/nel_segmentation_diabetes_frequent_ae/` for a constellation).

## Where files go

- Local: id `<icb>.<domain>.<name>`, folder `local/<icb>/<domain>/<id_with_underscores>/`, `owner: <icb>`,
  `group: icb_<icb>`.
- Certified: id `<domain>.<name>`, folder `certified/<domain>/<id_with_underscores>/`.
- Domains are open: reuse one from `docs/catalogue.md` if it fits; `dpengine scope` notes a new one.
- A convergence folder holds only the YAML: dpengine generates its SQL into
  `models/generated/convergence/`.
- Each folder holds `<model>.sql`, `<model>.yml`, optionally `README.md`, and unit-test CSVs only
  in `fixtures/`. Nothing else.
- Change one ICB's files per pull request. Platform files (macros, engine, `dbt_project.yml`, other
  ICBs' folders) are out of bounds: raise an issue instead.

## Steps

1. Scaffold: `dpengine new-definition --type <t> --class <local|certified> --owner <icb> --id <icb>.<domain>.<name>`.
2. Write the SQL to the type's contract: the scaffolded YAML lists the columns in order. Do not
   change the column list.
3. Fill in `meta.dp`: `sources` must equal the `source()` calls; constellations list every `ref()`
   in `inputs`; status points use `mode: assertions` and a `status.group` from `status_groups/`
   (one row per evidencing record; the engine builds the periods: `docs/authoring-guide.md`).
4. `make generate`, then `make check` and `make build`, and `make lint` (`sqlfluff fix <file>`
   fixes most layout findings).
5. New definitions start at stage `uat` or `local`. Changing the rules of an existing definition
   means a new version (`_vN` model, `version: N`) and an old-against-new comparison in the PR.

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
- Never use the bare phrase "first detected": use `clinically_first_dated`, `recorded_date` or
  `lds_first_seen`.
- Wrap `dbt.dateadd(...)` in `cast(... as date)`.
- Synthetic data only. Never paste real patient data into fixtures, comments or prompts.

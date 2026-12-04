# Authoring guide

## Anatomy of a definition
Folder: `models/definitions/<class>/...`. Model name = id with dots as underscores (`_vN` for version above 1).

```yaml
models:
  - name: qof_diabetes_gp
    config:
      contract: {enforced: true}
      meta:
        dp:
          id: qof.diabetes.gp
          type: status
          class: certified          # local | certified
          owner: lds
          version: 1
          stage: certified          # uat | local | certified | deprecated
          role: component           # component | standalone
          visibility: visible       # hidden is allowed for components only
          sources: [olids.observation]
          terminology:              # value sets the SQL reads, each at a pinned version
            - {value_set: qof.diabetes_dx, version: "1"}
          status: {group: diabetes, contesting_groups: [diabetes], expiry_days: null}
```

Rules the engine enforces: the column contract for the type (names, order, types), model naming, owner/group/path conventions, one active version per id, valid component and input references, opt-outs only for local definitions.

## What CI rejects
A definition is a single select that reads sources with `source()` and data points with `ref()`.
`dpengine validate` rejects hooks, `config()`, macros, `run_query`, `env_var`, `var()` other than
`dp_as_of_date`, DDL and DML, direct table reads, comma joins, YAML keys beyond the definition
shape, and files other than `.sql`, `.yml`, `.md` and `fixtures/*.csv`. The full list, and why, is
in `docs/checks.md`. SQL style is checked by sqlfluff (`sqlfluff fix <file>` fixes most of it).

## Rules of thumb
- Contributing datasets: `source()`. Other data points: `ref()`, listed in `meta.dp.inputs` for constellations.
- Populate `lineage_evidence` for every row. Outer array = alternative evidence sets; inner array = items that together evidence the point. `dp_lineage_json()` builds the aggregated form.
- `lds_first_seen` comes from source load metadata, never from build time.
- Status `end_reason` must never be `departure_of_entity`; that is applied at presentation, per subscriber.

## Value sets
Read code lists with `{{ dp_value_set('<id>') }}` as a relation, never a table name:

```sql
inner join {{ dp_value_set('qof.diabetes_dx') }} as vs on cast(o.snomed_code as varchar) = vs.code
```

Pin each one in `meta.dp.terminology` (`{value_set: <id>, version: "<v>"}`); the validator checks
that the pins and the SQL agree. Moving a pin is a one-line YAML change, reviewed like any other.

Value sets live in `seeds/value_sets/` (see its README): `certified/<domain>/` or
`local/<icb>/<domain>/`, a CSV of `value_set_version,code` (codes only) and a YAML with the metadata.
Certified definitions use certified value sets only; local definitions use certified ones or their
own ICB's. A version pinned by an active definition never changes: add a new version.

## Convergence
Declare per-source components (`role: component`), then a convergence definition with `rule: any_of | all_of | min_n` (plus `n`). The engine generates its SQL into `models/generated/convergence/`; you do not write it. Components stay visible unless you set `visibility: hidden`.

## Stages
`uat` builds only in the UAT stream. `local` and `certified` build to production. See `docs/governance-setup.md` for who approves what.

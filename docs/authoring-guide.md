# Authoring guide

You are writing a **phenotype**: the rule that produces data points, each the value for one person
on one date. Its definition is a dbt model plus a `meta.dp` block. Terms follow OLAF, the OneLondon
Shared Analytics Framework ([olaf-crosswalk.md](olaf-crosswalk.md),
[design/olaf-alignment.md](design/olaf-alignment.md)).

## Anatomy of a phenotype definition
Folder: `models/definitions/<owner>/<domain>/<id_with_underscores>/` (`lds/` for phenotypes shared by every subscriber, `<icb>/` for an ICB's). Folders follow the owner, not the provenance. Model name = id with dots as underscores (`_vN` for version above 1).

```yaml
models:
  - name: qof_diabetes_gp
    config:
      contract: {enforced: true}
      meta:
        dp:
          id: qof.diabetes.gp
          type: status
          provenance: national      # OLAF: level of the body responsible for the definition (national | london | local)
          owner: lds                # the organisation that maintains this implementation
          definition_authority: nhs_england   # the body responsible for the definition; default: the owner
          name: "Diabetes (QOF rule, GP records)"
          purpose: "Identifies patients with diabetes as the QOF diabetes register does, from GP records."
          citations:
            - publisher: nhs_england
              citation: "QOF business rules: diabetes register (version)"
              fidelity: equivalent  # as_published | equivalent | adapted | inspired_by
              modifications: "Translated to OLIDS, as a status over time."
          version: 1
          lifecycle: released       # draft | uat | released | retired
          role: component           # component | standalone
          visibility: visible       # hidden is allowed for components only
          sources: [olids.observation]
          terminology:              # value sets the SQL reads, each at a pinned version
            - {value_set: qof.diabetes_dx, version: "1"}
          status: {group: diabetes, contesting_groups: [diabetes], expiry_days: null}
```

Rules the engine enforces: the column contract for the type (names, order, types), model naming, owner/group/path conventions, one released version per id, valid component and input references, inputs built where the phenotype is built (lifecycle), the provenance its definition authority implies (`governance/platform.yml` `definition_levels`), and the minimum record for its assurance level (below).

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
- Status points: write assertions (below), not periods, unless the status really needs hand-written periods.

## Status points: evidence, not periods
A status definition in `mode: assertions` emits **one row per evidencing record**: `presumed_start`
the clinical date, `status_value` one of its group's values (or a terminal value such as
`resolved`), `presumed_end` and `end_reason` null, `has_quality_flags` false, and the record in
`lineage_evidence`. The engine builds the periods and applies every ending
(`docs/design/status-endings.md`). Copy `lifestyle.smoking.gp` or `renal.ckd_stage.gp`.

```yaml
status:
  group: renal.ckd_stage               # a group in status_groups/: values, order, terminal values, rules
  group_version: 1                     # the version of the group this version follows
  mode: assertions
  ended_by:                            # optional: other status points whose start ends this one
    - {id: renal.ckd_resolved, version: 1, reason: terminating_clinical_event}
  end_precedence: [entity_terminated, terminating_clinical_event, progression, regression, expiry]
  expiry: {days: 365, from: last_evidence}   # or from: start; null for none
```

- **Status groups** (`status_groups/<owner>/<id>/v<N>.yml`, one file per version) hold
  the values, whether they are `ordered` (a change up is progression, down regression; otherwise
  contested), `terminal_values` that end the open period, `terminal: true` for a status that never
  ends, and the implausible-evidence rules: `transitions` (`remap`, `ignore`, `accept`), `unlisted`,
  `max_regression`. Use an LDS-owned group, or your own ICB's, and pin its version. A group version
  pinned by a released or approved phenotype never changes: a new rule is a new group version
  (`version: N+1` in `v<N+1>.yml`), followed by a new version of each phenotype that should use it. `docs/status-groups.md` (generated)
  draws every group as a state machine; `dpengine validate` rejects a second rule for the same
  transition and a remap to a value the group would ignore, and warns about a value nothing can
  follow.
- **Who may end whom:** an LDS-owned point lists only LDS-owned points in `ended_by`; a partner
  organisation's point lists LDS-owned points or its own organisation's. Death (`governance/platform.yml`) ends every resolved
  status without being listed.
- **What you get:** periods in the canonical table under your definition's id, `has_quality_flags`
  on each, and every rule that fired in `dp_quality_flags`.

## Value sets
Read code lists with `{{ dp_value_set('<id>') }}` as a relation, never a table name:

```sql
inner join {{ dp_value_set('qof.diabetes_dx') }} as vs on cast(o.snomed_code as varchar) = vs.code
```

Pin each one in `meta.dp.terminology` (`{value_set: <id>, version: "<v>"}`); the validator checks
that the pins and the SQL agree. Moving a pin is a one-line YAML change, reviewed like any other.

Value sets live in `seeds/value_sets/` (see its README): `lds/<domain>/` or `<org>/<domain>/`, a
CSV of `value_set_version,code` (codes only) and a YAML with the metadata, including the OLAF
`provenance` and, when someone other than the owner is responsible for the list, its
`definition_authority` (for example `nhs_england` for the QOF clusters), checked as for phenotypes.
The owner must be an organisation. LDS-owned phenotypes use LDS-owned value sets only; a partner
organisation's use LDS-owned ones or their own. A version pinned by a released phenotype never changes: add a new version.

## Convergence
Declare per-source components (`role: component`), then a convergence definition:
- `rule: pooled` (any source can start, change or end the status): components in `mode: assertions`
  in one group version, listed in **rank order** (on a same-day conflict the higher source wins), each
  pinned to a version, `{id: ..., version: N}`, with `can_reopen: false` if its evidence may not reopen
  a status another source ended. Set
  `group:` and, if needed, `ended_by`, `end_precedence`, `expiry` and `start_from: highest_rank`
  (terminal groups: the start date comes from the best-ranked source, as for the date of death).
- `rule: any_of | all_of | min_n` (plus `n`): periods per source, then their union or overlap. For
  groups with one value only; the validator rejects them for groups with several.

 The engine generates its SQL into `models/generated/convergence/`; you do not write it. Components stay visible unless you set `visibility: hidden`.

## Lifecycle
`draft` builds only on your machine and in PR checks: it is in no canonical union. `uat` builds in
the UAT stream. `released` builds to production (and UAT). `retired` is not built, so nothing still
built may read it: move readers first. A phenotype reads only inputs built where it is built
(`draft` reads draft, uat or released; `uat` reads uat or released; `released` reads released).
See `docs/governance-setup.md` for who approves what.

## Changing an approved phenotype

A version is **frozen** once it is released or has any approval (R41): its SQL (comments and spacing
aside), its settings, the value set versions, status group version and input versions it pins
cannot change. `dpengine scope --base` fails a pull request that changes one, and says which part
changed. Descriptive fields (`description`, `name`, `purpose`, contacts, citations, ...) and
`lifecycle` may still change.

To change the logic, make a new version:

```bash
dpengine new-version --id lifestyle.smoking.gp
```

It copies the latest version to a draft `<model>_vN+1` and lists the phenotypes that read the old
one. Edit the copy, move it through UAT, get it approved, release it, then retire the old version once
nothing built reads it. Readers keep the old version until their owners make new versions pinning
yours: a constellation's pin is the model it `ref()`s, a convergence's is `version:` on each
component. Worked example: `lifestyle_smoking_gp_v2` (draft), pinning status group
`lifestyle.smoking` v2.

A real error in a frozen version (a wrong code, a data protection problem) can be fixed in place by an
amendment in `governance/amendments.yml`: LDS decides it with every authority that approved the
version (R42), and it is merged, in its own pull request, before the fix. The failing
`scope --base` message gives the new hash to record.

## Assurance

Lifecycle says where a version is built; assurance says how far it can be trusted, and for what
(OLAF levels 1 to 4, docs/design/olaf-alignment.md section 5). You do not set it in your definition.
An approving authority (`governance/authorities.yml`) records its decision in its own folder,
`governance/assurance/<authority>/<phenotype id>.yml`, in a pull request of its own. A technical
user may enter it for them:

```bash
dpengine approve --authority nel_peer_review --id nel.segmentation.diabetes_frequent_ae \
  --level 2 --use exploratory --decided-on 2026-12-01 --decision-ref "<minute>" --recorded-by <you>
```

- Level 2 is peer review within your own group; level 3 is your ICB's CDG (for your ICB) or the
  London CDG (across London). Levels 1 and 2 are for exploratory use only.
- The record holds a hash of what it approved: the SQL, settings and pins. An approved version is
  frozen, so the hash keeps matching; if it does not (a record made before the version changed on a
  branch, or an amendment since), `validate` warns and the approval still counts until the
  authority reviews and re-records it. Changing lifecycle or the description keeps it.
- A constellation or convergence is no higher than its weakest input for the same use and scope:
  get the inputs approved first.
- Link the evidence pack; never put it, or any counts, in this repository.

## Minimum record

Every definition carries a record a reader can trust without opening the SQL (OLAF 1 section 9;
docs/design/olaf-alignment.md section 7). What it must hold grows with its assurance level, as
`governance/platform.yml` `minimum_record` sets:

- **Always:** `name` (short, human) and `purpose` (what it identifies, and why).
- **Level 2:** `intended_users`, `coverage` (which patients and records it can see), `contact_role`
  (a team or role, never a person's email: this repository is public).
- **Level 3 and 4:** `limitations`, `effective_from` and `review_by` (dates, `'YYYY-MM-DD'`). A
  `review_by` in the past gives a warning, not a failure.
- Optional: `variant_of` (the phenotype this is a variant of), `licence` (default
  `governance/platform.yml` `default_licence`).

Fill the level 2 and 3 fields before asking for the approval: `validate` fails once the approval is
recorded and the record is short. These fields do not affect an approval; rewording them keeps it.

**`definition_authority`** names the organisation responsible for the *definition* (who says what
counts as a case), as opposed to the `owner`, which maintains the code. It defaults to the owner. Its
kind fixes the provenance (`definition_levels`): a national body is national, OneLondon or LDS
london, any other organisation local. So an ICB implementing a national specification sets
`provenance: national` and `definition_authority: nhs_england`.

**`citations`** list published work the logic comes from, each with a `publisher`, `citation`,
optional `version` and `licence`, a `fidelity` and, unless `as_published`, `modifications` (what you
changed). If you change the logic of a national specification on purpose (`adapted`), it is no
longer nationally prescribed: `validate` warns until you make it your organisation's (OQ43).

See a phenotype's record in `docs/phenotypes/<id>.md`, or as JSON:

```bash
dpengine export-record --id qof.diabetes.gp
```

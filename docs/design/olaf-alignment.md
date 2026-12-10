# Aligning with OLAF

**Status: stages A to E built** (vocabulary, provenance and lifecycle, assurance, partner
organisations and subscribers, the minimum record, frozen versions). Each stage's "as built" section
records where the build differs from its plan.

The OneLondon Shared Analytics Framework (OLAF) gives every shared definition the same vocabulary:
layer, provenance, assurance level, approved use and a minimum record. This repository grew its own
words for some of these and has nothing for others. This plan brings the repository into line, so
that a phenotype built here can be described, assured and catalogued in OLAF's terms without
translation. [olaf-crosswalk.md](../olaf-crosswalk.md) is the glossary.

Decisions taken: R23 to R40 in [open-questions.md](../open-questions.md). Still open: OQ38 to OQ45, OQ47, OQ50.

## 1. Phenotypes and data points

What we have called a definition is a phenotype. Rows stay data points: a status row is a run of
data points stored as one period, and `dp_as_of_date` picks the data point for a date.

- Docs and generated pages say phenotype where they mean the rule. "Definition" stays for the model
  and YAML that encode it.
- No column, prefix or command is renamed. `definition_version` is in the envelope contract, and
  renaming it would break subscribers for no gain.

## 2. Constellation and composite phenotype

The type stays `constellation` (R23). The engine records each phenotype's OLAF layer, worked out
from its type: `phenotype` for status, measurement, relational and accounting; `composite_phenotype`
for constellation and convergence. Authors never write it. There is no `composite` alias: two names
for one thing is the confusion we are removing.

## 3. Provenance and ownership

`class` becomes `provenance: national | london | local`. OLAF defines provenance as "where the
definition comes from", with values by level of the NHS (OLAF 1, section 6.1; OLAF 1.2). We read it
as **the level of the body responsible for the definition**: nationally prescribed, defined across
London, or defined by one organisation. That reading fits OLAF's examples ("national
specifications", "local logic", "agreed across London but not nationally specified") and R25 (QOF is
national); OQ43 asks Jack to confirm it. Wherever provenance is shown, it is labelled "Provenance
(OLAF): the level of the body responsible for the definition". An earlier wording here, "the level
at which the specification is adopted", was our interpretation, not OLAF's, and is withdrawn.

Responsibility for the definition is not responsibility for the code: that is the `owner`. NHS
England is responsible for the QOF definition; LDS owns its implementation. Nor is it where the
logic was published: that is `citations` (section 7), whose `fidelity` settles the hard case. A
national specification followed as published or only mapped to our codes stays national; one an
organisation has adapted becomes that organisation's (local), citing what it adapted.
`definition_authority` names the responsible body itself (an organisation, defaulting to the owner);
its kind fixes the level, which must match `provenance` (section 7).

**Folders follow the owner, not the provenance.** Folders exist for access control: CODEOWNERS,
`dpengine scope` (one owner per change) and the rule that partners write only their own paths all
read the owner from the path. Provenance and owner are separate in OLAF (an ICB may implement a
national rule), so tying folders to provenance would need exceptions to those controls, and a change
of provenance would move files.

```
models/definitions/<owner>/<domain>/<id>/    lds/qof/qof_diabetes_gp/, nel/segmentation/...
seeds/value_sets/<owner>/<domain>/
status_groups/<owner>/
```

- `certified/` becomes `lds/`; `local/<icb>/` becomes `<icb>/`. Ids do not change: LDS-owned ids are
  `<domain>.<name>`, ICB-owned ids keep their `<icb>.` prefix.
- Which owners may hold which provenance is configuration in `governance/platform.yml`, checked by
  `validate`. To begin with: `london` is owned by `lds` (as R5 has it today); `national` may be
  owned by anyone; `local` is owned by an ICB.
- Rules that key on `class` today are really about ownership ("shared" means owned by `lds`):
  opt-outs only for ICB-owned phenotypes, R4 and R9 (who may end whose points), which value sets a
  phenotype may read, and `supersedes`. They move to the owner, unchanged in effect.
- `qof.*` and `pds.*` are national, owned by `lds` (R25), in `lds/qof/` and `lds/pds/`. The rest of
  today's certified phenotypes are london. OQ42 asks whether the QOF extensions that read SUS and
  CSDS are still national: a metadata question, not a folder one.
- OLAF's fourth provenance, draft, is the `draft` lifecycle state (R24). The registry shows OLAF's
  provenance label as `draft` while a version is in that state.
- Also changed: `scope.py` scope names (`owner:<id>`), `.github/CODEOWNERS`, `labeler.yml`, the
  issue and pull request templates, `azure-pipelines/prod-release.yml`, `governance/*.yml`,
  `value_sets.py`, `status_groups.py` and the scaffolder.
- Canonical column `definition_class` becomes `definition_provenance`; registry column `class`
  becomes `provenance`.

## 4. Lifecycle

`stage` becomes `lifecycle: draft | uat | released | retired` (R24).

| State | Built in | Notes |
| --- | --- | --- |
| `draft` | `dev` and PR checks only | Below `uat`. A place to share work in progress through the repository without building it on the platform |
| `uat` | UAT stream | Candidate for release |
| `released` | production and UAT | Replaces `local` and `certified`. One released version per id |
| `retired` | nowhere | Kept in the registry with its record; OLAF's release outcome "Retired" |

- A phenotype may read only inputs that are built where it is built: a `uat` phenotype needs `uat`
  or `released` inputs; a `released` one needs `released` inputs.
- `selectors.yml`: prod builds `released`; uat builds `uat` and `released`; `dev` builds everything
  except `retired`.
- Canonical column `definition_stage` becomes `definition_lifecycle`.
- **Minimum level to release (R26):** a setting in `governance/platform.yml`, off to begin with,
  sets the lowest assurance level each provenance needs before it can be `released`. The levels
  themselves are placeholders (OQ40). It lands in stage C, when there are levels to check.
- The quorum becomes release consent: who must agree before a phenotype goes live on the shared
  platform. It says nothing about clinical assurance (OQ41).

## 5. Assurance level

OLAF 1.2: level 1 Draft, 2 Published for reuse, 3 Approved for named use, 4 OneLondon Certified. A
level belongs to one version and one use, and where a phenotype is held never sets it.

Assurance records live in this repository, one folder per approving authority (R31, option A′ of
OQ37):

```text
governance/authorities.yml                              who may grant which level, for where
governance/assurance/<authority>/<phenotype id>.yml     that authority's approvals of one phenotype
```

A record holds the phenotype version, level, use, a hash of the logic approved, the date and the
reference of the decision, who entered it (`recorded_by`: the approver, or a technical user they
delegate to) and a link to the evidence, which stays outside this public repository because it
holds small numbers. Optional: conditions, and for level 4 the ICBs that replicated it and the
recommending authority's decision. `dpengine approve` writes a record with the hash; a form for
non-technical approvers is for later (OQ44).

Each authority has a scope (`london`, or one ICB) that every approval it makes inherits, the levels it
grants and the owners whose phenotypes it may approve (R32):

| Authority | Levels | Scope | May approve |
| --- | --- | --- | --- |
| `<owner>_peer_review` (`lds`, each ICB) | 2 | the owner's own (`london` for `lds`) | its own group's phenotypes |
| `<icb>_cdg` | 3 | that ICB | any owner's |
| `london_cdg` | 3 | London | any owner's |
| `onelondon` (placeholder name, OQ38) | 4 | London | any owner's, on `london_cdg`'s recommendation |

Checks (`dpengine validate`; tests in `engine/tests/test_assurance.py`):

- an authority grants only its levels, and level 2 only for its own owners' phenotypes;
- levels 1 and 2 are exploratory only; a use needs the level `approved_uses` sets for it;
- level 4 needs `replicated_in` with at least two ICBs and a `recommendation_ref`;
- **tied to the logic:** an approval names a version and a hash of its SQL, its `meta.dp` (less
  lifecycle, description, visibility and PMI promotion), the codes of the value set versions it pins
  and its status group. If any changes, `validate` warns and the approval stops counting until it is
  renewed. Moving lifecycle or editing the description keeps it;
- **weakest input:** an approval of a constellation or convergence is an error when an input (or
  component) is below that level for the same use in a scope that covers it (London, or the same
  ICB). An approval at any level and any use counts as exploratory for an input;
- an authority not yet established (`established: false`) gives a warning: its approvals are
  placeholders;
- **minimum level to release:** `release_requires_level` in `governance/platform.yml`, per
  provenance, off to begin with (R26, OQ40);
- an approval is its own pull request (`dpengine scope`, `approval:<authority>`), owned in
  CODEOWNERS by the authority's team, so an author cannot approve their own logic in the same
  change.

Separation of duties beyond that (the approver is not the author) waits for the GitHub teams (OQ1,
OQ3). The aggregate tolerance (within 2% or ±3 patients) is evidence linked from the record; a later
`dpengine compare` could check it.

## 6. Approved use

**A set, not a single choice.** OLAF ties a level to a use, so a phenotype can hold several
approvals at once, each with its own level, evidence and conditions. For example, OLAF 1.2's QOF
hypertension register is approved for direct care at level 3; the same version could hold planning
and analysis at level 3 on aggregate evidence alone. Exploratory use is implied for every phenotype.

| Use | Evidence (OLAF 1.2, table 3) | Levels |
| --- | --- | --- |
| `exploratory` | Documented purpose and source, peer review, automated and plausibility checks | any; levels 1 and 2 are exploratory only |
| `planning_and_analysis` | As above, plus an aggregate comparison with an independent source within the agreed threshold | 3 and 4 |
| `direct_care` | As above, plus independent technical QA, external validation, patient-level checks where required, clinical safety and IG sign-off | 3 and 4 |

- The engine does not refuse `direct_care` (R27). OLAF is clear that approving a definition for
  direct care does not approve any product built on it: that stays with the organisation's own
  clinical safety officer.
- The list of uses lives in governance configuration, not the engine, so a new use needs no engine
  change. `case_finding` is a candidate (OQ39): OLAF has no separate value for it, and it may belong
  under direct care, since it identifies individuals for intervention.
- The uses and the minimum level each needs are `approved_uses` in `governance/platform.yml`.
  `dp_assurance` and the catalogue show every approval with its use.
- Filtering by use (stage C3, as built below): each subscriber may list the uses its data sharing
  agreement permits (`uses` in `governance/subscribers.yml`, OQ50). With `filter_presented_by_use`
  enabled (off to begin with), such a subscriber sees only phenotype versions with a current
  approval for one of its uses, at the level the use needs, by an authority whose scope covers it.
  `exploratory` admits every phenotype.

## 7. Minimum record

OLAF 1 section 9 lists what every reusable asset records, at any assurance level. Here the fields a
phenotype must fill grow with its assurance level (its best current approval; level 1 without one),
cumulatively, as `governance/platform.yml` `minimum_record` sets:

| Level | Required (in addition to `id`, `type`, `owner`, `provenance`, `lifecycle`) |
| --- | --- |
| 1 | `name`, `purpose` |
| 2 | `intended_users`, `coverage`, `contact_role` |
| 3 and 4 | `limitations`, `effective_from`, `review_by` |

`citations` is not required at any level yet: whether level 3 needs a documented source is OQ43 (5).
A missing field is an error once the approval that raises the level is recorded, so an approver sees
the record complete. The descriptive fields sit outside the approval's content hash: rewording a
purpose does not undo an approval.

| Section 9 item | Where |
| --- | --- |
| Identifier, name, type | `id`, `name`, `type`; `olaf_layer` from the type |
| Purpose, intended users, scope | `purpose`, `intended_users`, `coverage` (not `scope`, which an authority's approval already uses) |
| Authoring organisation and owner | `owner` (an organisation); `definition_authority` (the body responsible for the definition, an organisation, defaulting to the owner); `contact_role`: a team or role, never an email, because the repository is public |
| Terminology Server ids and versions | `terminology` pins interim value sets; `server_id` and `version` per value set wait for the Terminology Server (OQ29) |
| GitHub release or commit | `repository` (`governance/platform.yml`, placeholder until OQ1) and the commit, in the export only. A `dp_release` table written by the release pipeline is not built (stamping at generate time would break `generate --check`) |
| Review records and tests | the assurance records (section 5) |
| Assurance status and approving authority | section 5; in the page and the export |
| Limitations and local variants | `limitations`; `variant_of` (another phenotype's id) |
| Effective date, review date, change history | `effective_from`, `review_by` (a warning once past, never a failure); `supersedes` and the CHANGELOG |
| Licensing | `licence`, defaulting to `governance/platform.yml` `default_licence` (AGPL-3.0, the repository's, pending OQ45) |

`definition_authority` is checked against `provenance` through the kind of the organisation it names
(`definition_levels`: a national body is national, a regional body or LDS is london, anything else
local). A national phenotype with no citation of its authority at `as_published` or `equivalent`
gets a warning: it may in fact be its owner's adaptation (OQ42, OQ43).

Outputs: a catalogue page per phenotype (`docs/phenotypes/<id>.md`, generated, all versions), the
name and definition authority in the registry, and `dpengine export-record --id <id> [--version N]`
(JSON) for a OneLondon phenotype library.

### Citations and fidelity

OLAF asks for a "documented source" at every level but has no field for it, and its provenance is
a level of responsibility, not a source. A phenotype built from an NHS England specification, an OpenSAFELY
code list, an HDR UK Phenotype Library entry or a published paper records each source as a
citation. This is a proposal to take back to OLAF (OQ43).

```yaml
citations:
  - publisher: academic          # nhs_england, nice, ukhsa, opensafely, hdruk_phenotype_library, academic, other
    citation: "https://doi.org/10.xxxx/placeholder"
    version: "published 2016"
    fidelity: adapted
    modifications: "OLIDS codes in place of Read v2; lookback 24 months, not 12"
    licence: "CC BY 4.0"
```

| `fidelity` | Meaning | `modifications` |
| --- | --- | --- |
| `as_published` | Same logic and code lists; only table and column names translated | not needed |
| `equivalent` | Changed only to fit our data (for example Read v2 codes mapped to SNOMED), meant to find the same patients | required |
| `adapted` | Deliberate changes to the logic: lookback, thresholds, population | required |
| `inspired_by` | Uses the idea; the logic is substantially different | required |

- Fidelity is set per citation: a phenotype may take a code list as published and adapt its logic
  from a paper.
- `modifications` is free text. A structured list of kinds of modification waits until real cases
  show which kinds recur; adding one later breaks nothing.
- `equivalent` is a claim that can be tested: reproducing the published counts on our data is
  assurance evidence for it. Fidelity says how close the logic is to the source; the assurance
  level says how far the result can be trusted.
- Publisher kinds and fidelity values are configuration, listed in `docs/placeholders.md` until
  agreed.
- `citations` sits apart from `provenance` (the level of the responsible body) and `lineage_evidence` (the
  source records behind each row).

## Stages

| Stage | Content | Breaking? |
| --- | --- | --- |
| **A** (done) | Crosswalk, this plan, decisions and open questions, catalogue wording and OLAF layer | no |
| **B** (done) | Provenance and lifecycle: schema, folders by owner, scope, CODEOWNERS, pipelines, registry, canonical and presented columns. As built below | yes: schema, folders, two canonical and presented columns |
| **C** (done, but filtering by use) | Assurance and approved use: authorities and records (R31, R32), the weakest-input rule, `dp_assurance` and the catalogue, the minimum level to release behind a setting. As built below. Filtering presented views by use, behind a setting, follows with its worked example | adds governance files |
| **C2** (done) | Partner organisations (R33 to R38): organisations separate from subscribers, owners and authorities by organisation, GSTT receiving SEL's cut, opt-out of any visible phenotype. As built below | yes: governance files, rule 8, presented keys |
| **C3** (done) | Filtering presented views by approved use, behind a setting that starts off, with its worked example. As built below | adds a setting and a generated model |
| **D** (done) | Minimum record: schema fields including citations and `definition_authority`, required fields by level, catalogue pages, JSON export. As built below | yes: `name` and `purpose` required on every definition |
| **E** (done) | Frozen versions: once approved or released, a version's logic and everything it pins (value sets, status group version, inputs) cannot change; a change is a new version. Amendments for real errors. As built below | yes: status group files, group and component pins, `is_current` renamed |

Each stage brings its tests first, a CHANGELOG entry that names what breaks, the authoring guide and
principles brought up to date, and passes `make ci` and `make scope`.

## Stage B: as built

Built without a migration command or backwards compatibility: nothing is in production (R30). The
folders were moved and the keys rewritten once; old keys are rejected by the schema.

| Before | After |
| --- | --- |
| `meta.dp.class: certified \| local` | `meta.dp.provenance: national \| london \| local` |
| `meta.dp.stage: uat \| local \| certified \| deprecated` | `meta.dp.lifecycle: draft \| uat \| released \| retired` |
| `models/definitions/certified/<domain>/`, `local/<icb>/<domain>/` | `models/definitions/lds/<domain>/`, `<icb>/<domain>/` |
| `seeds/value_sets/certified/`, `local/<icb>/`; `class` in `meta.value_set` | `seeds/value_sets/lds/`, `<icb>/`; `provenance` (a value set is an OLAF cluster) |
| `status_groups/certified/`, `local/<icb>/`; `class` | `status_groups/lds/`, `<icb>/`; no `class` (engine configuration, not an OLAF asset) |
| Registry `class`, `stage`, `is_active` | `olaf_layer`, `provenance`, `olaf_provenance`, `lifecycle`, `is_released` |
| Canonical and presented `definition_class`, `definition_stage` | `definition_provenance`, `definition_lifecycle` |
| Rules keyed on class: opt-outs, `ended_by` (R4, R9), value sets and status groups a phenotype may use, `supersedes`, the death point, dbt `group` | Keyed on owner: "shared" means owned by `lds`. Same effect |
| `governance/quorum.yml` keys `certify_new_definition`, `change_existing_certified_rule`, `local_definition` | `release_shared_phenotype`, `change_shared_phenotype`, `icb_phenotype`. Same rules (OQ41 open) |
| `dpengine scope` scopes `certified`, `local:<icb>` | `owner:lds`, `owner:<icb>`. Same combinations allowed |
| CODEOWNERS placeholder team `lds-datapoints-certifiers` | `lds-datapoints-stewards` ("certified" now means OLAF level 4) |
| A deprecated input to an active phenotype: a warning | A retired input to anything still built: an error. Retiring is blocked until readers move (OQ14) |
| A value set pin checked by file path | Checked by value set id, so moving files is not a change |

New: `governance/platform.yml` `provenance_owners` (placeholders); `dpengine new-definition
--provenance`, writing a `draft` into the owner's folder. Tests: `engine/tests/test_olaf.py`. The
expected-results seeds did not change: the same phenotypes build the same rows.

## Stage C: as built

| Piece | Where |
| --- | --- |
| Approving authorities (placeholders, all `established: false`) | `governance/authorities.yml` |
| Approved uses and the level each needs; `release_requires_level` (off) | `governance/platform.yml` |
| Approval records | `governance/assurance/<authority>/<phenotype id>.yml` |
| Loading, hash, checks, weakest input, minimum level to release | `engine/dpengine/assurance.py` |
| `dpengine approve` | `engine/dpengine/cli.py` |
| Every approval, with `is_as_approved` (was `is_current` before stage E) and `is_established` | `models/generated/dp_assurance.sql` |
| Assurance column (current approvals as level, use, scope) | `docs/catalogue.md` |
| Scope `approval:<authority>`, alone in its pull request | `engine/dpengine/scope.py`, `.github/CODEOWNERS` |

Worked examples (placeholder decisions): `london_cdg` level 3 for planning and analysis of the four
released QOF diabetes phenotypes, the register's components first; `lds_peer_review` level 2 for
`urgent_care.ae_attendances_12m`; `nel_peer_review` level 2 for the NEL segmentation constellation,
whose inputs are covered (the tests show it refused at level 3 while an input is lower). The
expected-results seeds did not change.

## Stage C2: work list (partner organisations)

Decisions R33 to R40; proposed default for OQ47. Built without migration (R30).

1. `governance/organisations.yml`: `id` (short, stable: folders, phenotype ids, scopes), `name`,
   `kind` (a configured list: `icb`, `provider`, `pcn`, `academic`, `national_body`, `lds`),
   `parent` (the ICB it sits in, optional), `codes` (OQ47: `{system: ods | ons | local, code}`,
   placeholders until confirmed), `github_team`. `lds` is an organisation.
2. `governance/subscribers.yml`: each subscriber names its `organisation` and the cut it receives
   (`commissioner_id`). GSTT is added with SEL's cut (R35), its own placeholder account, and SEL's
   keys for now (R39). Only ICBs and GSTT subscribe; the validator checks a subscriber is an organisation.
3. Owners are organisations: folders, `owner:<org>` scopes, CODEOWNERS, `provenance_owners`
   (`local: organisations` instead of `subscribers`), value sets and status groups. A worked example
   phenotype owned by a provider (placeholder `gstt`).
4. Authorities name their `organisation`; `scope` is `london` or an organisation id. An approval
   scoped to an organisation covers that organisation only (R36); `<org>_governance` placeholders
   for providers at level 3. Level 4 `replicated_in` counts ICBs (R38).
5. Opt-outs (R37): a subscriber may exclude any phenotype visible to it. The validator drops the
   "local only" rule; `tests/test_shared_cannot_be_hidden_by_optout.sql` becomes a test that a shared
   phenotype opted out by one subscriber stays visible to the others; an opt-out hides only that
   phenotype's rows (R40). Briefing, CLAUDE.md rule 8, principles and the authoring guide change
   with it.
6. Keys (R39): `key_set` per subscriber in `governance/subscribers.yml`, one shared set to begin
   with; `dp_remap_key` hashes the key set, not the subscriber, so subscribers in one set receive
   the same keys. Moving a subscriber to its own set gives it its own keys. A test shows SEL and GSTT
   matching while shared and differing once GSTT has its own set.
7. Tests first (`engine/tests/test_organisations.py`), expected-results seeds for GSTT's presented
   views and a SEL opt-out of a shared phenotype, docs, `make ci`, CHANGELOG.

## Stage C2: as built

| Piece | Where |
| --- | --- |
| Partner organisations: id, name, kind, parent ICB, codes (ODS, ONS or local; placeholders, OQ47), team | `governance/organisations.yml`, `engine/dpengine/organisations.py` |
| Subscribers: the organisation, its cut (`commissioner_id`), accounts and `key_set`. GSTT receives SEL's cut | `governance/subscribers.yml`; `dp_subscribers` gains `key_set` and `organisation_kind` |
| Owners are organisations; `provenance_owners` `local: organisations`; dbt groups `org_<id>`; scope `owner:<org>` | `validate.py`, `registry.py`, `scope.py`, `scaffold.py`, `.github/CODEOWNERS` |
| Authorities name their organisation; scope `london` or an organisation; `gstt_peer_review` (2) and `gstt_governance` (3); level 4 counts ICBs | `governance/authorities.yml`, `assurance.py` |
| Opt-outs of any phenotype; an opt-out hides only its rows | `validate.py`, `governance/subscriptions/sel.yml` (SEL opts out of `qof.diabetes.gp` and keeps the register) |
| Keys by key set | `macros/dp_present.sql` (`dp_remap_key` takes the key set; `dp_present` takes an optional subscriber for tests) |

Worked examples and their checks: `gstt.diabetes.weight_recorded`, a provider-owned constellation
(`seeds/expected/expected_gstt_weight_recorded.csv`, `tests/test_gstt_weight_recorded.sql`); SEL's
opt-out of a shared component (`tests/test_optout_hides_only_its_phenotype.sql`, every presented
type); GSTT seeing SEL's rows with the same keys (`tests/test_gstt_receives_sels_cut.sql`); keys
following the key set (`tests/test_key_sets.sql`). Engine tests: `engine/tests/test_organisations.py`.
The other expected-results seeds did not change.

## Stage C3: as built

| Piece | Where |
| --- | --- |
| A subscriber's permitted uses (`uses`, optional; NEL: `planning_and_analysis` as the worked example) | `governance/subscribers.yml`, checked against `approved_uses` |
| The switch, off | `governance/platform.yml` `filter_presented_by_use` |
| Per subscriber, the phenotype versions approved for one of its uses: use, level | `models/generated/dp_use_filter.sql` (`render_use_filter`), generated whether or not the switch is on, so its effect can be reviewed first |
| Whether a subscriber is filtered (switch on and uses listed) | `dp_subscribers.is_filtered_by_use` |
| The filter | `macros/dp_present.sql` (`use_filter` forces it on or off in tests) |

A phenotype version counts for a use when it has a current approval (its logic unchanged) for that
use at the level `approved_uses` sets, by an authority scoped to London or to the subscriber's own
organisation, the same rule as the weakest input. An approval names a version, so a new version
starts unapproved. Worked example: with the filter forced on, NEL sees only the four QOF diabetes
phenotypes the London CDG approved at level 3 for planning and analysis
(`seeds/expected/expected_nel_use_filter.csv`, `tests/test_use_filter_nel.sql`); its own
constellation, approved at level 2 for exploratory use, drops out. Engine tests:
`engine/tests/test_use_filter.py`. The other expected-results seeds did not change.

## Stage D: as built

| Piece | Where |
| --- | --- |
| Minimum record fields, `definition_authority`, `citations`, `licence` | `engine/dpengine/dp_meta.schema.json` |
| Fields required by level; definition levels by kind; citation publishers and fidelity; default licence; repository | `governance/platform.yml` (`minimum_record`, `definition_levels`, `citations`, `default_licence`, `repository`) |
| The checks (errors and warnings) | `engine/dpengine/record.py`, called by `validate` |
| National body for the QOF and PDS definitions | `nhs_england` in `governance/organisations.yml` (kind `national_body`) |
| Registry columns `definition_authority`, `definition_name` | `models/generated/dp_registry.sql` |
| A page per phenotype, linked from the catalogue | `docs/phenotypes/<id>.md` (generated; stale pages removed) |
| The record as JSON | `dpengine export-record` |
| Scaffolded definitions carry `name` and `purpose` placeholders (and `definition_authority` when national) | `engine/dpengine/scaffold.py` |

Every definition was given a name and purpose; the AE accounting phenotype and NEL's constellation
(level 2) and the four approved QOF phenotypes (level 3) their fuller records. The citations are
placeholders: the QOF GP rule and PDS cite NHS England as `equivalent`; the SUS, CSDS and register
phenotypes cite it as `adapted`, because QOF reads GP records only. Those five therefore warn that a
national phenotype has no national-fidelity citation: OQ42, now with evidence for treating them as
LDS's (london). Engine tests: `engine/tests/test_minimum_record.py`. Moving descriptive fields out of
the content hash changed every hash; the worked-example approvals were re-hashed, nothing else in
them changed. No expected-results seed changed.

## Stage E: plan (frozen versions)

**The rule:** once a phenotype version is approved or released, what it computes cannot change. A
change of logic is a new version, which starts unapproved. This replaces "an approval goes stale when
the logic changes", which let a change to an approved input block its approved composites with no
way through (code review, issue 1).

Status groups are versioned and pinned like value sets (option A). Example: the made-up rule book
`clinical.frailty` ignores a lower frailty score after a higher one. If clinicians decide frailty can
improve, LDS adds group v2; every approved phenotype keeps following v1, and gives the same answers,
until its owner makes a new version pinning v2 and it is approved again. Approvals always describe
what is running, at the cost of a slower fix.

### E1. Pin everything a version depends on

1. Status groups get versions, one file each: `status_groups/<owner>/<id>/v<N>.yml`. A definition
   pins one: `status: {group: <id>, group_version: N}`. A group version pinned by a released or
   approved phenotype never changes. Today's groups become v1.
2. Inputs are pinned. A constellation's input versions are read from its `ref()` names (the model
   name carries the version), so its YAML does not change. A convergence declares
   `components: [{id: ..., version: N}]` and the generator uses exactly those versions.
3. The weakest-input rule follows the pinned input versions.
4. The hash covers the definition's own logic (SQL comments and whitespace ignored), the codes of
   its pinned value set versions, its pinned group version, and its inputs' ids and versions.

### E2. Freeze

5. A version is frozen once, on the base branch, it is released or has any approval (OQ52).
   `validate --base` compares its hash with the base, as pinned value sets are checked; a change is
   an error that says "add version N+1" and names the phenotypes that read it.
6. Drafts and unapproved UAT versions stay freely editable.
7. Amendments for real errors (a wrong code, a data protection problem): `governance/amendments.yml`,
   owned by LDS (OQ53), lists id, version, the hash now allowed, the reason, the date and who decided.
   It is merged first; the owner's pull request then passes. Approvals made before an amendment warn
   "approved before amendment: review", never fail.
8. "Content changed since approval" can then happen only through an amendment.

### E3. Help authors with the cascade

9. `dpengine new-version --id X` copies the latest version to a draft `X_vN+1` and lists its
   readers: what will need its own new version before X's can be released (the existing lifecycle
   rules already enforce the cascade).
10. Phenotype pages show the pins and any amendments.

### E4. Tests, worked example, docs

11. Tests first, including issue 1 itself: an edit to an approved component can no longer deadlock.
12. Worked example: draft `lifestyle.smoking` group v2 and a draft `lifestyle.smoking.gp` v2 pinning
    it; v1 and its expected results unchanged.
13. Principles, authoring guide (how to change an approved phenotype), checks, CHANGELOG.

### One owner per pull request

Approval records gain `hash_version`; the engine accepts the old hash and the new one during the
change. Stage E then merges as a platform change, and each authority re-hashes its own records in its
own pull request; the old form is then removed.

## Stage E: as built

As planned (R41 to R43), with these differences:

- **Approvals always count.** A mismatch between an approval's hash and the version is a warning
  ("content differs from what was approved", or "amended after approval" when an amendment explains
  it), never a loss of level. The freeze is what stops the content changing on main, so the warning
  only appears on a branch or for records made before stage E. This is the fix for issue 1: an edit to
  an approved input can no longer block its approved composites. `dp_assurance.is_current` became
  `is_as_approved`; `export-record` adds `is_amended`.
- **No `hash_version`.** Because a mismatch only warns, this change leaves the approval records
  untouched and merges as a platform change. The six worked-example approvals warn until each
  authority re-hashes its own records (`dpengine approve`) in its own pull request.
- **The freeze runs in `dpengine scope --base`,** not `validate --base`: it is the check every pull
  request already runs against main. It reads main with `git archive`, finds the versions frozen there
  (released, or with any approval) and compares the hash of each part: `sql`, `settings`,
  `value_sets`, `status_group`, `inputs`. An error names the parts that changed, the readers, the
  command for version N+1 and the hash an amendment would allow. Deleting a frozen version is an error
  (retire it). It fails closed: a main it cannot read is an error, except when main is in an older
  definition format (`DEFINITION_FORMAT`), when it warns; that happens only on a platform pull request
  such as this one. Amendments count only once merged (read at the base) and only from the hash on
  main. It replaces the pinned-value-set check (`check_pinned_unchanged`), which it covers.
- **What counts as a change to the SQL:** comments and spacing do not, except a comment holding Jinja
  code (dbt renders it, so a `{% set %}` there still runs); anything inside a string does.
- **`ended_by` is pinned too:** `{id, version, reason}`, as convergence components are
  `{id, version, can_reopen?}`.
- **`contesting_groups` need no pin (R43):** they exist only in legacy mode, name status labels, and
  sit in the definition's YAML, which the hash covers.
- **Not frozen:** the platform's death point (`demographics.deceased`) and the engine macros
  (`dp_resolve_status`, `dp_value_set`, ...). They are platform code, changed by platform pull requests
  with their worked examples; a phenotype's hash does not cover them.
- **Worked example:** `status_groups/lds/lifestyle.smoking/v2.yml` ignores "never smoked" after a
  smoking record instead of remapping it, and draft `lifestyle.smoking.gp` v2 pins it. v1 and its
  expected results are unchanged.

Engine tests: `engine/tests/test_frozen_versions.py`. `expected_quality_flags` gains
`definition_version` and v2's four flags (v1's rows are unchanged). Building v2 exposed a fault in the
`collapsed` shortcut: steps after a run of repeats reported the run's first date as the period's last
evidence. Its generated agreement test failed; the macro now carries the run's last date. No period
changed: the date only matters for expiry, which `collapsed` never has.

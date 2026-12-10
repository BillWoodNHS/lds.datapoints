# Reference: governance files

The files in `governance/` say who the partner organisations are, who receives data, who may approve
what, and the platform's settings. Each section below is one file: what it is for, who owns it, and
every setting, with the meaning and effect of each fixed value. The ideas behind them are explained
in [assurance](../concepts/assurance.md) and [what a subscriber sees](../concepts/presentation.md).

`dpengine validate` checks these files (`engine/dpengine/organisations.py`, `assurance.py`,
`freeze.py`, `validate.py`); `engine/tests/test_docs.py` fails if a setting or a fixed value is
missing from this page. After changing any of them, run `make generate`: several are generated into
models.

| File | Owned by (CODEOWNERS) | Pull request scope |
| --- | --- | --- |
| `organisations.yml`, `subscribers.yml`, `authorities.yml`, `platform.yml`, `quorum.yml`, `amendments.yml` | LDS data engineering | `platform` |
| `subscriptions/<subscriber>.yml` | That subscriber's team | `subscription:<subscriber>` |
| `assurance/<authority>/<phenotype id>.yml` | That authority's team | `approval:<authority>`, alone |

Placeholder values in these files (codes, team names, account names) are listed in
[placeholders.md](../placeholders.md).

## 🏢 `organisations.yml`: partner organisations

Who may own phenotypes and hold approving authorities (R33, R34). Receiving data is separate
(`subscribers.yml`).

### `kinds`

The kinds of organisation, as a list. Required. Extend it here, not in the engine. A kind decides the
provenance an organisation implies as a definition authority (`platform.yml` `definition_levels`).

| Value | Meaning | Provenance it implies (today) |
| --- | --- | --- |
| `lds` | The London Data Service. | `london` |
| `icb` | An integrated care board. | `local` |
| `provider` | An NHS trust or other provider (GSTT). | `local` |
| `pcn` | A primary care network. | `local` |
| `academic` | A university or research group. | `local` |
| `national_body` | A national body (NHS England). | `national` |
| `regional_body` | A London-wide body (OneLondon). | `london` |

### `organisations`

The organisations, one entry each. Required.

### `organisations.id`

Short and stable: used in folder names, phenotype ids (`<id>.<domain>...`), pull request scopes and
dbt groups (`org_<id>`). Never an external code, which can change. Required.

### `organisations.name`

The organisation's name. Required.

### `organisations.kind`

One of `kinds`. Required.

### `organisations.parent`

The ICB the organisation sits in (GSTT: `sel`). Optional; descriptive.

### `organisations.codes`

At least one external code, each `{system, code}`: `system` from the table below, `code` the
code in that system. Required. Nothing reads the codes yet (OQ47).

| `system` value | Meaning |
| --- | --- |
| `ods` | An NHS Organisation Data Service code. |
| `ons` | An ONS geography code (for an ICB). |
| `local` | A code LDS assigns, prefixed `LDS_`, for bodies with neither. |

### `organisations.github_team`

The GitHub team that reviews the organisation's files (CODEOWNERS). Optional.

## 📬 `subscribers.yml`: who receives data

The organisations that receive presented views (R35). Each is also in `organisations.yml`.

### `subscribers`

One entry per subscriber. Required.

### `subscribers.id`

The subscriber's organisation id. Required. The presented views are built for one subscriber at a
time (`dp_subscriber`), and opt-outs are filed under it.

### `subscribers.commissioner_id`

The cut it receives: the patients related to this commissioner in the entitlement timeline (by
practice registration or residence). Required. Two subscribers may share one cut: GSTT receives
SEL's (`commissioner_id: SEL`).

### `subscribers.accounts`

The subscriber's Snowflake accounts, matched with `CURRENT_ACCOUNT()` by the presented views.
Required.

### `subscribers.key_set`

Which set of pseudonymised keys it receives (R39). Required. Subscribers in one key set receive the
same key for a patient, so they can link their data; a subscriber in its own key set receives
different keys. Everyone is in `london` to begin with (`tests/test_key_sets.sql`).

### `subscribers.uses`

The approved uses its data sharing agreement permits, each one of `platform.yml` `approved_uses`.
Optional. With `filter_presented_by_use` on, the subscriber sees only phenotype versions approved for
one of these uses at the level the use needs; without `uses`, it is not filtered. Worked example: NEL
lists `planning_and_analysis` and would see only the four QOF diabetes phenotypes approved at level
3 by the London CDG (`seeds/expected/expected_nel_use_filter.csv`).

## 🙅 `subscriptions/<subscriber>.yml`: opt-outs

One file per subscriber, owned by that subscriber (R37).

### `subscriber`

The subscriber the file belongs to. Optional; defaults to the file name, and must equal it: CODEOWNERS
protects the file by its name, so `nel.yml` may speak only for NEL (validation fails otherwise).

### `exclude`

Phenotype ids the subscriber opts out of: a list, even for one id. Optional. Any phenotype visible to it may be excluded,
LDS-owned ones included. An opt-out hides only that phenotype's own rows for this subscriber:
phenotypes built from it, and departure closure, are unchanged (R40). Example: SEL excludes
`qof.diabetes.gp` and still sees `qof.diabetes.register`, which reads it
(`tests/test_optout_hides_only_its_phenotype.sql`).

## 🏅 `authorities.yml`: approving authorities

The bodies whose decisions set a phenotype's assurance level (OQ38).

### `authorities`

One entry per authority. Required.

### `authorities.id`

The authority's id. Required. Its records live in `governance/assurance/<id>/`.

### `authorities.name`

Its name. Required.

### `authorities.organisation`

The organisation it belongs to. Required.

### `authorities.grants`

The OLAF assurance levels it may grant, a list. Required. Level 1 needs no record: every phenotype
starts there.

| Value | Meaning (OLAF 1.2) | Who grants it here |
| --- | --- | --- |
| `2` | Published for reuse: peer reviewed within the owner's own organisation. | `<org>_peer_review`, for that organisation's phenotypes. |
| `3` | Approved for a named use. | An ICB's clinical design group for its own subscription; the London CDG across London. |
| `4` | OneLondon Certified. | `onelondon`, on the London CDG's recommendation, once replicated in at least two ICBs. |

### `authorities.scope`

Where its approvals apply. Required.

| Value | Meaning | Effect |
| --- | --- | --- |
| `london` | Every subscriber. | Its approvals count for every subscriber's views and checks. |
| an organisation id (`nel`) | That organisation only (R36). | Its approvals count only where that organisation is the subscriber: NEL's CDG approving a phenotype does not raise it for SEL. |

### `authorities.owners`

Whose phenotypes it may approve. Required.

| Value | Meaning | Effect |
| --- | --- | --- |
| `any` | Any owner's. | No restriction. |
| a list of organisation ids | Only these owners'. | An approval of another owner's phenotype is rejected. Peer review (level 2) lists only its own organisation (R32). |

### `authorities.recommended_by`

For a level 4 authority: the authority whose recommendation each of its records must cite (in
`recommendation_ref`). Optional.

### `authorities.github_team`

The team that owns its records folder in CODEOWNERS. Optional.

### `authorities.established`

Whether the body exists and its team is real. Required.

| Value | Effect |
| --- | --- |
| `true` | Its records count with no warning. |
| `false` | Its records still count, with a warning that the body is not yet established. All are `false` today. |

## 📝 `assurance/<authority>/<phenotype id>.yml`: approval records

One file per authority and phenotype, written by `dpengine approve` and merged in a pull request of
its own (R31).

### `phenotype`

The phenotype id; must match the file name. Required.

### `approvals`

The approvals, one entry per decision. Required.

### `approvals.version`

The phenotype version approved. Required. An approval covers that version only; a new version starts
at level 1.

### `approvals.level`

The level granted; must be in the authority's `grants`.

| Value | Meaning | Effect |
| --- | --- | --- |
| `2` | Published for reuse. | `use` must be `exploratory`. Requires the level 2 minimum record. |
| `3` | Approved for a named use. | Requires the level 3 minimum record. |
| `4` | OneLondon Certified. | Also needs `replicated_in` (at least two ICBs) and, where the authority has `recommended_by`, `recommendation_ref`. |

### `approvals.use`

The approved use, one of `platform.yml` `approved_uses`, at or above the level that use needs.
Required.

### `approvals.content_hash`

A 16-character hash of what was approved (the SQL, settings and pins: `engine/dpengine/assurance.py`
`phenotype_parts`). Required; `dpengine approve` computes it. If the version's content later differs,
the approval still counts and `validate` warns (R44).

### `approvals.decided_on`, `approvals.decision_ref`, `approvals.recorded_by`

When it was decided (`'YYYY-MM-DD'`), a reference to the decision (a minute), and who entered the
record (a technical user may enter it for an approver who does not use GitHub). All required.

### `approvals.evidence`, `approvals.conditions`

A link to the private evidence pack (never the pack itself, or any counts), and any conditions of
use. Optional.

### `approvals.replicated_in`, `approvals.recommendation_ref`

For level 4: the ICBs where the phenotype was replicated (at least two), and the recommendation it
rests on.

## 🩹 `amendments.yml`: corrections to frozen versions

The one way to change a released or approved version in place, for a real error (R41, R42). See
[change control](../concepts/change-control.md).

### `amendments`

A list, empty unless an amendment has been agreed. Required.

### `amendments.phenotype`, `amendments.version`

The frozen version it corrects. It must exist.

### `amendments.from_hash`, `amendments.to_hash`

The version's hash on main before the fix, and after it. The failing `dpengine scope --base` message
prints both. The freeze accepts the change only when both match and the amendment is already on
main.

### `amendments.reason`, `amendments.decided_on`, `amendments.decision_ref`

Why, when (`'YYYY-MM-DD'`) and a reference to the decision.

### `amendments.decided_by`

Who decided. One value only (R42):

| Value | Meaning |
| --- | --- |
| `lds` | LDS decides an amendment, with every approving authority agreeing it (`agreed_by`). |

### `amendments.agreed_by`

Every authority that approved the version. Validation fails if one is missing.

## 🔧 `platform.yml`: platform settings

### `death_point`

The LDS-owned status phenotype whose start is a patient's date of death (`demographics.deceased`).
Optional; leave it out to apply no death. Every status the engine resolves ends on that date with
`entity_terminated`, and evidence dated after it is ignored and flagged (`after_death`). The death
point and its components are exempt. Must be a resolved point in a terminal group.

### `approved_uses`

The approved uses, each with the lowest level at which it may be approved. Adding a use is a change
here (OQ39).

| Use | Meaning | Lowest level |
| --- | --- | --- |
| `exploratory` | Exploring the data: not for decisions. | 1 |
| `planning_and_analysis` | Planning, commissioning and population analysis. | 3 |
| `direct_care` | Informing the care of individual patients. | 3 |

Levels 1 and 2 are always exploratory only.

### `release_requires_level`

The lowest assurance level, for any use, a phenotype of each provenance needs before it may be
`released` (R26). Off until agreed (OQ40).

- `enabled`: `true` to apply it (validation then fails a released version below its level);
  `false` (today) to ignore it.
- `national`, `london`, `local`: the level for each provenance (placeholders: 2, 2, 1).

### `filter_presented_by_use`

`enabled`: `true` to filter presented views by approved use, for subscribers that list `uses`;
`false` (today) to present everything entitled. `dp_use_filter` is generated either way, so its
effect can be reviewed first (stage C3, OQ50).

### `minimum_record`

The fields a phenotype's record must fill at each assurance level, cumulative (level 3 needs levels 1
and 2 as well): keys `1` to `4`, each a list of `meta.dp` field names. Today `1` needs `name` and
`purpose`; `2` adds `intended_users`, `coverage` and `contact_role`; `3` adds `limitations`,
`effective_from` and `review_by`; `4` adds nothing more. The level is the phenotype
version's best approval (level 1 without one). See the
[definition reference](definition.md#-the-minimum-record-olaf-1-section-9).

### `definition_levels`

The provenance each organisation kind implies as a definition authority (OQ43): `<kind>: <provenance>`,
with `default` for every kind not listed. A phenotype's or value set's `provenance` must match.

Today: `national_body` gives `national`; `regional_body` and `lds` give `london`; `default` gives
`local` (ICBs, providers, PCNs, academics). Change a kind's level here, not in the definitions.

### `citations`

The values citations may use (R29; placeholders until OLAF agrees, OQ43):

- `publishers`: the allowed `publisher` values;
- `fidelity`: the allowed `fidelity` values (meanings in the
  [definition reference](definition.md#citations));
- `needs_no_modifications`: the fidelity values that need no `modifications`;
- `national_evidence`: the fidelity values that count as national evidence for a national phenotype.

### `default_licence`, `repository`

The licence a record carries when its definition names none (OQ45), and the repository named in the
exported record (OQ1).

## 👥 `quorum.yml`: consent to release

Which partner teams must approve which kind of change, for the `partner-quorum` check. **The check is
not built** (`docs/known-gaps.md`): today these settings are read by nobody, and review is manual. It
is consent to release on the shared platform, not clinical assurance (OQ41).

### `release_shared_phenotype`, `change_shared_phenotype`, `icb_phenotype`

A new LDS-owned phenotype, a change to the rule of a released LDS-owned one, and a partner
organisation's phenotype. Each has `required_teams`:

| Value | Meaning |
| --- | --- |
| `all_subscribers` | Every subscriber's team must approve. |
| `[owner]` | The owning organisation's team, plus LDS data engineering. |

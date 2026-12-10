# Reference: a status group file

A status group is the rule book for one kind of status: the values a status can take, and what the
engine does with each new piece of evidence. Every status phenotype in `mode: assertions`, and every
`pooled` convergence, follows one version of one group. How the engine uses it is explained, with
diagrams and worked examples, in [status resolution](../concepts/status-resolution.md);
`docs/status-groups.md` (generated) draws every group as a state machine.

**File:** `status_groups/<owner>/<group id>/v<N>.yml`, one file per version. A version pinned by a
released or approved phenotype never changes: a new rule is a new version, and each phenotype that
should follow it gets a new version pinning it ([change control](../concepts/change-control.md)).
`dpengine validate` checks every setting against the schema in `engine/dpengine/status_groups.py`
and the rules below; `engine/tests/test_docs.py` fails if a setting or a fixed value is missing
from this page.

```yaml
# status_groups/lds/lifestyle.smoking/v1.yml
id: lifestyle.smoking
version: 1
owner: lds
description: Smoking status. A change of value ends the old one as contested_or_countermanded.
values: [never_smoked, current_smoker, ex_smoker]
ordered: false
transitions:
  - {from: [current_smoker, ex_smoker], to: never_smoked, action: remap, as: ex_smoker}
  - {from: never_smoked, to: ex_smoker, action: accept}
  - {from: ex_smoker, to: current_smoker, action: accept}
unlisted: accept
end_precedence: [entity_terminated, terminating_clinical_event, contested_or_countermanded, expiry]
```

## `id`

The group's identifier, dotted snake_case (`renal.ckd_stage`). Required. The folder is named after
it.

## `version`

The version, an integer from 1. Required. Must match the file name (`v1.yml` holds `version: 1`).
Phenotypes pin it with `status.group_version` or `converge.group_version`.

## `owner`

The partner organisation that maintains the group (`lds`, or an organisation id). Required. Sets the
folder. An LDS-owned phenotype may follow only an LDS-owned group; a partner organisation's
phenotype may follow an LDS-owned group or its own.

## `description`

Free text: what the status means. Optional. Not part of a phenotype's approved content (the hash
leaves it out), so rewording it disturbs nothing.

## `values`

The values the status can take, as snake_case words. Required, at least one, each once. Every
`status_value` a phenotype emits must be one of these or a terminal value; anything else is ignored
and flagged (`unknown_value`). In an ordered group the order matters (below); otherwise, on a same-day
tie within one source, the value listed first wins.

## `ordered`

Whether the values are a scale. Optional; default `false`.

| Value | Meaning | Effect | Example |
| --- | --- | --- | --- |
| `true` | The values are listed from lowest to highest. | A new value later in the list ends the open period with `progression`; earlier in the list, `regression`. Enables `max_regression`. | `renal.ckd_stage`: stage 3a after stage 2 is progression. |
| `false` | The values are alternatives. | A different value ends the open period with `contested_or_countermanded`. | `lifestyle.smoking`: ex-smoker after current smoker. |

Either way, the old period ends the day before the new value's date, and the new value starts a new
period.

## `terminal`

Whether a status, once started, can never end. Optional; default `false`.

| Value | Meaning | Effect | Example |
| --- | --- | --- | --- |
| `true` | Permanent. | No ending applies: no change of value, no `ended_by`, no expiry. Required for `converge.start_from: highest_rank`, and for the platform's death point. | `demographics.deceased`. |
| `false` | Can end. | The endings below apply. | Every other group. |

## `terminal_values`

Values that end the open period rather than start one: "CKD resolved". Optional. An assertion of a
terminal value is an end event, with `end_reason = terminating_clinical_event`, on its date. It is
never a period of its own.

## `transitions`

Rules for evidence that is implausible after what came before. Optional. Each rule is
`{from, to, action}`, plus `as` for `remap`:

- `from`: the value, or list of values, last applied for this patient. The comparison is with the
  last value applied, even if that period has since ended.
- `to`: the value now asserted.
- `action` and `as`: below.

One rule per (`from`, `to`) pair; validation rejects a second. Every rule that matches **acts and is
flagged**: the assertion is written to `dp_quality_flags` with the rule and the action, and a period
resting on remapped evidence, or with an ignored assertion dated inside it, has
`has_quality_flags = true`.

| `action` value | Meaning | Effect | Example (`lifestyle.smoking`) |
| --- | --- | --- | --- |
| `accept` | The change is plausible; apply it as recorded, but count it. | Applied as recorded; flagged. | Ex-smoker to current smoker: a relapse. |
| `remap` | Read the assertion as another value, `as`. | Applied as `as`; flagged. Validation rejects a remap to a value the group would ignore. | "Never smoked" after any smoking record is read as "ex-smoker" (v1). |
| `ignore` | The evidence is not credible here. | Left out of the periods and out of their lineage; flagged, with its record keys. | "Never smoked" after any smoking record is ignored (draft v2). |

In patient p16's history (current smoker 2010 to 2012, ex-smoker 2013 and 2014, "never smoked" twice
in 2015, current smoker again in 2016), v1 and draft v2 give the same three periods. They differ in
what is recorded: v1 flags the two 2015 records as `remap` and keeps them in the ex-smoker period's
lineage; v2 flags them as `ignore` and leaves them out of it (`seeds/expected/expected_quality_flags.csv`).

## `unlisted`

What happens to a change of value that no rule lists. Optional; default `accept`.

| Value | Meaning | Effect |
| --- | --- | --- |
| `accept` | Any change not listed is an ordinary change. | Applied, and **not** flagged: quitting smoking is not a data-quality problem. The rules list only the changes worth recording. |
| `ignore` | Only the listed changes are allowed. | Any other change is ignored and flagged as `unlisted_transition`. The group's state machine then shows every allowed change. |

## `max_regression`

For ordered groups: a fall too far, too soon, is implausible. Optional. `{steps, within_days}`, both
required. An assertion that is `steps` or more places below the open period's value, dated within
`within_days` of the period's last evidence, is ignored and flagged as `max_regression`. A listed
transition rule for the same pair takes priority. Example (`renal.ckd_stage`,
`{steps: 2, within_days: 30}`): stage 4 recorded on 1 March, then stage 1 on 10 March, is ignored;
stage 3b on 10 March (one step) is an ordinary regression. Using it means the engine resolves the
point step by step (`recursive`), because the decision depends on dates.

## `end_precedence`

The default order of end reasons for every phenotype that follows the group: when several end
events fall on one date, the first listed wins. Optional; the default is the order of the table. A
phenotype's own `status.end_precedence` (or `converge.end_precedence`) overrides it. The effect is
described in the [definition reference](definition.md#statusend_precedence): only the order of
the first three changes a result today.

| Value | Meaning |
| --- | --- |
| `entity_terminated` | The patient died. |
| `terminating_clinical_event` | A terminal value, or a clinical `ended_by` point started. |
| `terminating_non_clinical_event` | A non-clinical `ended_by` point started. |
| `progression` | A move up an ordered group. |
| `regression` | A move down an ordered group. |
| `contested_or_countermanded` | A different value in an unordered group. |
| `expiry` | The period's time ran out. |

## 🔍 Rules checked beyond the schema

- The file sits at `status_groups/<owner>/<id>/v<version>.yml`.
- Every value a rule names is in `values` or `terminal_values`.
- One rule per transition; a remap produces a value the group would accept after the same value.
- A value that nothing can follow once it is current gives a warning (it ends only by an end event,
  expiry or death; sometimes that is intended).
- A `pooled` convergence and all its components follow the same group version.

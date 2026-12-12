# Status resolution: from records to periods

**In plain English.** A status answers "what was true for this person, from when to when?": a
smoker from 2010 to 2012, CKD stage 3a from 2018. Clinical records do not say that directly. They
say "on this day, someone recorded this". The engine reads those records in date order and works
out when each status started, when it ended, and why. It also catches records that do not make
sense, such as "never smoked" after years of smoking, and either corrects them, ignores them or
flags them, as the status group's rules say.

**Technically.** A status phenotype in `mode: assertions` emits one row per evidencing record (an
**assertion**). The generated model `<point>__steps` walks each patient's assertions as a finite
state machine whose states are the group's values, and `<point>__periods` turns the steps into
periods with `presumed_start`, `presumed_end` and `end_reason`. Rules that fired are written to
`dp_quality_flags`. Settings: [definition reference](../reference/definition.md#-status-settings-type-status)
and [status group reference](../reference/status-group.md). The design record is
[design/status-endings.md](../design/status-endings.md).

## 🔁 What decides each step

```mermaid
flowchart TD
  A[Next assertion for this patient, in date order] --> D{Breaks a platform rule?<br/>no_date, unknown_value,<br/>after_death, dated_after_load}
  D -- yes --> X1[Ignore, flag the rule]
  D -- no --> P{Compared with the last applied value,<br/>even if its period has ended}
  P -- same value, or none yet --> K[Accept]
  P -- a listed transition --> T{Its action}
  T -- remap --> M[Accept as the rule's value, flag remap]
  T -- ignore --> X3[Ignore, flag ignore]
  T -- accept --> K2[Accept, flag accept]
  P -- not listed --> MR{Ordered group, a period open, and a fall of<br/>max_regression steps or more within<br/>within_days of its last evidence?}
  MR -- yes --> X4[Ignore, flag max_regression]
  MR -- no --> U{unlisted}
  U -- accept --> K
  U -- ignore --> X5[Ignore, flag unlisted_transition]
  K --> O{Is a period open?}
  M --> O
  K2 --> O
  O -- yes, same value --> C[Confirm: add to lineage, restart a last_evidence clock]
  O -- yes, another value --> CH[Change of value: end the old period, start a new one]
  O -- no --> R{Has the patient history in this point,<br/>and is this source can_reopen: false?}
  R -- yes --> X2[Do not reopen: not_reopened, not flagged]
  R -- no --> S[Start a period on this date]
```

The group's rules compare each record with the last value applied, whether or not its period is
still open: once a period has ended (by expiry, say), a record that a transition rule remaps or
ignores after that value is still remapped or ignored. Only `max_regression` needs an open period.

A change of value ends the old period **the day before** the new one starts, with
`progression` or `regression` in an ordered group and `contested_or_countermanded` otherwise.
Separately, **end events** end the open period **on** their date:

| End event | Where it comes from | `end_reason` |
| --- | --- | --- |
| A terminal value (CKD `resolved`) | the group's `terminal_values` | `terminating_clinical_event` |
| Another point starting | the phenotype's `ended_by` | the `reason` given there |
| Death | `governance/platform.yml` `death_point` | `entity_terminated` |
| Time running out | `expiry` | `expiry` |

When several end events fall on one date, `end_precedence` picks the reason. A status of a
`terminal: true` group (death) never ends.

## 🧪 Worked example 1: an ordered group (CKD stage, p21, p22, p24)

`renal.ckd_stage` v1 is `ordered: true` (stage 1 up to stage 5), has the terminal value
`resolved`, and `max_regression: {steps: 2, within_days: 30}`.

| Patient | GP assertions | Periods | Why |
| --- | --- | --- | --- |
| p21 | 3a 2018-05-01; 3b 2022-02-01; 4 2023-09-01 | 3a 2018-05-01 to 2022-01-31 `progression`; 3b 2022-02-01 to 2023-08-31 `progression`; 4 from 2023-09-01, open | Each move up ends the old stage the day before. |
| p22 | 3a 2017-01-10; `resolved` 2020-04-01 | 3a 2017-01-10 to 2020-04-01 `terminating_clinical_event` | A terminal value ends the period on its own date. |
| p24 | 5 2023-03-01; 1 2023-03-08; 4 2023-06-01 | 5 2023-03-01 to 2023-05-31 `regression`, `has_quality_flags` true; 4 from 2023-06-01 | Stage 1 a week after stage 5 is four steps down within 30 days: ignored and flagged `max_regression`. Stage 4 three months later is an ordinary regression. |

```mermaid
stateDiagram-v2
  direction LR
  [*] --> stage_3a: 2018-05-01
  stage_3a --> stage_3b: 2022-02-01 progression
  stage_3b --> stage_4: 2023-09-01 progression
```

## 🧪 Worked example 2: an unordered group with rules (smoking, p16)

`lifestyle.smoking` is unordered: any change of value is `contested_or_countermanded`. Its rules
differ between group versions 1 and 2 in one place.

```mermaid
stateDiagram-v2
  never_smoked --> ex_smoker: accept (the earlier never was wrong)
  ex_smoker --> current_smoker: accept (relapse)
  current_smoker --> never_smoked: v1 remap to ex_smoker, v2 ignore
  ex_smoker --> never_smoked: v1 remap to ex_smoker, v2 ignore
```

p16's GP records: current smoker in 2010, 2011 and 2012; ex-smoker in 2013 and 2014; **never
smoked** on 2015-01-01 and 2015-06-01; current smoker in 2016 and 2017.

| Period | v1 (`lifestyle.smoking.gp`) | v2 (`lifestyle_smoking_gp_v2`, draft) |
| --- | --- | --- |
| current smoker 2010-01-01 to 2012-12-31 `contested_or_countermanded` | same | same |
| ex-smoker 2013-01-01 to 2015-12-31 `contested_or_countermanded`, `has_quality_flags` true | the 2015 "never smoked" records are **remapped** to ex-smoker: they confirm the period and are in its lineage | the 2015 records are **ignored**: they are not in the lineage |
| current smoker from 2016-01-01, open | same | same |

The periods are identical; what differs is the evidence behind the ex-smoker period, and the
`action` in `dp_quality_flags` (`remap` in v1, `ignore` in v2). This is why a change to a group's
rules is a new group version, followed by a new phenotype version that pins it
([change control](change-control.md)).

## 🧪 Worked example 3: expiry

Two clocks, set per phenotype (`status.expiry`):

- **From the start** (`pregnancy`, 300 days): codes on 10 Jan and 1 Jun 2024 still expire on
  5 Nov 2024.
- **From the last evidence** (`social.homeless.gp` version 1, now retired, 365 days): records on 10 Jan 2024
  and 1 Jan 2025 keep it open until 1 Jan 2026. Version 2, released, does not expire (R77): a housed record on
  1 Sep 2025 ends the period, and a new record on 1 Mar 2026 starts another, still open.

## 🔧 How the engine runs it

> [!NOTE]
> The engine chooses the cheapest of three strategies that gives the same answer (`single_pass`,
> `collapsed`, `recursive`; [design/status-endings.md section 8.1](../design/status-endings.md#81-status-groups-as-state-machines-and-three-ways-to-run-them)),
> and a generated test checks each shortcut against `recursive`. Authors do not choose it.

## 🔀 What `mode: periods` does instead

> [!WARNING]
> In `mode: periods` the SQL writes the periods itself and the engine applies **nothing**: no
> transition rules, no expiry, no death. Use it only where the periods really cannot be derived from
> records (the QOF diabetes examples do, for history).

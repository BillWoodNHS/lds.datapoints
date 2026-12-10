# Convergence: one concept across sources

**In plain English.** The same fact, such as "this person has diabetes", can be recorded by the GP,
by a hospital and by community services. A convergence combines them into one answer. You choose
how: believe any one source, wait until two agree, require all of them, or let every source take
part in a single history where any of them can start, change or end the status.

**Technically.** A convergence is a phenotype with `converges: status` and a `converge:` block
listing **components** (per-source status phenotypes, `role: component`) at pinned versions and a
`rule`. The engine generates its SQL into `models/generated/convergence/`; you write none. Its rows
land in `dp_canonical_status` with `derivation = converged`, and each row's lineage points to the
component rows behind it. Settings: [definition reference](../reference/definition.md#-convergence-settings-type-convergence).
OLAF calls it a multi-source composite phenotype.

## 🧭 Choosing a rule

```mermaid
flowchart TD
  Q{Does the status have<br/>more than one value,<br/>or can a source end it?}
  Q -- yes --> P[pooled: one history from<br/>every source's assertions]
  Q -- no, a single value --> W{How many sources must agree?}
  W -- any one --> A[any_of]
  W -- at least n --> N[min_n with n]
  W -- all of them --> L[all_of]
```

| Rule | Combines | Starts when | Ends when | Use for |
| --- | --- | --- | --- | --- |
| `any_of` | the components' periods | the first source starts | no source holds it | a register any source can evidence |
| `min_n` | the components' periods | `n` sources hold it at once | fewer than `n` do | corroboration |
| `all_of` | the components' periods | every source holds it | any one stops | the strictest definition |
| `pooled` | the components' **assertions**, as one history | any source starts it | any source ends or changes it, death or expiry | multi-value statuses (smoking, CKD stage), death |

> [!NOTE]
> `any_of`, `min_n` and `all_of` are for groups with one value: the validator rejects them for groups
> with several, because "overlap" of different values has no meaning.

## 🧪 Worked example 1: the diabetes registers (p2)

Three single-value components, three rules ([overview](../overview.md#-worked-example-patient-p2-and-diabetes)):

| Component | p2 from |
| --- | --- |
| `qof.diabetes.sus` | 2019-01-15 |
| `qof.diabetes.css` | 2019-02-20 |
| `qof.diabetes.gp` | 2021-05-05 |

```mermaid
gantt
  dateFormat YYYY-MM-DD
  axisFormat %Y
  section Components
  SUS        :2019-01-15, 2025-12-31
  Community  :2019-02-20, 2025-12-31
  GP         :2021-05-05, 2025-12-31
  section Rules
  any_of     :2019-01-15, 2025-12-31
  min_n 2    :2019-02-20, 2025-12-31
  all_of     :2021-05-05, 2025-12-31
```

p1 shows `min_n` waiting for agreement: GP from 2018-03-01 and community from 2020-06-10 give
`any_of` from 2018-03-01 and `min_n: 2` from 2020-06-10.

## 🧪 Worked example 2: pooled, and a source that may not reopen (CKD register, p22)

`renal.ckd_register` is `rule: pooled` over the GP and admitted patient care (APC) components.
Hospital coding carries chronic conditions forward from the history, so APC is listed with
`can_reopen: false`: it may start the status for a patient with no history in the point, and may confirm
or change an open period, but may not start one once the patient has history there (after an
ending or an expiry).

| Date | Source | Record | Effect on the register |
| --- | --- | --- | --- |
| 2017-01-10 | GP | CKD | starts |
| 2019-06-01 | APC | CKD | confirms (open, same value) |
| 2020-04-01 | GP | `resolved` | ends, `terminating_clinical_event` |
| 2021-11-20 | APC | CKD | **not reopened** (`not_reopened`, not flagged) |
| 2022-05-01 | APC | CKD | not reopened |

Result: one period, 2017-01-10 to 2020-04-01. Without `can_reopen: false`, the 2021 spell would
start a second period. The APC component on its own (`renal.ckd_register.apc`) is still open from
2019-06-01: it records what the hospital coded.

Compare `renal.ckd_register_corroborated`, `all_of` over the same two components: 2019-06-01 (when
APC agreed) to 2020-04-01 (when GP ended).

## 🥇 Ranks and same-day conflicts

In a pooled convergence the components are listed in **rank order**. When two sources assert
different values on the same day, the higher-ranked one wins. With `start_from: highest_rank`
(terminal groups only), the start date comes from the best-ranked source that has one, rather than
the earliest. The death point uses it, ranking civil registration, PDS, GP, APC, then ECDS: for p27,
GP and ECDS record death on 2025-01-03 and PDS on 2025-01-04; `demographics.deceased` starts on
2025-01-04, because PDS ranks above both. With the default (`earliest`) it would start on 2025-01-03.

## 🔚 Settings that end a pooled convergence

A pooled convergence takes `ended_by`, `end_precedence` and `expiry` in its `converge:` block, with
the same meaning as in a status definition ([status resolution](status-resolution.md)). The
components' own ending settings apply to the components only.

## 🏅 Assurance

> [!TIP]
> A convergence is no higher than its weakest component for the same use and scope (OLAF). Get the
> components approved first ([assurance](assurance.md)).

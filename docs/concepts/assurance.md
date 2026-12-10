# Assurance: how far a phenotype can be trusted, and for what

**In plain English.** Lifecycle says *where* a phenotype version is built. Assurance says *how far
it can be trusted*, and *for what*. A body with the standing to judge (a peer review group, a
clinical definitions group, OneLondon) looks at a version and records a decision: "version 1 is fit
for planning and analysis across London, at level 3". That decision is tied to exactly what was
reviewed, so a later change cannot borrow it.

**Technically.** An **approving authority** (`governance/authorities.yml`) records an **approval**
in `governance/assurance/<authority>/<phenotype id>.yml`: phenotype version, OLAF level, approved
use, the authority's scope, and a `content_hash` of the approved content (SQL, settings and pins).
The engine checks every approval (`dpengine validate`), builds `dp_assurance`, shows levels in the
catalogue and, when switched on, filters presented views by use. Settings:
[governance reference](../reference/governance.md#-authoritiesyml-approving-authorities).

## 🪜 The four levels

| Level | OLAF name | Who records it today | Uses it allows |
| --- | --- | --- | --- |
| 1 | Draft | nobody: every version without an approval | exploratory |
| 2 | Published for reuse | the owning organisation's peer review authority (`nel_peer_review` approves NEL's phenotypes) | exploratory |
| 3 | Approved for named use | an ICB's clinical definitions group (for that ICB), or the London CDG (across London) | the uses in `platform.yml` `approved_uses` that need level 3 or less |
| 4 | OneLondon certified | the OneLondon certifying authority, on the London CDG's recommendation, with the phenotype replicated in at least two ICBs | as level 3 |

Today `approved_uses` sets `exploratory: 1`, `planning_and_analysis: 3`, `direct_care: 3`.

## 📝 Recording an approval

```mermaid
sequenceDiagram
  participant A as Author (partner team)
  participant R as Approving authority
  participant T as Technical user
  participant CI as CI (dpengine)
  A->>A: fill the minimum record for the level sought
  A->>R: evidence pack (outside this repository)
  R->>R: decide: level, use, conditions
  R->>T: minute reference
  T->>CI: dpengine approve ... (pull request of its own)
  CI->>CI: authority grants level? scope? owners? hash? weakest input? minimum record?
  R->>CI: authority's team reviews and approves the pull request (CODEOWNERS)
  CI-->>A: version is now frozen (R41)
```

The checks, each with its message in `dpengine validate`:

- the level is one the authority `grants`, for a phenotype whose owner it may approve (`owners`);
- the use needs that level or less (`approved_uses`); levels 1 and 2 are for `exploratory` only;
- level 4 names `replicated_in` (two ICBs or more) and, if the authority has `recommended_by`, a
  `recommendation_ref`;
- the record's file name is the phenotype's id;
- the minimum record for the level is filled ([definition reference](../reference/definition.md#-the-minimum-record-olaf-1-section-9));
- a composite (convergence or constellation) is no higher than its weakest input for the same use
  and scope;
- an authority not yet `established` gives a warning: its approvals are placeholders.

## 🧪 Worked example: NEL's segmentation, and the weakest input

`nel.segmentation.diabetes_frequent_ae` is a NEL constellation over `qof.diabetes.register` and
`urgent_care.ae_attendances_12m`.

| Phenotype | Approval | Level for exploratory use (NEL) | Level for planning and analysis (NEL) |
| --- | --- | --- | --- |
| `qof.diabetes.register` v1 | London CDG, level 3, planning and analysis, London | 3 (any approval covers exploratory use) | 3 |
| `urgent_care.ae_attendances_12m` v1 | LDS peer review, level 2, exploratory, London | 2 | 1 |
| `nel.segmentation.diabetes_frequent_ae` v1 | NEL peer review, level 2, exploratory, NEL | 2: allowed, both inputs are 2 or more | 1 |

If the NEL CDG tried to record level 3 for planning and analysis, `validate` would fail: its input
`urgent_care.ae_attendances_12m` is level 1 for that use. Get the inputs approved first.

## 🔍 When the content no longer matches (R44)

An approved version is frozen ([change control](change-control.md)), so its hash keeps matching.
If it does not, because what the hash covers was redefined or an amendment changed the version, the
approval **still counts**, with a warning and `is_as_approved` false in `dp_assurance`, until the
authority reviews and re-records it. Changing the lifecycle or the description never affects it.

> [!WARNING]
> This is the state of the six worked-example approvals today: they were recorded before the hash
> was redefined, so `validate` warns about each. Whether an unexplained mismatch should fail CI on
> `main` is OQ55, to revisit once they are re-recorded.

## 👉 What assurance changes downstream

- The catalogue and each phenotype page show the levels, by use and scope.
- `minimum_record` grows with the level.
- With `filter_presented_by_use` on, a subscriber that lists uses sees only versions approved for one
  of them ([presentation](presentation.md#-worked-example-the-use-filter-nel-if-it-were-switched-on)).
- With `release_requires_level` on, a version cannot be `released` below the level set for its
  provenance. Off today (OQ40).

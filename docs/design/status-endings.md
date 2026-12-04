# Data Points: How statuses end (proposal v0.1)

Dec 4, 2026. Status: **the evidence-based model is adopted** (R8 to R10 in `docs/open-questions.md`);
the details in section 7 still need decisions. Nothing here is built yet. It answers three
questions from the owner, with the decisions already given folded in:

1. Which end reason wins when several apply on the same day?
   **Owner's direction:** vary per data point, with the order of preference in YAML, linked to the
   data points that countermand, regress or progress it. Consider how departure of entity relates
   to PDS.
2. Can contesting reach across owners?
   **Owner's direction:** certified points can be ended only by certified points. Open: may local
   points be ended by certified points?
3. Does contesting run before or after convergence?
   **Owner's direction:** work it out through two examples: smoking status (GP, CSDS, MHSDS) and
   chronic kidney disease (GP, CSDS, admitted patient care).

## 1. Summary of recommendations

| # | Recommendation |
| --- | --- |
| 1 | **The engine builds status periods; definitions supply evidence.** A status definition emits one row per evidencing record (an *assertion*: entity, value, date). A generated engine step turns assertions into periods and applies every ending rule. Hand-written period logic stays possible for statuses that need it, but contesting, progression, regression, expiry and death are applied by the engine only. |
| 2 | **Endings are declared in YAML, once per status group, with per-point overrides.** A status group lists its values, and whether they are ordered (so a change up or down is progression or regression) or not (so a change is contested). A definition may add other data points that end it (`ended_by`) and may reorder the default end-reason precedence (`end_precedence`). |
| 3 | **The ended point declares what ends it.** The owner of a point decides when it ends. That gives the ownership rule directly: a certified point may list only certified points in `ended_by`. A local point may list certified points and its own ICB's local points. **Recommended: yes, local points may be ended by certified points**: the local owner opts in by naming them, the certified owner never has to know, and nobody needs a local clone of a certified point just to end something. |
| 4 | **Death is platform-wide; departure stays presentation-only.** A certified `pds.death` point ends every status with `entity_terminated` without being declared. Departure of entity is not an end reason in canonical data and is never in a precedence list: the presentation layer applies it per subscriber from the PDS entitlement timeline, only when the departure is strictly earlier than the canonical end. |
| 5 | **Contesting runs before *or* after convergence, depending on what the convergence means, and the rule name says which.** Per-source components are always resolved within their own source. A *pooled* convergence (any source can start, change or end the status) pools assertions from all sources and contests afterwards. A *corroborating* convergence (`all_of`, `min_n`) combines each source's resolved periods, so contesting happens first. The examples in section 5 show why neither order works for every status. |
| 6 | **Convergence works on a status group, not a single value.** Converging "current smoker" and "ex-smoker" separately produces a patient who is both at once (section 5, scenario S1). |

## 2. What happens today

- Each status definition writes its own periods and `end_reason`. For example, `qof_diabetes_gp.sql`
  ends a period at the next "resolved" code.
- `meta.dp.status.contesting_groups`, `expiry_days` and `direction` are validated for shape and
  otherwise ignored.
- Nothing contests across definitions, nothing applies expiry, there is no death source, and the
  PMI picks the latest open period per definition, not per contesting group.
- Convergence (`dp_converge_status`) unions or intersects the *periods* of components that each
  carry one value. The worked SUS component is "open from the first spell", because hospital data
  has no ending event.

## 3. Proposed model

### 3.1 Pipeline

```text
definitions (assertions, or periods)          written by authors
  -> 1. resolve within each component         engine: periods per source, ending rules applied
  -> 2. converge                              engine: pooled (from assertions) or corroborating (from step 1)
  -> 3. cross-point endings                   engine: ended_by points, death, expiry; precedence for ties
  -> canonical status table                   no departure_of_entity, ever
  -> presentation                             departure_of_entity per subscriber, from the PDS timeline
```

### 3.2 Status groups

A status group is declared once, in its own file, owned like a definition:
`status_groups/certified/<group id>.yml` or `status_groups/local/<icb>/<group id>.yml`. Every
definition in the group refers to it, so the values and rules are not repeated per source.

```yaml
# status_groups/certified/lifestyle.smoking.yml
id: lifestyle.smoking
class: certified
values: [never_smoked, current_smoker, ex_smoker]
ordered: false                       # a change of value ends the old one as contested_or_countermanded
transitions:                         # optional: allowed changes; others are reported, not applied (OQ24)
  never_smoked: [current_smoker]
  current_smoker: [ex_smoker]
  ex_smoker: [current_smoker]
end_precedence:                      # default for every point in the group
  [entity_terminated, terminating_clinical_event, contested_or_countermanded, expiry]
expiry: null                         # see section 3.7
```

```yaml
# status_groups/certified/renal.ckd_stage.yml
id: renal.ckd_stage
class: certified
values: [stage_1, stage_2, stage_3a, stage_3b, stage_4, stage_5]
ordered: true                        # up the list is progression, down is regression
terminal_values: [resolved]          # ends the current value; never presented as a status itself
end_precedence:
  [entity_terminated, terminating_clinical_event, progression, regression, contested_or_countermanded, expiry]
```

### 3.3 Definitions

```yaml
# a per-source component that emits assertions
meta:
  dp:
    id: renal.ckd_stage.gp
    type: status
    role: component
    status:
      group: renal.ckd_stage
      mode: assertions               # one row per evidencing record; the engine builds the periods
      ended_by:                      # other data points whose start ends this one
        - {id: renal.ckd_resolved, reason: terminating_clinical_event}
      end_precedence:                # optional: overrides the group's order for this point only
        [entity_terminated, terminating_clinical_event, regression, progression, expiry]
```

```yaml
# the convergence of the group across sources
meta:
  dp:
    id: renal.ckd_stage
    type: convergence
    converges: status
    converge:
      group: renal.ckd_stage
      rule: pooled                   # pooled | any_of | all_of | min_n
      components:                    # listed in rank order: on a same-day tie the higher source wins
        - {id: renal.ckd_stage.gp}
        - {id: renal.ckd_stage.csds}
        - {id: renal.ckd_stage.apc, can_reopen: false}   # section 3.6 (OQ25)
```

- **Two kinds of same-day tie.**
  - *Several endings on one date:* the reason earliest in the point's `end_precedence` wins, and the
    others stay in lineage.
  - *Conflicting evidence from different sources on one date,* such as GP ex-smoker and MHSDS
    current smoker: in a convergence, the higher-ranked source wins (decided, R10). Components are
    listed in rank order.
  - *Conflicting evidence within one source on one date:* the later recorded date wins; if that
    also ties, the group's value order decides (OQ23).
- **Validator rules:**
  - every `ended_by` id exists;
  - a certified point lists only certified points;
  - a local point lists only certified points or points of its own ICB;
  - every value a definition emits is in its group;
  - `end_precedence` names only the canonical end reasons, never `departure_of_entity`.

### 3.4 Who may end whom (question 2)

| Ended point | May be ended by |
| --- | --- |
| Certified | Certified points only (your rule), and death |
| Local, owned by ICB X | Certified points, ICB X's local points, and death (**recommended**) |
| Local, owned by ICB X | Another ICB's local points: **no** |

Endings are resolved in the canonical layer, once for every subscriber, so they must not depend on
who is looking. These rules guarantee that. A certified ender can't be opted out of. A same-owner
local ender is part of the ended point's own definition: a subscriber who opts out of NEL's ender
but not NEL's ended point still sees the ended point close. That is consistent, because NEL defines
when its own point ends. Allowing another ICB's local enders would make one ICB's point depend on
another ICB's definition, which nobody else reviews.

### 3.5 Death and departure (the PDS considerations)

- **Death** is a certified, platform-owned point (`pds.death`, from the PDS date of death). The
  engine applies it to every status as `entity_terminated`, with no declaration needed. A point's
  `end_precedence` still decides a same-day tie, for example a terminating clinical event on the
  day of death.
- **Departure of entity** comes from the same PDS data but means something else: the patient left
  one commissioner's sphere, not the world. It stays presentation-only and per subscriber
  (`dp_present`). The presented end is the departure date only when that is strictly earlier than
  the canonical end; otherwise the canonical end and reason stand. So when PDS removes a
  registration a few days after a death, the death still shows as `entity_terminated`.
- **Gap today:** with no death source, a patient who dies shows `departure_of_entity` to every
  commissioner, because PDS ends their registration. `pds.death` is needed before production
  (OQ27).

### 3.6 Whether a source may reopen a status

Ranking settles conflicts *on the same day*. A different question arises when sources disagree on
*different* days: may a later record from source B overturn an ending that source A recorded
earlier?

Sources record different things:
- A GP record of "CKD resolved" is a clinician's statement that the condition ended.
- A hospital admission record lists the conditions coded for that admission. Chronic conditions are
  often carried forward from the history, and hospital data never records that a condition ended.

So an APC code for CKD in 2021 is good evidence that the patient *has had* CKD. It is weak evidence
that CKD *came back* in 2021 after the GP recorded it as resolved in 2020. Scenario K2 shows the
difference.

`can_reopen: false` on a component says: evidence from this source may start a status for a patient
with no history in the group, and may confirm an open one (it is kept in lineage), but it may not
reopen a status that another source has ended. Ranking alone can't express this. In S1, MHSDS ranks
below GP, but its record of a relapse *should* overturn the GP's earlier ex-smoker record. So the
setting is per source, per convergence: MHSDS may reopen smoking status, while APC may not reopen
the CKD register.

This is separate from whether a source can specify a stage at all. A source that records only "has
CKD" (an unspecified code such as ICD-10 N18.9) simply emits no stage evidence: its component maps
no records to stage values. No setting is needed.

### 3.7 Expiry

Some statuses have no ending evidence and are assumed to end after a time: the group's `expiry`.
There are two kinds, and they behave differently when more evidence arrives during the period:

| Kind | Example | Setting | Behaviour |
| --- | --- | --- | --- |
| **Fixed duration** from onset | Pregnancy (about 300 days); a post-operative recovery period | `expiry: {days: 300, from: start}` | Expires 300 days after the period started, however many further pregnancy codes arrive. A new code *after* expiry starts a new period (a new pregnancy) |
| **Assumed true while it keeps being recorded** | Homelessness or a carer role, re-recorded at reviews; "seen in the past 12 months" statuses | `expiry: {days: 365, from: last_evidence}` | Each new record restarts the clock. Expires 365 days after the most recent record |

With pregnancy codes on 10 Jan and 1 Jun 2024: `from: start` expires on 5 Nov 2024 (correct for
pregnancy). `from: last_evidence` would run until 28 Mar 2025 (wrong). With homelessness recorded on
10 Jan 2024 and again on 1 Jan 2025, `from: start` would expire it on 9 Jan 2025 despite the new
record (wrong), and `from: last_evidence` keeps it until 1 Jan 2026 (correct). Each status group
chooses one (OQ26).

## 4. Assertions, not periods

Contesting across definitions only works if the engine knows when each value was *re-asserted*.
For example: a smoker code, then an ex-smoker code, then a new smoker code. A definition that only
knows about smoker codes writes one continuous period from the first one. The engine can close it at
the ex-smoker code, but has no way to start the second period. With assertions, the engine sees all
three dates and builds three periods. Assertions also make authoring simpler: the author selects
the evidencing records and maps them to values.

An assertion row uses the status contract: `presumed_start` = the clinical date, `presumed_end`
null, `status_value` the asserted value, and lineage to the record. `mode: assertions` tells the
engine to treat each row as evidence, not as a period.

## 5. Worked scenarios (question 3)

Dates are clinical dates. "Per-source first" = resolve each source on its own, then converge.
"Pooled" = pool all sources' assertions, then resolve once. In the tables, an end date is the day
before the next status starts (OQ22).

### Smoking status (GP, CSDS, MHSDS)

**S1. A relapse seen by another service.**
- GP: current smoker 2019-03-01, then ex-smoker 2021-06-01.
- MHSDS: current smoker 2022-02-10.
- CSDS: ex-smoker 2023-01-15.

| Approach | Result | Verdict |
| --- | --- | --- |
| Per-source first, then any_of per value | Current smoker 2019-03-01 to 2021-05-31 and from 2022-02-10 (open, from MHSDS). Ex-smoker from 2021-06-01 (open, from GP) | **Wrong:** current and ex-smoker at the same time, and the PMI can't choose |
| Pooled | Current 2019-03-01 to 2021-05-31 (contested); ex 2021-06-01 to 2022-02-09 (contested); current 2022-02-10 to 2023-01-14 (contested); ex from 2023-01-15 (open) | **Right:** one coherent timeline, ending as ex-smoker |

**S2. An impossible transition.**
- GP: never smoked 2015-05-01.
- MHSDS: current smoker 2020-03-01.
- GP: never smoked 2021-07-01, from a template default.

Pooled resolution has to decide what "never smoked" means after "current smoker". Either it is
rejected because the transition isn't allowed (status stays current smoker, with a data-quality
flag), or it is read as ex-smoker. Per-source first doesn't see the conflict at all. **Shows:**
pooled resolution needs transition rules (OQ24), and they belong to the group, not the source.

**S3. A same-day conflict.**
- GP: ex-smoker 2022-04-05.
- MHSDS: current smoker 2022-04-05.

Only pooled resolution meets this. The convergence ranks its sources (decided, R10). With GP ranked
above MHSDS, the patient is an ex-smoker from 2022-04-05; the MHSDS record stays in lineage.

### Chronic kidney disease (GP, CSDS, admitted patient care)

**K1. Stage, a ladder.**
- GP: stage 3a 2018-05-01, stage 3b 2022-02-01, stage 4 2023-09-01.
- APC: N18.4 (stage 4) during an admission 2021-03-10.

| Approach | Result | Verdict |
| --- | --- | --- |
| Per-source first, then any_of per stage | GP: 3a to 2022-01-31 (progression), 3b to 2023-08-31 (progression), 4 open. APC: 4 from 2021-03-10, open (APC has no endings). Stage 4 open from 2021 *and* stage 3b in 2022 | **Wrong:** two stages at once |
| Pooled | 3a to 2021-03-09 (progression); 4 2021-03-10 to 2022-01-31 (regression); 3b to 2023-08-31 (progression); 4 from 2023-09-01 | **Coherent**, but the "regression" may be an artefact: stage coded during an acute admission (AKI on CKD) |
| Pooled, APC ranked last | 3a to 2021-03-09 (progression); 4 2021-03-10 to 2022-01-31 (regression); 3b to 2023-08-31; 4 from 2023-09-01. Ranking doesn't help: the APC record is on a different day from the GP's | The admission-coded stage still causes a false regression |
| Stage component for APC left out | 3a to 2022-01-31 (progression); 3b to 2023-08-31 (progression); 4 from 2023-09-01. APC still contributes to the CKD register | **Probably what clinicians expect**: the author decides which sources may evidence stage |

**K2. Register (CKD stage 3 to 5), resolved in primary care, carried forward by hospital coding.**
- GP: CKD3 2017-01-10, then "CKD resolved" (or a stage 2 recode) 2020-04-01.
- APC: N18.3 2019-06-01 and 2021-11-20 (coded from history in an unrelated admission).

| Approach | Result | Verdict |
| --- | --- | --- |
| Per-source first, then any_of (today's behaviour) | GP 2017-01-10 to 2020-04-01; APC open from 2019-06-01; union: open from 2017-01-10 | **Wrong:** the GP resolution is lost, because APC never ends |
| Pooled, APC may start | Open 2017-01-10, ended 2020-04-01; reopened from 2021-11-20 | Reopened on carried-forward hospital coding: a clinical choice |
| Pooled, APC `can_reopen: false` | Open 2017-01-10, ended 2020-04-01; stays ended. The 2019 APC record confirms the open period | GP resolution respected |

**K3. Corroborated register ("CKD evidenced by both GP and APC").**
- GP: CKD3 2017-01-10 to 2020-04-01.
- APC: N18.3 2019-06-01.

The question is "when do the sources *agree*?", so each source's own resolved period is needed,
then the intersection: 2019-06-01 to 2020-04-01. Pooling assertions loses the information about
which source holds which view. **Shows:** `all_of` and `min_n` must contest within each source
*first*. This is today's convergence, and it stays right for this meaning.

**K4. Death and departure.**
- GP: CKD5 2022-03-01.
- PDS: date of death 2024-02-03; registration ended 2024-02-10.

Canonical: ended 2024-02-03, `entity_terminated`. Presented: the departure (2024-02-10) is later
than the canonical end, so the canonical end stands for every commissioner. Without `pds.death`,
every commissioner would see `departure_of_entity` on 2024-02-10.

### What the scenarios show

1. **For groups with more than one value (smoking, CKD stage), converging per value is always wrong.**
   It produces simultaneous contradictory values (S1, K1). Convergence must take the whole group.
2. **For an "any source" view, contesting must run *after* pooling** (S1, K1, K2). Otherwise a
   source that never ends (APC, SUS) keeps the status open for ever, and a change seen in one
   service is invisible to the others.
3. **For a "sources agree" view, contesting must run *before* combining** (K3). Pooling cannot
   express agreement.
4. **Per-source components are always resolved within their source.** They are visible by
   default, as "what this source says", and that view must be internally consistent.
5. **It also depends on the source, not only the data point** (K1, K2). One source can be good
   evidence of a stage while another isn't: the author includes it or not. One source can be
   trusted to reopen a status in one group but not in another: `can_reopen` (section 3.6).

So the answer to question 3 is "it depends", but on the *meaning of the convergence*, which the
rule states:

| Rule | Meaning | Order |
| --- | --- | --- |
| `pooled` (new) | Any source can start, change or end the status; same-day ties go to the higher-ranked source; `can_reopen` limits reopening | Pool assertions, then contest |
| `any_of` | Union of periods; kept for single-value groups where no source ends another | Contest within each source, then union |
| `all_of`, `min_n` | Sources must agree | Contest within each source, then intersect |

The validator can steer authors: a group with more than one value, or with `ended_by` points from
other sources, needs `pooled` for an any-source view.

## 6. Effect on what exists

- **Worked example:** the QOF diabetes register becomes a `pooled` convergence over GP, CSDS and SUS
  in that rank, with SUS `can_reopen: false`, plus the existing `all_of` and `min_n` variants.
  Expected-results seeds are updated with the new behaviour and a K2-style patient added.
- **Contract:** unchanged for presented and canonical status tables. `meta.dp.status` gains `mode`,
  `ended_by`, `end_precedence`; `converge` gains `group`, `pooled`, rank order and `can_reopen`.
  `contesting_groups` and `direction` are replaced by the status group file.
- **PMI:** picks the current value per status group, not per definition; with pooled resolution
  there is at most one.
- **Build order:** the resolution steps are generated SQL, in the canonical layer; cost to be
  measured in the Snowflake spike.
- **New worked examples:** smoking (S1 to S3) and CKD stage (K1, K2) with expected results, before
  the QOF pilot.

## 7. Decisions

| # | Decision | Status |
| --- | --- | --- |
| 1 | Adopt the model: assertions, engine-built periods, status group files, `ended_by`, per-point precedence | **Decided** (R8) |
| 2 | Local points may be ended by certified points | **Decided: yes, if it works in the build** (R9) |
| 3 | Same-day conflicts between sources in a convergence: the higher-ranked source wins | **Decided** (R10) |
| 4 | Convergence rules `pooled`, `any_of`, `all_of`, `min_n` | Proposed |
| 5 | End date of a contested period: the day before the new status starts, or the same day | Proposed: day before (OQ22) |
| 6 | Same-day conflicts *within* one source | Proposed: later recorded date, then the group's value order (OQ23) |
| 7 | Disallowed transitions (never smoked after current smoker) | Proposed: not applied; reported as a data-quality flag (OQ24) |
| 8 | Per-source `can_reopen` in a convergence (section 3.6) | Proposed: yes, default true (OQ25) |
| 9 | Expiry from the start or from the last evidence, chosen per status group (section 3.7) | Proposed: per group, no default (OQ26) |
| 10 | `pds.death` as a certified platform point, required before production | Proposed: yes (OQ27) |

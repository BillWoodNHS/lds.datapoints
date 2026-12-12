# Data Points: How statuses end (proposal v0.2)

> [!WARNING]
> **Superseded in part (2026-12-10).** Adopted and built; the text below is the proposal as adopted
> and is unchanged. Superseded: the folders and file names in its examples
> (`models/definitions/certified/`, `status_groups/certified/<id>.yml`; now
> `models/definitions/lds/` and `status_groups/lds/<id>/v<N>.yml`, R28 and stage E); "certified"
> and "local" points in section 3.4 (now LDS-owned and an organisation's, R28); and the points
> section 8 lists. Current behaviour, with worked examples: [status resolution](../concepts/status-resolution.md),
> [convergence](../concepts/convergence.md); settings: [definition reference](../reference/definition.md),
> [status group reference](../reference/status-group.md).

Dec 4, 2026. Status: **adopted and built in v0** (R8 to R22 in `docs/open-questions.md`). The engine
is `macros/dp_resolve_status.sql` (generated per point by `dpengine generate`), the worked examples
are in `models/definitions/certified/` with expected results in `seeds/expected/`, and the choices
made while building it are listed in `docs/known-gaps.md` (items 10 to 20). Where the build differs
from this text, see section 8. It answers three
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
| 4 | **Death is platform-wide; departure stays presentation-only.** A certified, converged `demographics.deceased` point (an early implementation, not a production prerequisite) ends every status with `entity_terminated` without being declared. Departure of entity is not an end reason in canonical data and is never in a precedence list: the presentation layer applies it per subscriber from the PDS entitlement timeline, only when the departure is strictly earlier than the canonical end. |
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
transitions:                         # optional: implausible changes and what to do with them (section 3.8)
  never_smoked: [current_smoker]
  current_smoker: [ex_smoker]
  ex_smoker: [current_smoker]
end_precedence:                      # default for every point in the group
  [entity_terminated, terminating_clinical_event, contested_or_countermanded, expiry]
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
      expiry: null                   # per data point (section 3.7)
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
        - {id: renal.ckd_stage.apc, can_reopen: false}   # section 3.6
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

**Death.** A certified, converged data point, `demographics.deceased`. It is not a prerequisite for
production (R16), but it should be one of the first built in the pattern, because it exercises
convergence, ranking and terminal statuses together.

- **Sources, in proposed rank order:**
  1. the monthly civil registration of deaths;
  2. the PDS date of death (in the commissioning PDS data, refreshed weekly; latency to be measured);
  3. GP records (death recorded, or deregistration because of death);
  4. admitted patient care (discharge method: died);
  5. A&E, from ECDS (attendance outcome: died in department).
- **Terminal.** Once started it never ends: no `ended_by`, no expiry. Nothing can reopen
  it, and no evidence can end it.
- **The date comes from the highest-ranked source that evidences the death,** not the earliest.
  A hospital record often arrives first, and the civil registration (monthly, weeks later) is
  authoritative. A new convergence option, `start_from: highest_rank`, does this. The engine
  recomputes in full, so the date moves when the registration arrives. The point's key is
  therefore built from the patient and the data point, not the date, so it stays stable.
- **Evidence after death.** Any assertion in any group dated after the date of death is implausible
  (section 3.8). It is ignored and flagged, so it can't reopen or start a status. This also catches
  records that were mis-linked to the patient.
- **A wrong death record withdraws itself (R18).** The sources correct themselves: PDS and the civil
  registration are fully reloaded each week, so a wrong record is simply absent from the next
  load; GP data corrects the same record (business key), setting the death to null. The data point
  needs no withdrawal logic of its own, provided every component reads the **current state** of
  each record: the ingestion engine's `latest` model, leaving out records marked `__is_deleted`.
  It must never read a history model (`continuum`). At the next full recompute the death
  disappears, and the statuses it ended reopen. The ingestion history still holds the withdrawn
  version, so a "death withdrawn" data-quality flag is possible later, by comparing `continuum` with
  `latest`.
- **Effect on other statuses.** The engine ends every open status at the date of death with
  `entity_terminated`. A point's `end_precedence` still decides a same-day tie, for example a
  terminating clinical event on the day of death.

**Departure of entity** comes from the PDS registration and residence histories and means something
else: the patient left one commissioner's sphere, not the world. It stays presentation-only and per
subscriber (`dp_present`). The presented end is the departure date only when that is strictly
earlier than the canonical end; otherwise the canonical end and reason stand. So when PDS removes a
registration a few days after a death, the death still shows as `entity_terminated`.

**Until `demographics.deceased` exists,** a patient who dies shows `departure_of_entity` to every
commissioner, because PDS ends their registration. This is a known limitation, not a blocker.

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

Some statuses have no ending evidence and are assumed to end after a time. **Each data point sets
its own expiry and its own clock** (R15): `expiry: {days: N, from: start | last_evidence}`, or
`expiry: null` for none. The two clocks behave differently when more evidence arrives during the
period:

| Clock | Example | Setting | Behaviour |
| --- | --- | --- | --- |
| **From the start** (a fixed duration from onset) | Pregnancy; a post-operative recovery period | `expiry: {days: 300, from: start}` | Expires 300 days after the period started, however many further codes arrive |
| **From the last evidence** (true while it keeps being recorded) | "Seen in the past 12 months" statuses, such as a medication review or a recorded intervention. Not homelessness, which does not expire (R77) | `expiry: {days: 365, from: last_evidence}` | Each new record restarts the clock. Expires 365 days after the most recent record |

With pregnancy codes on 10 Jan and 1 Jun 2024: from the start, it expires on 5 Nov 2024 (correct).
From the last evidence, it would run until 28 Mar 2025 (wrong). With a review recorded on 10 Jan
2024 and again on 1 Jan 2025, and the status meaning "reviewed in the past year": from the start, it
would expire on 9 Jan 2025 despite the new record (wrong); from the last evidence, it lasts until
1 Jan 2026 (correct). (Homelessness was the example here until R77: it now ends only on a housed
record.)

**More than one pregnancy, including within nine months.** Expiry is only the fallback. The
pregnancy point should be ended by outcome evidence: `ended_by` points for delivery, miscarriage and
termination, each with its own end reason. Once a pregnancy has ended, the next pregnancy record
starts a new period, so a second pregnancy soon after a loss is a second period. Two refinements
make this work on real data:
- **Start from gestation where it is recorded** (`derivation = inferred`, as the requirements
  describe). A record at 12 weeks then starts the period 12 weeks earlier, not on the day it was
  recorded.
- **Late records of the earlier pregnancy.** A record dated after an outcome that still refers to
  the ended pregnancy (an antenatal code entered late, say) must not start a new one. That is an
  implausibility rule (section 3.8), for example "no new pregnancy evidence within 14 days of an
  outcome unless its gestation places onset after the outcome".

Without outcome evidence, a second pregnancy within 300 days of the first start is absorbed into
the first period until it expires. Outcome sources (maternity services, hospital delivery and
miscarriage coding, GP) should be part of the pregnancy pilot.

### 3.8 Implausible evidence

Impossible or implausible evidence is common in the data we receive. Examples:
- "never smoked" after "current smoker";
- CKD stage 5, then stage 1 a week later;
- GP activity after a registered death;
- a record dated before the patient's birth, or in the future.

The engine should not silently accept or silently drop any of these. **Proposal:** declarative
rules applied to the pooled evidence, in date order, before contesting. Every rule both *acts* and
*flags*.

**Actions:**

| Action | Effect | Example |
| --- | --- | --- |
| `remap` | Read the assertion as another value | "never smoked" after any smoking record is read as "ex-smoker". This is a common convention in smoking-status algorithms |
| `ignore` | Leave it out of the periods; keep it in lineage, marked ignored | Stage 5 to stage 1 within 30 days; any record after the date of death |
| `accept` | Apply it as recorded | Ex-smoker to current smoker (a relapse) |

**Flags.** Whatever the action, the record goes into a generated data-quality table
(`dp_quality_flags`): patient, data point, source, record keys, rule and action. It is presented with
the same entitlement as the data points, so each ICB can count problems by source and practice and
feed them back to suppliers.

**Where rules live:**
- **Per status group**, for clinical rules. Transitions (allowed, remapped or ignored); for ordered
  groups, the implausible jumps (`max_regression: {steps: 2, within_days: 30}`); minimum gaps (a new
  pregnancy soon after an outcome).
- **Platform-wide**, for every status: nothing after the date of death, nothing before birth, nothing
  dated after it was loaded.

```yaml
# status_groups/certified/lifestyle.smoking.yml (extract)
transitions:
  - {from: [current_smoker, ex_smoker], to: never_smoked, action: remap, as: ex_smoker}
  - {from: never_smoked, to: ex_smoker, action: accept}      # the earlier "never" was wrong
  - {from: ex_smoker, to: current_smoker, action: accept}
unlisted: accept                    # transitions not listed: accept | ignore (always flagged when listed rules exist)
```

**Defaults:**
- A group with no rules accepts everything and flags nothing, as today.
- The platform-wide rules always apply.
- Which rules a certified group has is part of its certification review.

**On the status row too (R20, decided).** Each status row gets a yes/no column,
`has_quality_flags`: true when any evidence behind that period was remapped or ignored. An analyst
counting ex-smokers can then see, or filter out, the periods resting on adjusted evidence, without
having to know about or join the data-quality table. It adds one column to the status contract
(every status table), which is cheapest to do before the pilot.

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
pooled resolution needs transition rules, and they belong to the group, not the source (section 3.8).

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
- Admitted care: discharge method "died", 2024-02-03. Civil registration (a month later): date of
  death 2024-02-02. PDS: registration ended 2024-02-10.
- GP: a medication review coded 2024-02-20 (a record mis-linked, or entered late).

Canonical: `demographics.deceased` from 2024-02-02, the registration date, because it ranks highest.
Until the registration arrives, the admitted care date (2024-02-03) is used. CKD5 ends 2024-02-02,
`entity_terminated`. The GP record of 2024-02-20 is ignored and flagged (section 3.8). Presented:
the departure (2024-02-10) is later than the canonical end, so the canonical end stands for every
commissioner. Without `demographics.deceased`, every commissioner would see `departure_of_entity`
on 2024-02-10.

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
| 4 | Convergence rules `pooled`, `any_of`, `all_of`, `min_n` | **Decided** (R11) |
| 5 | A contested period ends, by default, the day before the new status starts | **Decided** (R12) |
| 6 | Same-day conflicts within one source: later recorded date, then the group's value order | **Decided** (R13) |
| 7 | Per-source `can_reopen` in a convergence | **Decided** (R14) |
| 8 | Expiry and its clock (`from: start` or `last_evidence`) set per data point | **Decided** (R15) |
| 9 | `demographics.deceased`: an early certified, converged point, not a production prerequisite | **Decided** (R16) |
| 10 | Implausible evidence: `remap`, `ignore` and `accept` rules with a data-quality table (section 3.8) | **Decided** (R17) |
| 11 | Death: PDS as the second-ranked source; date from the highest-ranked source; wrong records withdrawn by reading current state | **Decided** (R18); PDS latency to measure |
| 12 | Add `has_quality_flags` to the status contract | Decided: yes (R20) |

## 8. As built (v0)

- **Endings by `ended_by`** end the status on the date the ender starts (as `qof_diabetes_gp` did
  with its resolved code), not the day before. Contesting ends the day before (R12).
- **Flags for unlisted transitions** (section 3.8 said "always flagged when listed rules exist"):
  only when the group sets `unlisted: ignore`. With `unlisted: accept` an unlisted transition is an
  ordinary change, such as quitting smoking, and flagging it would bury the real problems.
- **Event-like enders** (pregnancy outcomes) are status points with a short expiry, so each event
  starts its own period: `maternity.pregnancy_outcome.gp` expires 42 days after it starts.
- **Ending settings of a pooled convergence** (`ended_by`, `end_precedence`, `expiry`) sit in its
  `converge:` block; a definition's sit in its `status:` block.
- **Death** comes from `governance/platform.yml` (`death_point`), and the death point is resolved
  with `start_from: highest_rank` and a data point key without a date.
- Everything else in known-gaps.md, items 10 to 22.

### 8.1 Status groups as state machines, and three ways to run them

A status group is a finite state machine: the states are its values (plus "no open period"), and a
transition rule says what an assertion of one value does after another. `docs/status-groups.md`,
generated from `status_groups/`, draws each group. `dpengine validate` checks the machine:

- one rule per (from, to) pair: a second rule for the same pair could never apply;
- a `remap` may only produce a value the group would accept had it been recorded directly after the
  same value (otherwise remapping and recording disagree);
- a value that, once current, no other value can follow is reported as a warning (it is ended only
  by an end event, expiry or death; sometimes intended).

A patient's history is a path through that machine. The recursive state machine walks it one event
per step, which is always correct but costs one round per event on the longest history. Many points
need less, so dpengine chooses, per point, the cheapest strategy that gives the same steps:

| Strategy | When | How |
| --- | --- | --- |
| `single_pass` | no transition rules or `max_regression`, every source may reopen, expiry none or from the last evidence | Every assertion is applied, so the state before an event is the event before it: window functions (`lag`, running sums) give every step. No recursion. |
| `collapsed` | no `max_regression` and no expiry | A run of assertions of one value straight after an assertion (same `can_reopen`, and not a value a remap can produce) behaves as its first: the first is accepted, ignored or not reopened, and the rest do the same. Only the first of each run enters the recursion. |
| `recursive` | otherwise (`max_regression`, expiry from the start, or rules with expiry) | One step per event. |

Why the shortcuts hold: in `single_pass` no assertion can be ignored, remapped or blocked, so the
value after an assertion is that assertion's value, and an end event clears it; expiry from the last
evidence depends only on the previous event's date. In `collapsed`, a repeat of the value just
applied is always `accept` (the transition rules compare different values), and a repeat of an
ignored or blocked value meets the same state as its first and is treated the same; no decision
depends on dates, because there is no expiry or `max_regression`. The one date the state carries is
the open period's last evidence (`cur_last`, reported on every step): after an accepted run it is the
run's last date, so the state machine carries that forward (`run_last`), not the first's. Draft
`lifestyle.smoking.gp` v2 found this: its group ignores the "never smoked" records that follow p16's
run of ex-smoker records, and those steps report the run's last date.

Each non-recursive point has a generated dbt test, `tests/generated/test_<steps model>__agrees.sql`,
that builds the steps again with `strategy='recursive'` and requires every row to match (turn off
with `--vars '{dp_check_strategies: false}'`). Worked examples that exercise the shortcuts: smoking
`p16` (runs of repeated values, repeated remaps, and in v2 ignored records after a run) and the CKD register `p22` (a run of APC spells that
may not reopen).

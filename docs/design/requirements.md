# Data Points: Requirements (draft v0.1)

Dec 3, 2026

> [!WARNING]
> **Superseded in part (2026-12-10).** This is a record of the requirements as drafted; its text is
> unchanged. Where it differs from the repository, the repository wins ([README](README.md)). In
> particular: "Release and lifecycle" (stages and certification) is replaced by `lifecycle`,
> assurance levels and frozen versions ([change control](../concepts/change-control.md),
> [assurance](../concepts/assurance.md)); "Status data points" by the evidence model
> ([status resolution](../concepts/status-resolution.md)); "Entitlement and allocation" opt-outs by
> R37 and R40 ([presentation](../concepts/presentation.md)); "Authoring framework" certified and
> local definitions by owners and provenance (R28). Current behaviour: [overview](../overview.md).

## Purpose and scope

Data Points is a service on the London Data Service that lets partner analysts publish standardised facets of information about an entity, typically a patient, built from OLIDS and commissioning datasets, so that cohorts can be identified, counted and enriched with far less effort.

- **Consumers:** the standing subscribers (London ICB commissioning analysts) and research (SDE) accounts.
- **Sources:** OLIDS and commissioning datasets, read as dbt sources, never as refs.
- **In scope:** six data point types, a minimum common structure, an authoring framework, certified and local definitions, a UAT-to-production release path, entitlement-based allocation, lineage, and a current-only master patient index.
- **Parked in this version:** opt-out and local data opt-out (LDOO) withdrawal handling, clinical safety governance and sign-off of clinical logic, and the IG position on derived data.

## Decisions to date

1. There are six data point types: status, measurement, relational, accounting, constellation and convergence.
2. Analyst dbt models run inside LDS's Snowflake account, and partners submit PRs for approval. Partners may also deploy to their own accounts for local testing.
3. Contributing datasets (OLIDS, commissioning) are dbt `source()`s. Data point models may `ref()` each other, especially constellation points.
4. Every data point meets a minimum structural standard. Each type has one presented table holding all definitions of that type, not one table per definition.
5. Authoring is a SQL model written to the contract plus a YAML manifest per definition. The engine registers the models and unions them into the type table.
6. Definitions are either **certified** (agreed at London level) or **local**. Local definitions run and are visible to all partners by default, and any subscriber can opt out of a local definition, including one owned by another subscriber, through its own configuration.
7. The normal pathway is local, then run for everyone, then certified, and this does not need a UAT phase. Any change to an existing rule needs a view of the difference between old and new.
8. A UAT stream runs for all ICBs and does not affect production until all partners agree it is suitable.
9. The entity key stored is the core pseudonym, remapped per subscriber at presentation.
10. Allocation uses the PDS commissioning dataset: a patient is in a commissioner's sphere if registered **or** resident.
11. When a patient leaves a commissioner's sphere, the commissioner keeps seeing their data points. Status and other time-bounded points are shown closed with the cause *departure of entity*, and another commissioner may see the same point open.
12. Visibility is bounded only by the maximum end date of the patient's relationship to the commissioner.
13. The master patient index (PMI) is a current-only wide table, backed by SCD2-style history per data point type, with controls over which points and which attributes are promoted.
14. Measurements are converted to UCUM or SI, and the original value and unit stay visible.
15. Lineage from every contributing source to each data point is mandatory, at record level. Storage is cheap, and Iceberg is an option if volumes become excessive.
16. Build by full recompute first, which is simpler to orchestrate. Incremental can follow if cost or runtime demands it.
17. SDE research accounts are consumers of data points.
18. Pilots are QOF register data points first, then QOF indicator levels, with A&E frequent attenders as another candidate.

## Common data point envelope

Every data point, of any type, carries the attributes below. Each type adds its own payload (sections 5 and 6) but never removes any of these. All definitions of one type are presented in a single table, distinguished by `data_point_id`.

| Attribute | Purpose |
| --- | --- |
| `data_point_id`, `definition_version` | Which definition produced the row, and which version of it |
| `definition_class` | Certified or local |
| `definition_owner` | Organisation that owns the definition |
| `data_point_key` | Stable surrogate key for the row, so incremental builds remain possible later |
| `entity_type`, `entity_key` | Entity (patient first) and its core pseudonym |
| `source_datasets` | Dataset(s) that evidenced the point |
| `lineage` | Pointer to the contributing source records (section 11) |
| `derivation` | `observed`, `inferred` (e.g. pregnancy implied by a birth record) or `induced` (e.g. BMI from height and weight), or converged (combined from per-source points of the same concept) |
| `confidence` | Optional marker, available on all types, not only relational |
| Time attributes | As defined in section 4 |
| Run metadata | Build timestamp, release identifier, run identifier |

Structure is enforced at build time by CI contract checks, and the type table is generated from the registered definitions.

## Time semantics and naming

There are two different meanings of "first detected", and the bare phrase must not appear in any column name. Every definition uses the named terms below.

| Term | Meaning |
| --- | --- |
| `clinically_first_dated` | The earliest clinical effective date of the evidence for the state or event |
| `recorded_date` | When the source system recorded the evidence |
| `lds_first_seen` | When LDS first loaded the source record that evidences the point |
| `presumed_start`, `presumed_end` | Period over which a status is presumed true. An open status has a null end |
| `measured_at`, `recorded_at` | For measurements: when taken, and when recorded |

Rules:

- Each definition's manifest nominates the source column(s) that supply the clinical and recorded dates. Where several datasets contribute, the manifest states how they combine (default: earliest).
- `lds_first_seen` must be derived deterministically from source loading metadata, such as first appearance in the sequenced record log. It is never set by the build itself, otherwise a full recompute would reset it.
- Status periods and expiry are stated in clinical time. Rows are also stamped with the release that produced them.
- Whether past reports must be reproducible exactly as they were known at a given date is undecided (section 15). Full recompute does not provide this on its own.

## Status data points

A status is an edge between an entity and a status concept, true over a period, with the source that evidenced it. In addition to the common envelope it carries the status group and value, `clinically_first_dated`, `lds_first_seen`, `presumed_start`, `presumed_end` and `end_reason`.

**End reasons**

| Reason | Applies when |
| --- | --- |
| Progression | Another status succeeds it and is an advancement of the state |
| Regression | Another status succeeds it and is a reduction of the state |
| Contested or countermanded | Another status in the same contesting group replaces it (non-smoker to smoker) |
| Entity terminated | The entity's lifespan ended (death), which ends all of its statuses |
| Expiry | The status has a natural duration and no ending evidence arrived |
| Terminating clinical event | A clinician-led event ended it (treatment, procedure, clinically led termination) |
| Terminating non-clinical event | A life event or accident ended it |
| Departure of entity | The patient left the commissioner's sphere. **Presentation only**: it is applied per subscriber (section 8) and is never written to the canonical record |

Rules:

- **Naming:** a status must be true for the entire period it describes. Time-windowed statuses ("abroad in the past 90 days", "annual review in the past 12 months") are named for the window, not for the underlying act.
- **Contesting groups:** a status may belong to several groups. A new status in a group closes any existing one in that group.
- **Directionality:** a definition that uses progression or regression must document the direction.
- **Expiry:** set at the extreme of the clinically expected duration so that fewer than 1 in 100 are wrongly expired, with clinical input. Avoid expiry where ending evidence is reasonably expected to arrive.
- **Inferred statuses:** a status implied by other evidence (pregnancy implied by a birth record, backdated from gestation) carries `derivation = inferred`.
- **Sensitive outcomes:** end reasons for pregnancy and similar events are worded with care in published definitions.

## Measurement, relational, accounting, constellation and convergence data points

**Measurement** points record a typed value for an entity at a point in time. They are known true only at that time.

- Attributes: measurement type, original value and unit, standardised value and unit (UCUM or SI), numerator, denominator and multiplier where relevant, `measured_at`, `recorded_at`, and optionally the measuring clinician or team and organisation.
- The original value and unit are always retained alongside the standardised ones.
- Where one measure can be calculated from others (BMI from height and weight), the service calculates it and marks it `derivation = induced`.

**Relational** points describe a relationship between two entities over a period.

- Attributes: source entity, target entity, relationship type, direction (by source and target position), start and end dates, and confidence.
- Attributes of the related entity (for example LSOA deprivation) are not copied onto the patient. Instead, the join guidance is published so that analysts attach the right time-dependent facts themselves.

**Accounting** points tally or sum events over a period (emergency admissions in 12 months, total cost of care, new diagnoses).

- Attributes: measure, window definition (start, end, anchor), count or sum, unit.
- Each carries lineage to the events counted. The treatment of the window anchor, rolling at build time versus fixed snapshot dates, is an open decision (section 15).

**Constellation** points combine data points of different concepts, typically for segmentation and risk stratification. An example is two or more emergency admissions, aged over 25, and four or more long-term conditions.

- They may `ref()` other data point models and list the contributing points in their lineage.
- They inherit allocation from their inputs (section 8).

**Convergence** is the sixth data point type. It combines data points of the **same concept** that are evidenced by different sources, for example diabetes evidenced by GP records, unified SUS and community services. It differs from constellation points, which combine different concepts.

- A convergence is defined with `type: convergence` and names the type it converges. Its output lands in the table of that type (a status convergence lands in the status table, with the same contract) and carries `derivation = converged`.
- The components are ordinary per-source data points, one per source, tagged `role: component`. They are visible by default, so a point can be seen as evidenced by each source individually. An author can turn visibility off so that a component exists only as a building block.
- The combining rule is declared in the definition: `any_of` (union of the periods, the default for registers), `all_of` (only where every source evidences it), or `min_n` (at least n sources).
- Components may be promoted to the PMI like any other point. There is no restriction.
- Source-based visibility of converged points is deferred. Version 1 applies no source-based filtering: a converged point is visible to any subscriber entitled to the patient. Lineage allows a rule to be applied later (section 15).

## Entity and identity

Data points are stored against the **core pseudonym** and remapped to a per-subscriber key at presentation, so that no two subscribers share a patient key.

- The PDS commissioning dataset arrives from NECS already pseudonymised with the core key. Identifiable data arriving from other sources (for example PDS-traced GP data) is pseudonymised with the same key on receipt, which is a design pattern to preserve.
- The per-subscriber mapping is applied in the presentation layer, never in the definition models. Research accounts get their own mapping.
- The first entity type is the patient. The envelope is entity-type agnostic, so organisations and other entities can follow.

## Entitlement and allocation

A commissioner sees a patient's data points if the patient has ever been in their sphere of responsibility, and what they see is bounded by the end of that relationship. Both commissioners see the same core record, but each sees it as it stands relative to their own responsibility.

**Entitlement timeline.** Built from the PDS commissioning dataset as patient × commissioner × start × end, where a patient is in a commissioner's sphere if they are registered **or** resident. An open end means currently in the sphere. Unlike record-level allocation, this is a patient-level timeline.

**Source of the timeline.** PDS provides a full dated history of each patient's relationship to practices and to LSOAs. Registration intervals come from the practice history and residency intervals from the LSOA history. Both are mapped to commissioners using the current practice-to-ICB and LSOA-to-ICB relationships, which are supplied as sources by a separate process. Historical intervals are therefore attributed to the current ICB, and a change to a mapping restates history at the next full recompute. The resulting commissioner intervals are merged where they overlap or abut.

**Visibility rule.**

- Only the maximum end date of the patient's relationship to the commissioner matters.
- A point that ended before the patient joined is still visible. A diabetes point that ended in 2019 is visible to a commissioner the patient joins in 2022.
- No new data points are published for a patient after they leave. If they return, points calculated in the interim are added.
- The point's own dates do not otherwise restrict visibility. The end of the relationship is the only bound.

**Departure closure.** The canonical record never holds *departure of entity*. At presentation, a status is closed for a commissioner at the departure date and given that cause, so each commissioner can count their own patients over time.

|  | Canonical record | Commissioner A (patient left 2023) | Commissioner B (patient joined 2023) |
| --- | --- | --- | --- |
| Diabetes status | 2018, open | 2018 to 2023, closed, *departure of entity* | 2018, open |

If a patient returns, points calculated in the interim are added on top of what the commissioner already holds. Counts at any date use the entitlement timeline: a commissioner counts a patient at date D only if the patient was in their sphere at D and the point was active at D.

**Implementation constraints.**

- Data is stored once and shared through Snowflake shares.
- A row access policy filters rows but cannot change columns. The closure therefore needs a secure view or share layer that joins the entitlement timeline, probably keyed on `CURRENT_ACCOUNT()`. Its performance must be benchmarked early.
- Constellation points inherit allocation from their inputs.
- A research entitlement must relate to an ICB or to practices within an ICB. The relationship from that ICB or practice to the patient, taken from the PDS timeline, then drives visibility. Core relationship data points can later support attribution by these factors.

## Authoring framework

Each definition is a **SQL dbt model written to the contract** plus a **YAML manifest**. The manifest carries everything the engine and CI need, so analysts keep full flexibility in the SQL while structure stays enforced.

- **Sources and refs:** contributing datasets (OLIDS, commissioning) are referenced with `source()`. Other data point models are referenced with `ref()`, which is the normal route for constellation points.
- **Registry and engine:** CI validates each model against its manifest and the contract. The engine then unions all registered models of a type into that type's single presented table.
- **Local testing:** partners can deploy definitions into their own accounts for development before raising a PR into LDS's account.

| Manifest field | Purpose |
| --- | --- |
| `id`, `name`, `type`, `version`, `description` | Identity and versioning |
| `class`, `owner` | Certified or local, and the owning organisation |
| `sources` | Declared source datasets, checked against actual `source()` usage |
| `terminology` | Code sets or SNOMED refsets, with pinned versions |
| `time_columns` | Mapping of the clinical and recorded date columns |
| Status extras | Contesting groups, expiry, direction of progression, end-reason mapping |
| Measurement extras | Unit mapping to UCUM or SI |
| `pmi` | Whether the definition is promoted to the PMI and which attributes are shown |

**Certified and local.** Certified definitions are agreed at London level. Local definitions are owned by one organisation. By default a local definition runs and is visible to all partners, and any subscriber can opt out of seeing it, through the subscriber's own configuration rather than the owner's definition. For example, an ICB with a local replacement for a national QOF definition can hide the national one from its analysts.

## Release and lifecycle

Changes reach production through a UAT stream that runs for all ICBs and does not affect production until all partners agree it is suitable.

1. The author develops in their own account, optionally.
2. The author raises a PR into LDS's account, and it is reviewed and approved.
3. The approved set of PRs is released to the UAT stream, which runs for every ICB.
4. Partners review UAT outputs and agree, and only then is the set promoted to production.

**Local to certified.** A local definition is created first and runs for everyone in production. Certification is then a change of class, approved at London level, and does not need a UAT phase.

**Changing an existing rule.** Any change to a definition produces a new version and a comparison of old against new, showing patients and points added or removed, counts per commissioner, and changed dates. Value sets and cohorts can be pinned to a version, and moving a pin is an audited change.

Whether the all-partner UAT gate applies to changes to local-only definitions is an open decision (section 15).

## Lineage and audit

Lineage from each contributing source to the data point is a management and audit requirement. A data point may draw on several datasets.

- **Definition level (mandatory):** declared source datasets and tables, definition version, and release identifier.
- **Record level (mandatory):** the source table and primary keys of the records that contributed to each data point, stored with the point or in a linked table. Storage is cheap, and Iceberg is the fallback if volume becomes excessive.
- **Use by IG:** lineage is what allows IG to decide whether a derived point may be visible to a subscriber that is not entitled to every contributing source. Because lineage is held at record level, the decision on publication-based allocation (whether one or all contributing sources must be entitled) can be deferred and applied later without rebuilding.

**Evidence structure.** Lineage must record how the sources evidence a point: whether each contributing source independently evidences it (any one is enough), or whether the point is evidenced only by a conjunction of sources. Contributing records are therefore grouped into evidence sets per point, where each set is a combination of sources that together evidence the point.

For convergence points, an `any_of` rule gives one evidence set per contributing component point. An `all_of` rule gives a single evidence set holding all of the components together.

## Master patient index

The PMI is a **current-only wide table** with one row per patient. It is backed by the SCD2-style history held in each type's presented table, so history is never lost.

- **Promotion control:** only data points whose manifest has `pmi` enabled contribute, and the manifest also states which attributes of the point appear (for example current value, or start date).
- **Currency:** a column shows the current state only. Contesting groups already guarantee at most one current status per group.
- **Presentation:** the PMI goes through the same entitlement overlay and key remapping as the type tables.
- **Governance:** who approves a promotion, and whether it is limited to certified definitions, is an open decision (section 15).

## Pilot scope

1. **QOF condition registers** as certified status data points. These exercise contesting groups, pinned value sets and QOF-year versioning.
2. **QOF indicator levels**, such as "annual review in the past 12 months". These exercise time-windowed naming.
3. **A&E frequent attenders** as an accounting point on the commissioning side. This is a candidate to follow.

## Non-functional requirements

- **Build mode:** full recompute first, with stable `data_point_key` values so incremental builds can be added if cost or runtime requires.
- **Storage:** data is stored once and shared. Iceberg is an option for lineage or history if volumes become excessive.
- **Performance:** the presentation overlay (entitlement join plus key remapping) must be benchmarked under realistic volumes before adoption. Clustering on `data_point_id` is the first lever to test.
- **Cost:** compute for analyst-authored models runs in LDS's account. How it is attributed to partners is an open decision.
- **Quality:** CI enforces the contract, manifest completeness, declared sources against actual `source()` usage, and the naming rules in sections 4 and 5.

## Open decisions and parked items

**Open decisions** (each has a proposed default, for you to confirm or change)

| # | Decision | Proposed default |
| --- | --- | --- |
| 1 | Whether the all-partner UAT gate applies to local-only definitions | PR review always applies. The all-partner gate applies to certified definitions and shared infrastructure, because local definitions are visible to all |
| 2 | Who approves promotion to the PMI, and whether it is certified-only | Certified definitions only, approved by the same London-level body that certifies |
| 3 | Accounting window anchor | Rolling windows anchored at the build date, with fixed snapshot dates as an option per definition |
| 4 | Whether past reports must be reproducible as they were known at a date | Not required for v1. Record the release on every row so it can be added later |
| 5 | Who certifies a definition at London level, and by what process | To be agreed with OneLondon and the ICBs |
| 6 | IG rule for derived points built from sources a subscriber is not entitled to (one source or all, given evidence sets) | Requires IG team decision before production exposure. Record-level lineage with evidence sets supports either rule |
| 7 | Compute cost attribution for analyst-authored models | Not decided |

**Settled since v0.1**

- Visibility is bounded only by the end of the patient's relationship to the commissioner, and interim points are added on top when a patient returns.
- Research entitlement starts simple: it must relate to an ICB or to practices within one, and the relationship to the patient comes from the PDS timeline. Core relationship data points to support attribution are a later option.
- PDS provides full dated histories of patient relationships to practices and LSOAs, so the entitlement timeline can be built from it.
- Convergence is a sixth data point type. It combines the same concept across sources and lands in the table of the type it converges. Components are visible by default, an author can turn that off, and components may be promoted to the PMI.
- Source-based visibility of converged points is deferred, and version 1 applies no source-based filtering.

**Parked**

- Opt-out and LDOO withdrawal handling for derived points.
- Clinical safety governance (DCB0129) for definitions used in risk stratification.
- Clinical sign-off of expiry periods and status logic.

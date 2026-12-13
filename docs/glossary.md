# Glossary

Each term has a plain definition, then the technical one, where it lives, and the OLAF term if it
differs ([olaf-crosswalk.md](olaf-crosswalk.md) has the full mapping). Settings are described
property by property in [reference/](reference/definition.md).

## 🔀 Words that mean more than one thing

> [!TIP]
> Some words are used in more than one sense in this repository and in OLAF. When a sentence reads
> oddly, check this table first.

| Word | Senses | How this repository uses it |
| --- | --- | --- |
| **group** | (1) a **status group**: the values a status can take, and its rules; (2) a team of people, such as a peer review group | "Group" alone means a status group. People are an **organisation** or an **approving authority**. |
| **certified** | (1) OLAF assurance level 4, "OneLondon Certified"; (2) the old `class: certified` and `certified/` folder, removed in stage A | Only sense (1). The old folder became `lds/` (R28); the old class became `provenance`. |
| **version** | (1) a phenotype version (`version:` in `meta.dp`); (2) a status group version; (3) a value set version; (4) the version of a published specification in a citation | Each is pinned separately. A phenotype version pins a group version and value set versions. |
| **current** | (1) the open period of a status (no `presumed_end`); (2) a **current patient**: in the subscriber's sphere at the as-of date and alive (R49; `dp_canonical_current_patients`), the patients `dp_latest` and the PMI show; (3) "current smoker", a status value | An approval is never "current" or "out of date": it counts until the authority records a new decision (R44). |
| **owner** | (1) the organisation that maintains a definition (`owner`); (2) a CODEOWNERS team | `owner` is always an organisation id from `governance/organisations.yml`. |
| **provenance** | (1) OLAF's label for the level of the body responsible for a definition; (2) lineage, in some other systems | Only sense (1). Where a row came from is **lineage**. |

## 📖 Terms

**Approval** (assurance record). An authority's decision that a phenotype version is fit for a
use, at a level. *Technical:* an entry in `governance/assurance/<authority>/<phenotype id>.yml`
with the level, use, the hash of what was approved, and the decision reference. *See*
[concepts/assurance.md](concepts/assurance.md), [reference/governance.md](reference/governance.md#-assuranceauthorityphenotype-idyml-approval-records).

**Approved use.** What a phenotype may be used for: `exploratory`, `planning_and_analysis` or
`direct_care`. Each needs a minimum assurance level (`governance/platform.yml` `approved_uses`).
*OLAF:* approved use.

**Approving authority.** A body that may record approvals: a peer review group, an ICB's clinical
definitions group (CDG), the London CDG or OneLondon. *Technical:* an entry in
`governance/authorities.yml` with the levels it `grants`, its `scope` and whose phenotypes it may
approve (`owners`).

**Assertion.** One row a status definition writes for one evidencing record: "on this date, this
person had this value". The engine turns assertions into periods. *Technical:* `mode: assertions`;
`presumed_start` is the record's date, `presumed_end` and `end_reason` are null.

**Assurance level.** How far a phenotype version can be trusted: 1 draft, 2 published for reuse,
3 approved for a named use, 4 OneLondon certified. Separate from lifecycle. No approval means level 1.
*OLAF:* assurance level.

**Canonical table.** The single London-wide table of every data point of a type, before any
subscriber's cut. *Technical:* `dp_canonical_<type>` (and `_uat`), unions generated into
`models/canonical/`.

**Column contract.** The columns, in order and with types, every definition of a type must
produce. *Technical:* `engine/dpengine/contracts.yml`, enforced by dbt model contracts. *See*
[reference/columns.md](reference/columns.md).

**Component.** A per-source phenotype that a convergence combines. *Technical:* `role: component`;
it may be `visibility: hidden`.

**Conformed layer.** Source data made ready for every consumer, in its own project: OLIDS codes
mapped to SNOMED, clinical dates corrected (R64), rows keyed by `sk_patient_id` (R65), deleted and
test records dropped. This repository reads it by `source()`. *Technical:* R79, R80;
[design/conformed-layer.md](design/conformed-layer.md).

**Constellation.** A phenotype built from other data points of different concepts (for example,
diabetes and frequent A&E use). *Technical:* `type: constellation`, every `ref()` listed in
`inputs`. *OLAF:* composite phenotype.

**Convergence.** One concept combined across sources, such as the diabetes register from GP,
hospital and community components. *Technical:* `converges: status` with a `converge:` block; the
engine writes its SQL. *OLAF:* composite phenotype (multi-source). *See*
[concepts/convergence.md](concepts/convergence.md).

**Data point.** The value of a phenotype for one person on one date. A status row stores a run of
them as one period. *Technical:* a row in a canonical table, identified by `data_point_key`; its
phenotype is `data_point_id`. *OLAF:* data point.

**Definition authority.** The body responsible for what counts as a case (NHS England for a QOF
rule), as opposed to the owner, which maintains the code. *Technical:* `definition_authority`,
default the owner; its organisation kind fixes the provenance.

**Departure closure.** In a subscriber's view, a status period still open when the patient left
the subscriber's sphere ends on the departure date, with `end_reason` `departure_of_entity`. The
canonical row is unchanged. *See* [concepts/presentation.md](concepts/presentation.md).

**Entitlement.** Which patients a subscriber may see, and until when: those registered with a
practice in, or resident in, its commissioner's area. *Technical:* `dp_entitlement_timeline`,
from the dated PDS histories (residence: PDS's own commissioner, R83).

**Evidence set.** One way of supporting a row in its lineage. *Technical:* `lineage_evidence` is
an array of evidence sets (alternatives, any one enough), each an array of items (all needed).

**Expiry.** A status ends if nothing confirms it for a number of days. *Technical:*
`status.expiry: {days, from}`; end reason `expiry`.

**Freeze.** A version that is released or has any approval cannot change its logic; a change
needs a new version, or an amendment for a real error (R41, R42). *See*
[concepts/change-control.md](concepts/change-control.md).

**Key set.** Subscribers in one key set receive the same pseudonymised patient keys (R39).
*Technical:* `key_set` in `governance/subscribers.yml`.

**Lifecycle.** Where a version is built: `draft` (dev and PR checks), `uat`, `released`
(production), `retired` (nowhere). *Technical:* `lifecycle`. *OLAF:* OLAF's "draft" provenance is
`lifecycle: draft` (R24).

**Lineage.** The source records (or component data points) behind a row. *Technical:*
`lineage_evidence`. *See* [lineage.md](lineage.md).

**Opt-out.** A subscriber's choice not to receive a phenotype it could see (R37). It hides only
that phenotype's rows (R40). *Technical:* `exclude` in `governance/subscriptions/<subscriber>.yml`.

**Organisation.** A partner organisation: LDS, an ICB, a provider, a national or regional body.
*Technical:* `governance/organisations.yml`; definitions live under the owner's folder.

**Period.** From when to when a status value held, and why it ended. *Technical:* a status row
with `presumed_start`, `presumed_end` (null = open) and `end_reason`.

**Phenotype.** The rule that produces data points: a dbt model plus its `meta.dp` settings. The
repository used to call it a definition; both words appear. *OLAF:* phenotype.

**Cardinality** (of a relationship). How many targets a patient may have, and how many patients a
target, on any one date: `many_to_one` for a registered practice. *Technical:*
`relationship.cardinality` on a relational phenotype (R59).

**Latest data point.** A current patient's latest value of a phenotype: the latest period, measurement
or row, by type (R50). *Technical:* `dp_canonical_latest`, presented as `dp_latest`.

**PMI** (patient master index). One row per current patient, with the columns each promoted phenotype
names, built only from the latest data points (R51). *Technical:* `pmi:` in `meta.dp`;
`dp_canonical_pmi_current`, presented as `dp_pmi`.

**Presented view.** What a subscriber reads: canonical data cut by entitlement, closed at
departure, without hidden or opted-out phenotypes, with its keys. *Technical:* `dp_present`, in
`models/presented/`.

**Provenance.** OLAF's level of the body responsible for the definition: `national`, `london` or
`local`. Not where a row came from (that is lineage).

**Quality flag.** A record the status engine remapped, ignored or flagged for review.
*Technical:* `dp_quality_flags`; `has_quality_flags` on the period.

**Status group.** The values a status can take, whether they are ordered, which ones end it, and
the rules for implausible changes. *Technical:* `status_groups/<owner>/<id>/v<N>.yml`. *See*
[reference/status-group.md](reference/status-group.md).

**Subscriber.** An organisation that receives data: an ICB, or a provider receiving an ICB's cut.
*Technical:* `governance/subscribers.yml`.

**Use filter.** When switched on, a subscriber that lists `uses` sees only phenotype versions
approved for one of them. *Technical:* `filter_presented_by_use`, `dp_use_filter`. Off today.

**Value set.** A list of codes (SNOMED, ICD-10, ...) a phenotype reads, at a pinned version.
*Technical:* `seeds/value_sets/`, `dp_value_set()`. *OLAF:* cluster.

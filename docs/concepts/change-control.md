# Change control: lifecycle, versions, pins and the freeze

**In plain English.** Once people rely on a phenotype, its answers must not change under them. So
each phenotype has numbered versions. A new version is built and tried out before it replaces the
old one, and once a version is released or approved it is **frozen**: its logic cannot change. A
real mistake in a frozen version (a wrong code) is corrected only by a recorded, agreed
**amendment**. Readers of a phenotype name the version they read (a **pin**), so a new version
reaches them only when their owners choose to move.

**Technically.** `version` and `lifecycle` in `meta.dp`; pins in `terminology`, `status.group_version`,
`converge.components[].version`, `ended_by[].version` and the model a constellation `ref()`s;
`dpengine scope --base` enforces the freeze (`engine/dpengine/freeze.py`, R41); amendments in
`governance/amendments.yml` (R42). Settings: [definition reference](../reference/definition.md),
[governance reference](../reference/governance.md#-amendmentsyml-corrections-to-frozen-versions).

## 🚦 Lifecycle: where a version is built

```mermaid
stateDiagram-v2
  direction LR
  [*] --> draft: dpengine new-definition or new-version
  draft --> uat
  uat --> released
  released --> retired: once nothing built reads it
  draft --> retired
  uat --> retired
```

| `lifecycle` | Built in | In a canonical union | May read inputs that are |
| --- | --- | --- | --- |
| `draft` | your machine and PR checks | no | draft, uat or released |
| `uat` | the UAT stream | the `_uat` unions | uat or released |
| `released` | production (and UAT) | yes | released |
| `retired` | nowhere; still in the registry | no | nothing: nothing built may read it |

One version per id may be `released` at a time. Lifecycle is not assurance: a released version may
be level 1, and an approved one may still be in UAT.

## 🧊 What is frozen, and what is not

A version is frozen once it is `released` **or** has any approval.

| Frozen (approved content, in the hash) | Free to change (descriptive) |
| --- | --- |
| the SQL, comments and spacing aside | `lifecycle`, `description`, `name`, `purpose` |
| every setting not listed on the right: `type`, `status`, `converge`, `role`, `inputs`, ... | `visibility`, `pmi`, `provenance`, `definition_authority` |
| the codes of each pinned value set version | `intended_users`, `coverage`, `contact_role`, `limitations` |
| the pinned status group version | `variant_of`, `effective_from`, `review_by`, `licence`, `citations` |
| the versions of the inputs, components and enders it reads | |

`dpengine scope --base origin/main` runs in every pull request and names the part that changed:

```text
models/definitions/lds/qof/qof_diabetes_gp/qof_diabetes_gp.yml: qof.diabetes.gp v1 is released at
origin/main, so it is frozen, and the SQL changed: add version 2 (`dpengine new-version --id
qof.diabetes.gp`) rather than change this one; it is read by qof.diabetes.register v1, ..., which
will need new versions too. To correct a real error in place, merge an amendment in
governance/amendments.yml first (from_hash ..., to_hash ...)
```

(Shortened; the real message names every reader and the exact part that changed.)

## 🔁 Changing the logic: a new version, and the cascade

```mermaid
flowchart LR
  G1[status group<br/>lifestyle.smoking v1] --> P1[lifestyle.smoking.gp v1<br/>released]
  G2[status group<br/>lifestyle.smoking v2] --> P2[lifestyle_smoking_gp_v2<br/>draft]
  P1 --> C1[lifestyle.smoking pooled<br/>pins gp v1]
  P2 -. owner makes a new version<br/>pinning gp v2 .-> C2[lifestyle.smoking v2<br/>not yet made]
```

1. `dpengine new-version --id lifestyle.smoking.gp` copies the latest version to a draft
   `lifestyle_smoking_gp_v2` and lists the phenotypes that read the old one.
2. Edit the copy (here: pin status group `lifestyle.smoking` v2, which ignores "never smoked" after
   smoking instead of remapping it, [status resolution](status-resolution.md#-worked-example-2-an-unordered-group-with-rules-smoking-p16)).
3. Move it to `uat`, get it approved, release it, and set the old version to `retired` once nothing
   built reads it.
4. Readers keep the old version until their owners make new versions that pin the new one. Nothing
   moves on its own: that is the **cascade**, and it is deliberate. A new version starts at level 1.

The same holds for a status group or a value set: a version pinned by a released or approved
phenotype never changes; add `v<N+1>.yml` or a new `value_set_version` instead.

## 🩹 A real error in a frozen version: an amendment (R42)

For a wrong code or a data protection problem, where a new version would leave the error in what
people already use:

```mermaid
sequenceDiagram
  participant L as LDS (platform)
  participant A as Every authority that approved the version
  participant PR1 as Pull request 1: amendment
  participant PR2 as Pull request 2: the fix
  L->>PR2: draft the fix (scope --base prints from_hash and to_hash)
  L->>A: agree the fix
  A-->>L: agreed (decision reference)
  L->>PR1: amendments.yml entry, agreed_by lists every approving authority
  PR1->>PR1: merged on its own
  PR2->>PR2: scope --base reads amendments at the base: passes
```

After an amendment the approvals of that version no longer match its hash: they still count, with
a warning, until each authority re-records (R44, [assurance](assurance.md#-when-the-content-no-longer-matches-r44)).

> [!CAUTION]
> Never add an amendment to get a check to pass. An amendment changes what people already rely on,
> and every approving authority must have agreed it.

# Data Points: Architecture and delivery workflow (draft v0.1)

Dec 3, 2026

> [!WARNING]
> **Superseded in part (2026-12-10).** This is a record of the architecture as drafted; its text is
> unchanged. Where it differs from the repository, the repository wins ([README](README.md) lists
> each difference). In particular: "Repository and dbt project layout" (folders by owner, R28; the
> engine in `engine/`, R1); "Definition manifest" (now the [definition reference](../reference/definition.md));
> "Review tiers" (now assurance levels by approving authority, [assurance](../concepts/assurance.md));
> "GitHub governance" (team names and checks, [checks](../checks.md),
> [governance setup](../governance-setup.md)). Current behaviour: [overview](../overview.md).

## Approach at a glance

One dbt project holds every data point definition. Partners add definitions through GitHub PRs, and a small set of platform-owned layers turns them into one presented table per type. The design rests on seven moves.

1. **One repository, one dbt project** (`lds.datapoints`, name to align with the repo convention). Contributing datasets are dbt `source()`s. Definitions `ref()` each other, and constellation points `ref()` the definitions they combine.
2. **The dbt properties YAML is the manifest.** Each definition carries a `meta.dp` block next to its model, validated by a JSON Schema in CI, with dbt model contracts enforcing the columns. There is no separate manifest file to drift.
3. **Platform-owned generation.** The engine (`lds.core.engine`, used as a submodule) generates the registry, the per-type union models and the lineage tables. Generated files are committed and CI fails if they are stale.
4. **Canonical then presented.** Definitions build into canonical per-type tables, stored once. Presented secure views apply the entitlement timeline, the departure closure and the key remap, and are what the shares expose.
5. **Lifecycle stage per definition version** (`uat`, `local`, `certified`, `deprecated`). Only `local` and `certified` versions build into production schemas. This reuses the existing `production_ready` routing to `_uat` schemas.
6. **Two governed gates in GitHub.** Gate 1 is PR review before merge to `main`. Gate 2 is a promotion PR plus an all-partner sign-off on a production deployment.
7. **Partner SQL is untrusted code.** It runs in LDS's Snowflake account, so isolation, an allowlist of file types and a least-privilege role are part of the design (section 8).

## Repository and dbt project layout

```text
lds.datapoints/
├── .github/
│   ├── CODEOWNERS
│   ├── labeler.yml
│   ├── pull_request_template.md
│   ├── ISSUE_TEMPLATE/definition-proposal.yml
│   └── workflows/  pr-checks, uat-build, comparison-report, partner-quorum, release
├── engine/                     # git submodule: lds.core.engine (validator, generators, macros)
├── dbt_project.yml
├── selectors.yml               # pr_sandbox, uat_stream, prod_stream
├── governance/
│   ├── subscribers.yml         # subscriber id, account(s), GitHub team, ICB
│   ├── quorum.yml              # who must approve which kind of change
│   └── subscriptions/<subscriber>.yml   # each subscriber's opt-outs from local definitions
├── sources/                    # olids, commissioning, pds (histories), reference (org mappings)
├── seeds/                      # end reasons, status enums, derivation values
├── macros/                     # platform-owned and locked by CODEOWNERS
├── tests/generic/              # contract, time-order, contesting-group, lineage tests
└── models/
    ├── foundation/             # entitlement timeline, entity map, subscriber map
    ├── definitions/
    │   ├── certified/<domain>/<definition>/   # <definition>.sql, <definition>.yml, unit tests
    │   └── local/<owner>/<definition>/
    ├── canonical/              # GENERATED: one union per type, plus lineage
    └── presented/              # per-type secure views, pmi_current
```

| Layer | Contents | Owner | Materialisation |
| --- | --- | --- | --- |
| `foundation` | Entitlement timeline from the PDS histories and current organisation mappings, entity map, subscriber map | LDS | table |
| `definitions` | Analyst models, each conforming to its type's column contract | Partners (certified: board) | table (full recompute) |
| `canonical` | Generated union of all active definitions per type, and flattened lineage | LDS (generated) | table |
| `presented` | Secure views applying entitlement, departure closure and key remap, plus the current-only PMI | LDS | secure view, shared |

Constellation definitions `ref()` other definitions, never the canonical unions, which avoids cycles. Dynamic tables are not used, in line with the earlier decision on cost and complexity.

## Definition manifest

The manifest is the `meta.dp` block of the definition's dbt properties YAML. dbt enforces the columns with a model contract, and CI validates the `meta.dp` block against a JSON Schema owned by the engine.

```yaml
models:
  - name: qof_diabetes_register
    config:
      contract: {enforced: true}
      group: icb_nel            # owner, from governance/subscribers.yml
      meta:
        dp:
          id: qof.diabetes.register
          type: status
          class: local          # local | certified
          versions:
            - version: 1
              stage: local      # uat | local | certified | deprecated
          # subscriber opt-outs live in governance/subscriptions/<subscriber>.yml
          sources: [olids.observation, olids.concept_map]
          terminology:
            - {system: snomed, refset: QOF_DM_COD, pinned_version: "2026-04"}
          time_columns:
            clinical_date: observation_clinical_date
            recorded_date: observation_recorded_date
          status:
            group: diabetes_register
            contesting_groups: [diabetes_register]
            expiry_days: null
            end_reason_map: {resolved_code: terminating_clinical_event}
          pmi:
            promote: true
            columns: [status_value, presumed_start]
    columns: [...]              # the type contract, enforced by dbt
```

What CI validates:

- The `meta.dp` block conforms to the JSON Schema for its type, and the columns match the type contract.
- Declared `sources` equal the `source()` calls dbt records in `manifest.json`. A definition cannot read a dataset it has not declared.
- Time columns, terminology pins and, for status points, contesting groups and expiry are present where the type requires them.
- Opt-outs live in each subscriber's own file under `governance/subscriptions/`. Every excluded definition id must exist and be local, and a certified definition cannot be excluded.
- Only one version of a definition is active in production, and a version cannot move to `certified` without the certification approvals (section 7).
- The lineage columns are populated, including the evidence sets (each a combination of sources that together evidence the point).

**Convergence definitions.** Convergence is the sixth data point type. A concept evidenced by several sources is built as one component definition per source, plus a convergence definition whose model the engine generates. Analysts write only the per-source models.

```yaml
models:
  - name: qof_diabetes_register
    config:
      meta:
        dp:
          id: qof.diabetes.register
          type: convergence
          converges: status     # type of the components and of the output table
          converge:
            components: [qof.diabetes.gp, qof.diabetes.sus, qof.diabetes.css]
            rule: any_of        # any_of | all_of | min_n (with n)
  - name: qof_diabetes_gp
    config:
      meta:
        dp:
          id: qof.diabetes.gp
          type: status
          role: component
          visibility: visible   # visible (default) | hidden (building block only)
```

- Each component is an ordinary definition of the converged type with `role: component`, its own `sources` and a single evidence set. It is visible by default. Setting `visibility: hidden` builds it and keeps its lineage but does not present it.
- The generated model `ref()`s the components and lands in the table of the `converges` type with `derivation = converged`. Its lineage is one evidence set per component for `any_of`, or one set holding all components for `all_of`.
- CI checks that every component exists and has the type named in `converges`, and that the rule is valid.
- Components may be promoted to the PMI like any other point.
- Convergence is a different type from constellation, which combines different concepts and lands in its own table. Version 1 applies no source-based filtering to converged points.

## Build, environments and presentation

| Target | Where | Data | Purpose |
| --- | --- | --- | --- |
| `dev` | Partner's own Snowflake account | Whatever sample data the partner can reach | Local testing only. Nothing here reaches LDS |
| `pr` | LDS account, schema per PR (`pr_<number>`) | Restricted sample of the sources | Contract, unit-test and build checks on every PR |
| `uat` | LDS account, `_uat` schemas | Full sources | Runs all ICBs' definitions in `uat`, `local` and `certified` stages. No effect on production |
| `prod` | LDS account, production schemas | Full sources | Only `local` and `certified` versions marked active |

**Streams.** `selectors.yml` defines `uat_stream` and `prod_stream` by stage and by the active-version pointer, not by `state:modified`. The UAT stream builds the candidate versions beside the active ones, so the comparison report can diff candidate against active. The production stream runs in the overnight pipeline after the OLIDS and commissioning loads, as a full recompute.

**Build order.** Foundation (entitlement timeline) first, then definitions in dependency order (constellation after the definitions it references), then the generated canonical unions and lineage, then the presented views and PMI.

**Presentation layer.** For each type a secure view reads the canonical table and:

1. finds the caller's subscriber from `CURRENT_ACCOUNT()` through `subscribers.yml`;
2. keeps patients with a relationship to that subscriber's commissioner in the entitlement timeline, and drops local definitions that the subscriber has opted out of in its own `governance/subscriptions/<subscriber>.yml`;
3. sets `effective_end` and `end_reason` to departure of entity where the relationship ended before the point's own end;
4. replaces the core pseudonym with the subscriber-specific key.

PMI columns that come from an opted-out definition are returned as null for that subscriber.

The overlay's performance at realistic volume is the main technical risk and is the first spike (section 9). Research accounts use the same views with their entitlement derived from the ICB or practices they relate to.

## Partner workflow

1. **Propose (optional for local, required for certified).** The author opens a definition-proposal issue from the issue form: type, class, sources, clinical rationale and intended consumers.
2. **Develop.** The author branches as `dp/<owner>/<name>` and scaffolds the definition with the engine CLI. They test in their own account with the `dev` target, using the unit tests and the contract.
3. **Open the PR.** The PR template asks for the definition id, type, class, change kind (new, modified, promotion, deprecation) and the CHANGELOG entry. A labeler sets the review tier from the paths touched.
4. **Automated checks (required).** The PR checks in section 7 run, including a build in a per-PR sandbox schema. For a modified definition, a comparison report of old against new is posted to the PR.
5. **Gate 1: review and merge.** Required reviews depend on the tier (section 7). When approved and green, the PR enters the merge queue and is squash-merged to `main`.
6. **UAT stream.** On merge, the next UAT build runs every ICB's definitions together in `_uat` schemas. A candidate version of an existing definition builds beside the active one, and the comparison report is refreshed on the tracking issue for partners to review.
7. **Promotion PR.** When partners are content, a small PR changes the version's `stage` (or the active-version pointer). It carries the stage-specific approvals. A new local definition may enter at `local` directly, without the UAT stage. A local-to-certified promotion needs no UAT, only the certification approvals.
8. **Gate 2: production sign-off.** The release workflow runs against the `production` environment and cannot proceed until every partner has approved through its own sign-off environment (section 6). The approvals are recorded in the deployment history.
9. **Deploy.** The tagged release is picked up by the overnight production pipeline. The CHANGELOG and registry reflect the new active version.
10. **Retire.** Deprecation is a PR that sets `stage: deprecated`. Its rows stop building after the notice period agreed for the definition.

## GitHub governance

**Teams.** `dp-lds-engineering`, one team per ICB (`dp-icb-<name>`), `dp-certification-board` (one named representative per ICB), `dp-clinical-reviewers`, and `dp-ig`. The mapping from team to subscriber lives in `governance/subscribers.yml`.

**Branch and tag rules.** Use repository or organisation rulesets on `main`, `release/*` and release tags:

- No direct pushes. A PR is required, with code owner review required, stale approvals dismissed on new pushes, approval of the most recent push required, and conversation resolution required.
- Authors cannot approve their own PR.
- Required status checks (section 7), a merge queue so each PR is tested against the latest `main`, and linear history.
- Release tags are protected so only the release workflow can create them.

**CODEOWNERS** assigns review by path, so ownership follows the repo layout:

| Path | Required owner team(s) |
| --- | --- |
| `models/definitions/local/<owner>/**` | `dp-icb-<owner>` and `dp-lds-engineering` |
| `models/definitions/certified/**` | `dp-certification-board` and `dp-lds-engineering` |
| `governance/subscriptions/<subscriber>.yml` | `dp-icb-<subscriber>` only, with the CI checks passing |
| `engine/**`, `macros/**`, `models/foundation/**`, `models/presented/**`, `.github/**`, `governance/*.yml` | `dp-lds-engineering` only |

**Requiring several teams.** A CODEOWNERS entry listing several teams is satisfied by any one of them. Requiring all five ICBs is therefore done with a `partner-quorum` required status check. A workflow reads `governance/quorum.yml`, counts approving reviews by team membership, and passes only when the quorum for that kind of change is met. If your GitHub plan offers required reviewers in rulesets, that can replace it, so verify availability.

**Production sign-off by all partners.** GitHub environment approvals are satisfied by any one listed reviewer, so "all partners" is built by chaining environments. The release workflow has one job per ICB, each targeting its own environment (`signoff-nel`, `signoff-nwl`, and so on) whose only reviewers are that ICB's approvers. The `production` deployment job depends on all of them. Each approval, with who gave it and when, is kept in the deployment history. The `production` environment itself is limited to release tags and holds the production credentials.

**Other features.** Issue forms for proposals, a PR template and labeler for tiering, secret scanning with push protection, and the audit log for evidence of who approved what.

**Where deployment runs.** PR and UAT checks run in GitHub Actions. If production deployment stays in Azure DevOps pipelines, the release workflow triggers the pipeline only after the sign-off jobs pass, and the ADO pipeline can additionally check the release tag.

## Review tiers

| Change | Approvals before merge (gate 1) | Before production (gate 2) |
| --- | --- | --- |
| New local definition | One reviewer from the owner ICB team (not the author), one from `dp-lds-engineering` | None beyond the standard release sign-off |
| Modified local definition | As above, plus the comparison report attached | As above |
| Promotion of local to certified | `partner-quorum`: one approver from each ICB, plus one from `dp-clinical-reviewers`, plus `dp-lds-engineering` | All-partner sign-off at release |
| New or modified certified definition | As for promotion, comparison report mandatory, unit tests mandatory | UAT stream run, then all-partner sign-off at release |
| Deprecation | Owner team and `dp-lds-engineering`. For certified, the quorum | All-partner sign-off at release |
| Engine, macros, contract, foundation, presented layers, workflows | Two from `dp-lds-engineering`. Partners notified by label | UAT stream run, then all-partner sign-off at release |

**Required status checks**

| Check | What it does |
| --- | --- |
| `lint` | SQL and YAML linting |
| `manifest-schema` | Validates `meta.dp` against the JSON Schema |
| `file-allowlist` | Rejects files in definition paths other than `.sql`, `.yml` and unit-test fixtures, and rejects hooks and `run-operation` |
| `dbt-parse-compare` | Checks declared sources against `source()` usage, owner group, exclusions, and one active version |
| `generated-fresh` | Re-runs the generators and fails if committed output differs |
| `pr-build` | Builds and tests the changed definitions and their dependants in a per-PR sandbox schema, including contract and unit tests |
| `comparison-report` | For a modified definition, diffs candidate against active: patients and points added or removed, counts per commissioner, changed dates |
| `lineage-check` | Confirms the lineage columns and evidence sets are populated |
| `partner-quorum` | Passes only when the quorum for this kind of change is met |
| `changelog` | Requires a CHANGELOG entry, as for every PR |

## Security of partner-authored SQL

Partner models run in LDS's Snowflake account against sensitive data, so a PR is effectively untrusted code. The guard rails below are part of the design, not an afterthought.

- **Least-privilege role.** The dbt role used in CI and in builds can read only the declared source schemas and can create objects only in the `dp_*` schemas (and `pr_<number>` for PR sandboxes). It has no grants to share, alter policies or manage users.
- **File allowlist.** Definition paths accept only models, properties YAML and unit-test fixtures. Hooks, `run-operation`, macro overrides, packages and edits to `dbt_project.yml` are rejected by CI and protected by CODEOWNERS.
- **Sandbox data.** PR builds use a restricted sample of the sources, not the full data, and are limited by a dedicated warehouse with a resource monitor.
- **Workflow security.** PR workflows use the `pull_request` event, never `pull_request_target`. Production credentials exist only in the `production` environment, which is restricted to release tags. Partners use branches in the repo with no write access to `main`, not forks, so that CI can reach the sandbox through environment-scoped credentials.
- **Output control.** Only the generated canonical and presented layers are shared. Definition outputs are not directly visible to any subscriber.
- **Evidence.** The audit log and deployment history record who approved what and when.

## Spikes, delivery sequence and open decisions

**Spikes, in order**

1. **Presentation overlay performance.** Benchmark the secure view (entitlement join, departure closure, key remap) against a plain row access policy at realistic volume. This decides whether the overlay is a view, a per-subscriber materialisation, or something else.
2. **End-to-end QOF register.** Build one status definition from `meta.dp` manifest to presented table, including a pinned value set, a contesting group and lineage with evidence sets.
3. **Entitlement timeline.** Build it from the PDS practice and LSOA histories and the current organisation mappings, and check interval counts, merging and run time.
4. **Governance dry run.** Stand up the repo rules, CODEOWNERS, `partner-quorum` check and the chained sign-off environments with test teams, and walk one PR from proposal to a test production deployment.
5. **Lineage size.** Measure record-level lineage storage on the pilot to decide whether Iceberg is needed.

**Delivery sequence.** Spikes 1 to 3 run together first. The engine (validator and generators) and the foundation layer follow, then the first certified QOF definitions with the governance dry run (spike 4) alongside them, then onboarding the first ICB authors.

**Open decisions**

| # | Decision | Proposed default |
| --- | --- | --- |
| 1 | Repository name and fit with the repo-naming convention | `lds.datapoints`, to confirm |
| 2 | Where production deployment runs: GitHub Actions or the existing Azure DevOps pipelines | PR and UAT in GitHub Actions. Production release triggers the ADO pipeline after sign-off |
| 3 | Whether `partner-quorum` is a custom check or uses ruleset required reviewers | Custom check first, as it works on any plan |
| 4 | What sample data partners can use for the `dev` target in their own accounts | A synthetic or heavily restricted sample shared by LDS, to be agreed with IG |
| 5 | Whether certified definitions may be excluded by subscribers | No. Exclusion applies to local definitions only |
| 6 | Notice period before a deprecated definition stops building | Agreed per definition, with a platform default |
| 7 | Who sits on `dp-certification-board` and `dp-clinical-reviewers` | To be agreed with OneLondon and the ICBs |

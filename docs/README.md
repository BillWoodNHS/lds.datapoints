# Documentation

Start with the [overview](overview.md): what the system does, in plain English, with one patient
followed through it. Terms are in the [glossary](glossary.md).

## 👥 By role

| You are | Read, in order |
| --- | --- |
| **A partner analyst** writing phenotypes | [overview](overview.md); [authoring guide](authoring-guide.md); [status resolution](concepts/status-resolution.md) and [convergence](concepts/convergence.md) if you write statuses; [definition reference](reference/definition.md), [status group reference](reference/status-group.md), [value set reference](reference/value-set.md) and [columns](reference/columns.md) to look settings up; [checks](checks.md) for what CI rejects |
| **An approver** (peer review, CDG, OneLondon) | [overview](overview.md); [assurance](concepts/assurance.md); [change control](concepts/change-control.md); [governance reference](reference/governance.md#-authoritiesyml-approving-authorities); the [catalogue](catalogue.md) and each [phenotype page](phenotypes/qof.diabetes.register.md) |
| **A subscriber** (an ICB or provider receiving data) | [overview](overview.md); [presentation](concepts/presentation.md); [lineage](lineage.md); [columns](reference/columns.md); the [catalogue](catalogue.md); [status groups](status-groups.md) |
| **A platform engineer** (LDS) | [overview](overview.md); the root [CLAUDE.md](../CLAUDE.md); [checks](checks.md); [principles](principles.md); [governance setup](governance-setup.md); [governance reference](reference/governance.md); [known gaps](known-gaps.md); [open questions](open-questions.md); [placeholders](placeholders.md) |
| **An agent** | the root [CLAUDE.md](../CLAUDE.md) and the `CLAUDE.md` in the folder you change; then as a platform engineer |

## 📚 All pages

**Concepts** (plain English first, then the technical detail, with worked examples from the seeds):
[status resolution](concepts/status-resolution.md), [convergence](concepts/convergence.md),
[presentation](concepts/presentation.md), [assurance](concepts/assurance.md),
[change control](concepts/change-control.md), [lineage](lineage.md).

**Reference** (every YAML setting and fixed value; `engine/tests/test_docs.py` checks they are all
here): [phenotype definition (`meta.dp`)](reference/definition.md),
[status group](reference/status-group.md), [value set](reference/value-set.md),
[governance files](reference/governance.md), [columns](reference/columns.md).

**Generated** (do not edit; `make generate`): [catalogue](catalogue.md),
[status groups](status-groups.md), [phenotype pages](phenotypes/).

**Running the platform:** [checks](checks.md), [principles](principles.md),
[governance setup](governance-setup.md), [known gaps](known-gaps.md),
[open questions](open-questions.md), [placeholders](placeholders.md),
[OLAF crosswalk](olaf-crosswalk.md), [future opportunities](future-opportunities.md).

**Design records** ([design/](design/README.md)): the briefing and the proposals the repository was
built from. They are records: where they differ from the pages above, the pages above are current.

## 🎨 How these pages are written

**Plain English first**, then the technical detail, then a worked example from the synthetic
patients in `seeds/expected/`. Terms link to the [glossary](glossary.md).

**Emoji in headings** mark the kind of section, so you can scan down a page:

| Emoji | Section |
| --- | --- |
| 🧪 | a worked example from the seeds |
| 🔁 | a process, in order (status resolution, presentation, the build) |
| 🧭 | orientation: how to choose, how to read |
| 🧊 | frozen versions |
| 🔍 | what is checked, or verified |
| 🚦 | lifecycle |
| 📝 | a record to fill in or keep |
| 👉 | where to go next |

Other headings carry an emoji for their subject (🔑 keys, 🔒 security, 🧮 accounting, ...). Setting
names in the reference pages carry none: the name in `code` is what you scan for there.

**Call-outs** use GitHub's five alerts, each for one purpose only:

> [!NOTE]
> Useful context, even for someone skimming: a feature that is off today, a detail of how it runs.

> [!TIP]
> Advice that makes a task easier: what to do first, which table to check.

> [!IMPORTANT]
> Something you need to know to get it right: a rule the design depends on.

> [!WARNING]
> Something that will cause a problem unless acted on: a placeholder, a setting with no effect, a
> superseded document, an unverified behaviour.

> [!CAUTION]
> A risk of harm: security, governance, data protection, or a change that cannot be undone.

`engine/tests/test_docs.py` checks that every alert is one of the five and will render, every Mermaid
diagram names its type and has no `;` (which ends a Mermaid statement), and every link resolves.

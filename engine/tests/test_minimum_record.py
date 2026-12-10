"""OLAF alignment, stage D: the minimum record (docs/design/olaf-alignment.md, section 7).

Every phenotype carries OLAF 1's section 9 minimum record. The fields required grow with its
assurance level (governance/platform.yml `minimum_record`). `definition_authority` names the body
responsible for the definition (defaulting to the owner); its level must match `provenance`.
`citations` record published sources with `fidelity` and `modifications`. Outputs: a catalogue page
per phenotype and `dpengine export-record`.
"""

import json
import shutil
from pathlib import Path

import pytest

from dpengine.assurance import _hasher
from dpengine.cli import main
from dpengine.generate import render_all, render_phenotype_page, render_registry
from dpengine.registry import load_definitions
from dpengine.scope import classify
from dpengine.validate import project_warnings, validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions"
GP = f"{DEFS}/lds/qof/qof_diabetes_gp/qof_diabetes_gp.yml"
SUS = f"{DEFS}/lds/qof/qof_diabetes_sus/qof_diabetes_sus.yml"
AE = f"{DEFS}/lds/urgent_care/urgent_care_ae_attendances_12m/urgent_care_ae_attendances_12m.yml"
NEL = (
    f"{DEFS}/nel/segmentation/nel_segmentation_diabetes_frequent_ae/nel_segmentation_diabetes_frequent_ae.yml"
)


@pytest.fixture()
def project(tmp_path):
    dst = tmp_path / "p"
    shutil.copytree(
        ROOT,
        dst,
        ignore=shutil.ignore_patterns(
            "target", "dbt_packages", ".git", "logs", "*.egg-info", "__pycache__", ".venv"
        ),
    )
    return dst


def _text(project: Path, rel: str) -> str:
    return (project / rel).read_text()


def _edit(project: Path, rel: str, old: str, new: str) -> None:
    path = project / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1))


def _drop(project: Path, rel: str, key: str) -> None:
    """Remove a one-line meta.dp key."""
    path = project / rel
    lines = path.read_text().splitlines(keepends=True)
    kept = [line for line in lines if not line.lstrip().startswith(f"{key}:")]
    assert len(kept) == len(lines) - 1, (rel, key)
    path.write_text("".join(kept))


def errors_with(project: Path, *needles: str) -> list[str]:
    errors = validate_project(project)
    assert any(all(n in e for n in needles) for e in errors), errors
    return errors


def warns_with(project: Path, *needles: str) -> list[str]:
    warnings = project_warnings(project)
    assert any(all(n in w for n in needles) for w in warnings), warnings
    return warnings


# --------------------------------------------------------------------------- the record
def test_the_repository_carries_the_minimum_record():
    assert validate_project(ROOT) == []
    defs, _ = load_definitions(ROOT)
    assert defs and all(d.dp.get("name") and d.dp.get("purpose") for d in defs)


def test_level_1_needs_name_and_purpose(project):
    _drop(project, NEL, "purpose")
    errors_with(project, "nel.segmentation.diabetes_frequent_ae", "purpose")


def test_level_2_needs_more(project):
    """urgent_care.ae_attendances_12m holds an LDS peer review at level 2."""
    _drop(project, AE, "contact_role")
    errors_with(project, "urgent_care.ae_attendances_12m", "level 2", "contact_role")


def test_level_3_needs_more(project):
    """qof.diabetes.gp holds a London CDG approval at level 3."""
    _drop(project, GP, "review_by")
    errors_with(project, "qof.diabetes.gp", "level 3", "review_by")


def test_a_changed_version_keeps_its_level(project):
    """Stage E: an approval keeps counting when the content differs (the freeze stops the change
    reaching main), so the level 3 fields stay required."""
    _drop(project, GP, "review_by")
    sql = project / GP.replace(".yml", ".sql")
    sql.write_text(sql.read_text().replace("where", "where 1 = 1 and", 1))
    errors_with(project, "qof.diabetes.gp", "level 3", "review_by")


def test_required_fields_are_configuration(project):
    _edit(
        project,
        "governance/platform.yml",
        "  2: [intended_users, coverage, contact_role]",
        "  2: [intended_users, coverage, contact_role, citations]",
    )
    errors_with(project, "urgent_care.ae_attendances_12m", "citations")


def test_a_contact_is_a_role_not_an_email(project):
    _edit(project, AE, "contact_role: ", "contact_role: someone@example.org # ")
    errors_with(project, "contact_role", "email")


def test_variant_of_names_a_phenotype(project):
    _edit(project, NEL, "          purpose:", "          variant_of: nel.nothing\n          purpose:")
    errors_with(project, "variant_of", "nel.nothing")


def _set_review_by(project: Path, value: str) -> None:
    path = project / GP
    lines = path.read_text().splitlines()
    path.write_text(
        "\n".join(f"          review_by: {value}" if "review_by:" in x else x for x in lines) + "\n"
    )


def test_dates_may_be_unquoted(project):
    _set_review_by(project, "2030-12-01")
    assert validate_project(project) == []


def test_a_review_date_past_warns(project):
    _set_review_by(project, "'2020-01-01'")
    assert validate_project(project) == []
    warns_with(project, "qof.diabetes.gp", "review")


def test_descriptive_fields_do_not_disturb_an_approval(project):
    def gp_hash():
        hasher = _hasher(project)
        return hasher(next(d for d in load_definitions(project)[0] if d.id == "qof.diabetes.gp"))

    before = gp_hash(), project_warnings(project)
    _edit(project, GP, "          purpose: ", "          purpose: Reworded. ")
    assert (gp_hash(), project_warnings(project)) == before


# --------------------------------------------------------------------------- citations
@pytest.mark.parametrize(
    "old, new, needle",
    [
        ("fidelity: equivalent", "fidelity: faithful", "faithful"),
        ("publisher: nhs_england", "publisher: a_blog", "a_blog"),
    ],
)
def test_citation_values_are_configured(project, old, new, needle):
    _edit(project, GP, old, new)
    errors_with(project, needle)


def test_modifications_are_needed_unless_as_published(project):
    _drop(project, SUS, "modifications")
    errors_with(project, "qof.diabetes.sus", "modifications")
    _edit(project, SUS, "fidelity: adapted", "fidelity: as_published")
    assert not [e for e in validate_project(project) if "modifications" in e]


# --------------------------------------------------------------------------- definition authority
def test_definition_authority_is_an_organisation(project):
    _edit(project, GP, "definition_authority: nhs_england", "definition_authority: nobody")
    errors_with(project, "definition_authority", "nobody")


def test_definition_authority_level_matches_provenance(project):
    """Without it the owner (lds, so london) is responsible, which contradicts national."""
    _drop(project, GP, "definition_authority")
    errors_with(project, "qof.diabetes.gp", "provenance 'national'", "london")


def test_definition_authority_defaults_to_the_owner():
    defs, _ = load_definitions(ROOT)
    nel = next(d for d in defs if d.id == "nel.segmentation.diabetes_frequent_ae")
    assert "definition_authority" not in nel.dp and nel.definition_authority == "nel"


def test_a_national_definition_cites_its_body_unadapted(project):
    """OQ42, OQ43: the QOF phenotypes that add SUS or CSDS evidence adapt the QOF rules, yet are
    national (R25). A warning until Jack answers, not an error."""
    warns_with(project, "qof.diabetes.sus", "national", "adapted")
    assert not [w for w in project_warnings(project) if "qof.diabetes.gp:" in w and "adapted" in w]


# --------------------------------------------------------------------------- outputs
def test_registry_shows_name_and_definition_authority():
    defs, _ = load_definitions(ROOT)
    sql = render_registry(defs)
    assert "as definition_name" in sql and "as definition_authority" in sql
    assert "'nhs_england'" in sql


def test_a_catalogue_page_per_phenotype():
    defs, _ = load_definitions(ROOT)
    gp = next(d for d in defs if d.id == "qof.diabetes.gp")
    page = render_phenotype_page(ROOT, defs, gp)
    assert page.startswith("<!-- GENERATED by dpengine")
    for text in (
        "qof.diabetes.gp",
        "Purpose",
        "nhs_england",
        "equivalent",
        "london_cdg",
        "**Assurance:** level 3",
        "planning_and_analysis",
    ):
        assert text in page, text
    out = render_all(ROOT)
    assert ROOT / "docs/phenotypes/qof.diabetes.gp.md" in out
    assert "(phenotypes/qof.diabetes.gp.md)" in out[ROOT / "docs/catalogue.md"]


def test_a_draft_page_shows_the_level_of_its_definition_body():
    """OLAF reads a draft's provenance as 'draft' (R24); the page must still show the level of the body
    responsible for the definition, which the label promises."""
    defs, _ = load_definitions(ROOT)
    v2 = next(d for d in defs if d.id == "lifestyle.smoking.gp" and d.version == 2)
    page = render_phenotype_page(ROOT, defs, v2)
    assert (
        "| Provenance (OLAF) | draft, while the version is a draft (R24); the body responsible is at level london |"
        in page
    )
    catalogue = render_all(ROOT)[ROOT / "docs/catalogue.md"]
    assert "current approvals" not in catalogue
    assert "recorded approvals" in catalogue


def test_catalogue_pages_are_generated_files():
    assert classify("docs/phenotypes/qof.diabetes.gp.md") == "generated"


def test_export_record(capsys):
    assert main(["export-record", "--project-dir", str(ROOT), "--id", "qof.diabetes.gp"]) == 0
    record = json.loads(capsys.readouterr().out)
    assert record["id"] == "qof.diabetes.gp" and record["version"] == 1
    assert record["olaf"] == {
        "layer": "phenotype",
        "provenance": "national",
        "assurance": [
            {
                "level": 3,
                "use": "planning_and_analysis",
                "scope": "london",
                "authority": "london_cdg",
                "decided_on": "2026-12-01",
                "is_as_approved": record["olaf"]["assurance"][0]["is_as_approved"],
                "is_amended": False,
                "is_established": False,
            }
        ],
    }
    assert record["definition_authority"]["id"] == "nhs_england"
    assert record["definition_authority"]["codes"]
    assert record["licence"]  # the platform default
    assert record["citations"][0]["fidelity"] == "equivalent"
    for key in ("name", "purpose", "owner", "lifecycle", "repository", "review_by"):
        assert key in record, key


def test_export_record_refuses_an_unknown_phenotype(capsys):
    assert main(["export-record", "--project-dir", str(ROOT), "--id", "x.y"]) == 1
    assert "x.y" in capsys.readouterr().out


# --------------------------------------------------------------------------- one rule for "which version"
def test_approve_and_export_pick_the_same_version():
    from dpengine.registry import pick_version

    defs, _ = load_definitions(ROOT)
    nel = "nel.segmentation.diabetes_frequent_ae"
    assert pick_version(defs, nel).version == max(d.version for d in defs if d.id == nel and d.is_released)
    assert pick_version(defs, nel, 1).version == 1
    with pytest.raises(ValueError, match="no version 9"):
        pick_version(defs, nel, 9)
    with pytest.raises(ValueError, match="does not exist"):
        pick_version(defs, "no.such.thing")

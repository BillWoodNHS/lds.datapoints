"""OLAF alignment, stage B: provenance, lifecycle and folders by owner (docs/design/olaf-alignment.md)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from dpengine.cli import main
from dpengine.generate import render_canonical, render_catalogue, render_registry
from dpengine.registry import load_definitions
from dpengine.scaffold import new_definition
from dpengine.scope import check_scope, classify
from dpengine.status_groups import load_status_groups
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions"
NEL_YML = (
    f"{DEFS}/nel/segmentation/nel_segmentation_diabetes_frequent_ae/nel_segmentation_diabetes_frequent_ae.yml"
)
AE_YML = f"{DEFS}/lds/urgent_care/urgent_care_ae_attendances_12m/urgent_care_ae_attendances_12m.yml"
OUTCOME_YML = f"{DEFS}/lds/maternity/maternity_pregnancy_outcome_gp/maternity_pregnancy_outcome_gp.yml"
QOF_GP_YML = f"{DEFS}/lds/qof/qof_diabetes_gp/qof_diabetes_gp.yml"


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


def _edit(project: Path, rel: str, old: str, new: str) -> None:
    path = project / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1))


def _defs(project: Path):
    defs, errors = load_definitions(project)
    assert errors == []
    return defs


# --------------------------------------------------------------------------- layout and keys
def test_folders_follow_the_owner():
    assert (ROOT / DEFS / "lds").is_dir() and (ROOT / DEFS / "nel").is_dir()
    for old in ("models/definitions/certified", "models/definitions/local", "status_groups/certified"):
        assert not (ROOT / old).exists(), old
    assert validate_project(ROOT) == []


def test_qof_and_pds_are_national_the_rest_of_lds_london_and_nel_local():
    by_id = {d.id: d for d in _defs(ROOT) if d.lifecycle != "draft"}
    assert by_id["qof.diabetes.gp"].provenance == "national"
    assert by_id["pds.registered_practice"].provenance == "national"
    assert by_id["demographics.deceased.pds"].provenance == "london"
    assert by_id["lifestyle.smoking"].provenance == "london"
    assert by_id["nel.segmentation.diabetes_frequent_ae"].provenance == "local"
    # latest versions at uat: clinical.body_weight v2 (the stage F1 worked example), and the CKD GP
    # components' v2 (the stage F3 worked examples)
    uat = {
        "qof.diabetes.register_all",
        "qof.diabetes.register_min2",
        "clinical.body_weight",
        "renal.ckd_register.gp",
        "renal.ckd_stage.gp",
    }
    assert {i for i, d in by_id.items() if d.lifecycle == "uat"} == uat
    assert all(d.lifecycle == "released" for i, d in by_id.items() if i not in uat)
    # social.homeless.gp: v2 released, v1 retired (R77)
    homeless = {d.version: d.lifecycle for d in _defs(ROOT) if d.id == "social.homeless.gp"}
    assert homeless == {1: "retired", 2: "released"}


def test_the_old_keys_are_rejected(project):
    _edit(project, NEL_YML, "provenance: local", "class: local")
    errors = validate_project(project)
    assert any("'class'" in e for e in errors), errors
    assert any("'provenance' is a required property" in e for e in errors), errors


def test_old_stage_values_are_rejected(project):
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: certified")
    assert any("lifecycle" in e for e in validate_project(project))


def test_definition_must_sit_in_its_owners_folder(project):
    src = project / DEFS / "nel/segmentation"
    dst = project / DEFS / "lds/segmentation"
    shutil.move(src, dst)
    errors = validate_project(project)
    assert any("nel/segmentation/" in e for e in errors), errors


# --------------------------------------------------------------------------- provenance against owner
def test_an_icb_may_not_hold_london_provenance(project):
    _edit(project, NEL_YML, "provenance: local", "provenance: london")
    errors = validate_project(project)
    assert any("provenance 'london'" in e and "nel" in e for e in errors), errors


def test_an_icb_may_hold_national_provenance(project):
    """An ICB may own the implementation of a nationally prescribed definition, naming the national body."""
    _edit(
        project,
        NEL_YML,
        "provenance: local",
        "provenance: national\n          definition_authority: nhs_england",
    )
    assert validate_project(project) == []


def test_lds_may_not_hold_local_provenance(project):
    _edit(project, QOF_GP_YML, "provenance: national", "provenance: local")
    assert any("provenance 'local'" in e and "lds" in e for e in validate_project(project))


def test_an_icb_may_implement_a_london_definition(project):
    _edit(
        project, NEL_YML, "provenance: local", "provenance: london\n          definition_authority: onelondon"
    )
    assert validate_project(project) == []


def test_provenance_rules_come_from_platform_settings(project):
    """The level each kind of organisation implies is configuration (definition_levels), not code."""
    _edit(project, "governance/platform.yml", "  default: local", "  icb: london\n  default: local")
    _edit(project, NEL_YML, "provenance: local", "provenance: london")
    assert validate_project(project) == []


def test_owners_are_not_restricted_by_provenance_any_more():
    """The definition authority, not the owner, fixes the provenance: provenance_owners is gone."""
    assert "provenance_owners" not in (ROOT / "governance/platform.yml").read_text()


# --------------------------------------------------------------------------- lifecycle
def test_a_draft_phenotype_is_in_no_canonical_union(project):
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: draft")
    assert validate_project(project) == []
    defs = _defs(project)
    for stream in ("prod", "uat"):
        assert "nel_segmentation_diabetes_frequent_ae" not in render_canonical(defs, "constellation", stream)


def test_a_uat_phenotype_is_in_the_uat_union_only(project):
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: uat")
    defs = _defs(project)
    assert "nel_segmentation_diabetes_frequent_ae" in render_canonical(defs, "constellation", "uat")
    assert "nel_segmentation_diabetes_frequent_ae" not in render_canonical(defs, "constellation", "prod")


@pytest.mark.parametrize("reader", ["released", "uat"])
def test_a_built_phenotype_may_not_read_a_draft_input(project, reader):
    _edit(project, AE_YML, "lifecycle: released", "lifecycle: draft")
    _edit(project, NEL_YML, "lifecycle: released", f"lifecycle: {reader}")
    errors = validate_project(project)
    assert any("urgent_care.ae_attendances_12m" in e and reader in e for e in errors), errors


def test_a_draft_phenotype_may_read_a_draft_input(project):
    _edit(project, AE_YML, "lifecycle: released", "lifecycle: draft")
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: draft")
    assert validate_project(project) == []


def test_a_released_point_may_not_be_ended_by_a_draft_point(project):
    _edit(project, OUTCOME_YML, "lifecycle: released", "lifecycle: draft")
    errors = validate_project(project)
    assert any("maternity.pregnancy_outcome.gp" in e and "draft" in e for e in errors), errors


@pytest.mark.parametrize("reader", ["draft", "uat", "released"])
def test_a_retired_phenotype_is_read_by_nothing_still_built(project, reader):
    _edit(project, AE_YML, "lifecycle: released", "lifecycle: retired")
    _edit(project, NEL_YML, "lifecycle: released", f"lifecycle: {reader}")
    assert any("urgent_care.ae_attendances_12m" in e and "retired" in e for e in validate_project(project))


def test_a_retired_phenotype_may_read_a_retired_one(project):
    _edit(project, AE_YML, "lifecycle: released", "lifecycle: retired")
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: retired")
    assert validate_project(project) == []


# --------------------------------------------------------------------------- registry and catalogue
def test_registry_carries_olaf_labels(project):
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: draft")
    sql = render_registry(_defs(project))
    assert "as olaf_layer" in sql and "as provenance" in sql and "as olaf_provenance" in sql
    assert "as lifecycle" in sql and "as is_released" in sql
    assert "as class" not in sql and "as stage" not in sql and "as is_active" not in sql
    nel = next(line for line in sql.splitlines() if "'nel.segmentation" in line)
    # provenance stays local; OLAF's provenance label reads draft while the version is a draft
    assert (
        "'composite_phenotype', 'local', 'draft', 'nel', 'Diabetes with frequent A&E use (NEL segmentation)',"
        in nel
    )


def test_catalogue_shows_provenance_owner_and_lifecycle():
    text = render_catalogue(_defs(ROOT))
    assert "| Id | Version | Type | OLAF layer | Provenance | Owner | Lifecycle | Role |" in text
    assert (
        "| [`qof.diabetes.gp`](phenotypes/qof.diabetes.gp.md) | 1 | status | phenotype | national | lds | released | component |"
        in text
    )


# --------------------------------------------------------------------------- status groups and value sets
def test_status_groups_have_no_class(project):
    groups, errors = load_status_groups(ROOT)
    assert errors == [] and groups
    path = project / "status_groups/lds/lifestyle.smoking/v1.yml"
    path.write_text("class: london\n" + path.read_text())
    _, errors = load_status_groups(project)
    assert any("class" in e for e in errors), errors


def test_value_sets_carry_provenance():
    from dpengine.value_sets import load_value_sets

    sets, errors = load_value_sets(ROOT)
    assert errors == []
    by_id = {s.id: s for s in sets}
    assert by_id["qof.diabetes_dx"].provenance == "national"
    assert by_id["lifestyle.smoking_current"].provenance == "london"


# --------------------------------------------------------------------------- scope
@pytest.mark.parametrize(
    "path, scope",
    [
        ("models/definitions/lds/qof/qof_diabetes_gp/qof_diabetes_gp.sql", "owner:lds"),
        ("seeds/value_sets/lds/qof/vs_qof_diabetes_dx.csv", "owner:lds"),
        ("status_groups/lds/lifestyle.smoking/v1.yml", "owner:lds"),
        ("models/definitions/nel/segmentation/x/x.sql", "owner:nel"),
        ("seeds/value_sets/nel/segmentation/vs_nel_x.csv", "owner:nel"),
        ("status_groups/nel/nel.frailty/v1.yml", "owner:nel"),
        ("governance/subscriptions/nel.yml", "subscription:nel"),
    ],
)
def test_scope_reads_the_owner_from_the_path(path, scope):
    assert classify(path) == scope


def test_scope_keeps_its_rules():
    nel = "models/definitions/nel/segmentation/x/x.sql"
    sel = "models/definitions/sel/segmentation/y/y.sql"
    lds = "models/definitions/lds/qof/z/z.sql"
    assert check_scope([nel, sel])[1]  # two ICBs
    assert check_scope([nel, "engine/dpengine/validate.py"])[1]  # partner with platform
    assert check_scope(["governance/subscriptions/nel.yml", lds])[1]  # opt-out with shared
    assert check_scope([nel, lds])[1] == []  # an adoption by LDS
    assert check_scope(["governance/subscriptions/nel.yml", nel])[1] == []


def test_moving_a_pinned_value_set_is_not_a_change(project, capsys):
    def git(*args):
        subprocess.run(["git", *args], cwd=project, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("checkout", "-q", "-b", "move")
    git("mv", "seeds/value_sets/lds/qof", "seeds/value_sets/lds/qof_moved")
    git("commit", "-qm", "move")
    main(["scope", "--project-dir", str(project), "--base", "main"])
    assert "pinned" not in capsys.readouterr().out


# --------------------------------------------------------------------------- scaffold
def test_scaffold_writes_to_the_owners_folder_as_a_draft(project):
    written = new_definition(project, type_="status", owner="nel", id_="nel.frailty.gp")
    yml = next(p for p in written if p.suffix == ".yml")
    assert yml.relative_to(project).as_posix() == f"{DEFS}/nel/frailty/nel_frailty_gp/nel_frailty_gp.yml"
    text = yml.read_text()
    assert "provenance: local" in text and "lifecycle: draft" in text and "group: org_nel" in text


def test_scaffold_lds_defaults_to_london_and_takes_a_provenance(project):
    written = new_definition(project, type_="measurement", owner="lds", id_="clinical.height")
    assert "provenance: london" in written[0].read_text()
    written = new_definition(project, type_="measurement", owner="lds", id_="qof.bp", provenance="national")
    assert written[0].relative_to(project).as_posix().startswith(f"{DEFS}/lds/qof/")
    assert "provenance: national" in written[0].read_text()

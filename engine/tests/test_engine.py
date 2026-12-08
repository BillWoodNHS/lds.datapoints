"""Engine tests: the example project is clean, generated files are current, and the guard rails bite."""

import shutil
from pathlib import Path

import pytest

from dpengine.generate import check_all
from dpengine.registry import load_definitions
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def project(tmp_path):
    dst = tmp_path / "p"
    shutil.copytree(
        ROOT,
        dst,
        ignore=shutil.ignore_patterns("target", "dbt_packages", ".git", "logs", "*.egg-info", "__pycache__"),
    )
    return dst


def test_example_project_is_valid():
    assert validate_project(ROOT) == []


def test_generated_files_are_current():
    assert check_all(ROOT) == []


def test_six_types_present():
    defs, errors = load_definitions(ROOT)
    assert not errors
    assert {d.type for d in defs} == {
        "status",
        "convergence",
        "measurement",
        "relational",
        "accounting",
        "constellation",
    }


def _edit(path: Path, old: str, new: str):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def _find(project: Path, name: str) -> Path:
    return next(project.rglob(name))


def test_shared_cannot_be_opted_out(project):
    _edit(
        project / "governance/subscriptions/sel.yml",
        "nel.segmentation.diabetes_frequent_ae",
        "qof.diabetes.register",
    )
    assert any("owned by LDS for every subscriber" in e for e in validate_project(project))


def test_wrong_column_order_or_type_is_rejected(project):
    _edit(
        _find(project, "clinical_body_weight.yml"),
        "name: std_value\n        data_type: double",
        "name: std_value\n        data_type: varchar",
    )
    assert validate_project(project)


def test_hidden_only_for_components(project):
    _edit(_find(project, "qof_diabetes_register.yml"), "visibility: visible", "visibility: hidden")
    assert any("hidden" in e for e in validate_project(project))


def test_local_definition_needs_owner_group_and_path(project):
    _edit(_find(project, "nel_segmentation_diabetes_frequent_ae.yml"), "owner: nel", "owner: sel")
    assert validate_project(project)


def test_convergence_component_must_exist(project):
    _edit(_find(project, "qof_diabetes_register.yml"), "qof.diabetes.css]", "qof.diabetes.nope]")
    assert validate_project(project)


def test_two_released_versions_rejected(project):
    _edit(
        _find(project, "qof_diabetes_register_min2.yml"),
        "id: qof.diabetes.register_min2",
        "id: qof.diabetes.register",
    )
    _edit(_find(project, "qof_diabetes_register_min2.yml"), "lifecycle: uat", "lifecycle: released")
    assert validate_project(project)


def test_stale_generated_output_detected(project):
    (project / "models/generated/dp_registry.sql").write_text("select 1\n")
    assert check_all(project)

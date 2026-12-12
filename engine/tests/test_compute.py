"""Warehouse size classes (docs/design/accounting-at-scale.md): a definition may declare
`meta.dp.compute`, one of xs, s, m, l, xl and 2xl. The platform maps each class to a warehouse
(environment configuration, never a definition) and switches to it for the definition's model and
the models the engine generates from it. The class is how it is run, not what it computes: it is
outside the approval hash, so it may change on a frozen version.
"""

import shutil
from pathlib import Path

import pytest
import yaml

from dpengine.assurance import _hasher
from dpengine.generate import render_accounting_periods, render_all
from dpengine.registry import ACCOUNTING_DIR, STATUS_DIR, load_definitions
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
AE = "models/definitions/lds/urgent_care/urgent_care_ae_attendances_12m/urgent_care_ae_attendances_12m.yml"
WEIGHT = "models/definitions/lds/clinical/clinical_body_weight/clinical_body_weight.yml"
CLASSES = ["xs", "s", "m", "l", "xl", "2xl"]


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


def _edit_dp(project: Path, rel: str, change) -> None:
    path = project / rel
    doc = yaml.safe_load(path.read_text())
    change(doc["models"][0]["config"]["meta"]["dp"])
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


def _by_id(root: Path, id_: str):
    defs, errors = load_definitions(root)
    assert errors == []
    return defs, next(d for d in defs if d.id == id_)


@pytest.mark.parametrize("cls", CLASSES)
def test_each_size_class_is_accepted(project, cls):
    _edit_dp(project, WEIGHT, lambda dp: dp.update(compute=cls))
    assert validate_project(project) == []


@pytest.mark.parametrize("cls", ["xxl", "3xl", "large", "L", 2])
def test_any_other_class_is_refused(project, cls):
    _edit_dp(project, WEIGHT, lambda dp: dp.update(compute=cls))
    assert any("compute" in e for e in validate_project(project))


def test_a_definition_still_cannot_name_a_warehouse(project):
    path = project / WEIGHT
    doc = yaml.safe_load(path.read_text())
    doc["models"][0]["config"]["snowflake_warehouse"] = "ANY_WH"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert any("snowflake_warehouse" in e for e in validate_project(project))


def test_the_class_is_outside_the_approval_hash(project):
    defs, d = _by_id(project, "clinical.body_weight")
    before = _hasher(project, defs)(d)
    _edit_dp(project, WEIGHT, lambda dp: dp.update(compute="2xl"))
    defs, d = _by_id(project, "clinical.body_weight")
    assert _hasher(project, defs)(d) == before


def test_the_worked_example_declares_a_class():
    _, ae = _by_id(ROOT, "urgent_care.ae_attendances_12m")
    assert ae.compute == "s"


def test_generated_periods_carry_the_class():
    _, ae = _by_id(ROOT, "urgent_care.ae_attendances_12m")
    assert "{{ config(meta={'dp_compute': 's'}) }}" in render_accounting_periods(ae)


def test_generated_models_without_a_class_carry_none(project):
    _edit_dp(project, AE, lambda dp: dp.pop("compute", None))
    _, ae = _by_id(project, "urgent_care.ae_attendances_12m")
    assert "dp_compute" not in render_accounting_periods(ae)


def test_every_generated_model_of_a_definition_carries_its_class(project):
    """Status assertions (steps and periods), a convergence's own SQL, accounting periods."""
    stage = "models/definitions/lds/renal/renal_ckd_stage_gp/renal_ckd_stage_gp_v2.yml"
    register = "models/definitions/lds/renal/renal_ckd_register/renal_ckd_register.yml"
    _edit_dp(project, stage, lambda dp: dp.update(compute="l"))
    _edit_dp(project, register, lambda dp: dp.update(compute="xl"))
    out = render_all(project)
    defs, _ = load_definitions(project)
    stage_d = next(d for d in defs if d.id == "renal.ckd_stage.gp" and d.version == 2)
    register_d = next(d for d in defs if d.id == "renal.ckd_register")
    status = project / STATUS_DIR
    expected = {
        status / f"{stage_d.steps_model}.sql": "l",
        status / f"{stage_d.output_model}.sql": "l",
        register_d.generated_sql_path(project): "xl",
        project / ACCOUNTING_DIR / "urgent_care_ae_attendances_12m__periods.sql": "s",
    }
    for path, cls in expected.items():
        assert f"{{{{ config(meta={{'dp_compute': '{cls}'}}) }}}}" in out[path], path


def test_the_project_switches_warehouse_for_definitions_and_generated_models():
    project = yaml.safe_load((ROOT / "dbt_project.yml").read_text())
    models = project["models"]["lds_datapoints"]
    for folder in ("definitions", "generated"):
        assert models[folder]["+pre-hook"] == "{{ dp_use_compute() }}", folder
        assert models[folder]["+post-hook"] == "{{ dp_restore_compute() }}", folder

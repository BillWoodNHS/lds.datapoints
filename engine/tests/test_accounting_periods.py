"""Stage F4: accounting as periods (docs/design/accounting-periods.md, R53 to R56).

An accounting phenotype emits events (`event_at`, `event_amount`) and declares its window and tally;
the engine builds the periods over which the answer is exactly N: from `valid_from` up to, not
including, `valid_to`. No row means zero.
"""

import shutil
from pathlib import Path

import pytest
import yaml

from dpengine import contracts
from dpengine.generate import render_accounting_periods, render_all, render_canonical
from dpengine.registry import input_pins, load_definitions
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
AE = "models/definitions/lds/urgent_care/urgent_care_ae_attendances_12m/urgent_care_ae_attendances_12m.yml"
WEIGHT = "models/definitions/lds/clinical/clinical_body_weight/clinical_body_weight.yml"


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


def _defs(root: Path = ROOT):
    defs, errors = load_definitions(root)
    assert errors == []
    return defs


def _ae(defs):
    return next(d for d in defs if d.id == "urgent_care.ae_attendances_12m")


def _edit_dp(project: Path, rel: str, change) -> None:
    path = project / rel
    doc = yaml.safe_load(path.read_text())
    change(doc["models"][0]["config"]["meta"]["dp"])
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


def _errs(project: Path) -> str:
    return "\n".join(validate_project(project))


# --------------------------------------------------------------------------- contracts
def test_the_canonical_accounting_contract_holds_periods():
    names = [c["name"] for c in contracts.payload("accounting")]
    assert names == [
        "measure",
        "window_length",
        "window_unit",
        "valid_from",
        "valid_to",
        "tally_value",
        "tally_unit",
    ]
    types = {c["name"]: c["data_type"] for c in contracts.payload("accounting")}
    assert types["valid_from"] == types["valid_to"] == "timestamp"  # windows may be minutes (R56)
    assert contracts.visibility_bound("accounting") == "cast(valid_from as date)"


def test_an_accounting_definition_emits_events():
    cols = contracts.definition_columns("accounting")
    assert [c["name"] for c in cols] == [c["name"] for c in contracts.envelope()] + [
        "event_at",
        "event_amount",
    ]
    assert contracts.definition_columns("status") == contracts.contract_columns("status")


# --------------------------------------------------------------------------- the worked example
def test_the_worked_example_declares_its_window():
    ae = _ae(_defs())
    assert ae.accounting == {
        "measure": "ae_attendances_12m",
        "window": {"length": 12, "unit": "month"},
        "tally": "count",
        "tally_unit": "attendances",
    }
    assert ae.output_model == "urgent_care_ae_attendances_12m__periods"
    assert validate_project(ROOT) == []


# --------------------------------------------------------------------------- validation
def test_an_accounting_phenotype_declares_its_window(project):
    _edit_dp(project, AE, lambda dp: dp.pop("accounting"))
    assert "an accounting phenotype declares meta.dp.accounting" in _errs(project)


@pytest.mark.parametrize("unit", ["minute", "hour", "day", "week", "month", "year"])
def test_a_window_may_be_any_unit(project, unit):
    _edit_dp(project, AE, lambda dp: dp["accounting"]["window"].update(unit=unit, length=4))
    assert "accounting" not in _errs(project)


def test_a_window_unit_is_one_of_the_six(project):
    _edit_dp(project, AE, lambda dp: dp["accounting"]["window"].update(unit="fortnight"))
    assert "accounting.window.unit" in _errs(project)


def test_a_window_is_at_least_one_unit_long(project):
    _edit_dp(project, AE, lambda dp: dp["accounting"]["window"].update(length=0))
    assert "accounting.window.length" in _errs(project)


def test_only_accounting_declares_a_window(project):
    block = {"measure": "x", "window": {"length": 1, "unit": "day"}, "tally": "count", "tally_unit": "x"}
    _edit_dp(project, WEIGHT, lambda dp: dp.update(accounting=block))
    assert "meta.dp.accounting is only for accounting phenotypes" in _errs(project)


# --------------------------------------------------------------------------- generation
def test_the_engine_builds_the_periods():
    sql = render_accounting_periods(_ae(_defs()))
    assert "{{ dp_accounting_periods(" in sql
    assert "events_model='urgent_care_ae_attendances_12m'" in sql
    assert "measure='ae_attendances_12m'" in sql
    assert "window_length=12" in sql and "window_unit='month'" in sql
    assert "tally='count'" in sql and "tally_unit='attendances'" in sql


def test_the_periods_model_is_generated_and_canonical_reads_it():
    out = render_all(ROOT)
    assert ROOT / "models/generated/accounting/urgent_care_ae_attendances_12m__periods.sql" in out
    assert "ref('urgent_care_ae_attendances_12m__periods')" in render_canonical(_defs(), "accounting", "prod")


def test_a_constellation_reading_the_periods_pins_the_version():
    defs = _defs()
    nel = next(d for d in defs if d.id == "nel.segmentation.diabetes_frequent_ae")
    assert input_pins(nel, defs)["urgent_care.ae_attendances_12m"] == 1


def test_the_manifest_check_knows_a_constellation_reads_the_periods(tmp_path):
    # dbt's manifest names the periods model; it is the accounting phenotype's output
    import json

    from dpengine.validate import _check_manifest

    defs = _defs()
    nodes = {
        f"model.p.{d.name}": {"resource_type": "model", "name": d.name, "depends_on": {"nodes": []}}
        for d in defs
        if d.type != "convergence"
    }
    nodes["model.p.urgent_care_ae_attendances_12m__periods"] = {
        "resource_type": "model",
        "name": "urgent_care_ae_attendances_12m__periods",
        "depends_on": {"nodes": []},
    }
    nodes["model.p.qof_diabetes_register"] = {
        "resource_type": "model",
        "name": "qof_diabetes_register",
        "depends_on": {"nodes": []},
    }
    nel = "model.p.nel_segmentation_diabetes_frequent_ae"
    nodes[nel]["depends_on"]["nodes"] = [
        "model.p.qof_diabetes_register",
        "model.p.urgent_care_ae_attendances_12m__periods",
    ]
    for d in defs:
        key = f"model.p.{d.name}"
        if key in nodes:
            nodes[key]["depends_on"]["nodes"] += [f"source.p.{s}" for s in d.dp.get("sources", [])]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"nodes": nodes}))
    assert not [e for e in _check_manifest(defs, manifest) if "nel_segmentation" in e]

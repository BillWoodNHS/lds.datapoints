"""Stage F3: attributes on status periods, and a period's derivation from its starting assertion
(docs/design/phenotype-views.md section 4, R47, R52).

Every status attribute declares `take`: `start` (the assertion that started the period) or `end`
(the assertion that ended it; null when the engine ended it, or the period is open). A subscriber
whose view closes the period at departure sees `end` attributes as null, and any date or timestamp
attribute later than its closure date as null.
"""

import shutil
from pathlib import Path

import pytest
import yaml

from dpengine import record
from dpengine.generate import (
    render_all,
    render_attribute_rules,
    render_attribute_tests,
    render_periods,
    render_phenotype_views,
)
from dpengine.registry import load_definitions
from dpengine.status_groups import load_status_groups
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
GP_V2 = "models/definitions/lds/renal/renal_ckd_register_gp/renal_ckd_register_gp_v2.yml"
SMOKING_GP = (
    "models/definitions/lds/lifestyle/lifestyle_smoking_gp/lifestyle_smoking_gp_v2.yml"  # the latest version
)
WEIGHT = "models/definitions/lds/clinical/clinical_body_weight/clinical_body_weight.yml"
ATTRS = [
    ("ckd_stage", "varchar", "start"),
    ("recorded_on", "date", "start"),
    ("resolution_code", "varchar", "end"),
]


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


def _v2(defs):
    return next(d for d in defs if d.id == "renal.ckd_register.gp" and d.version == 2)


def _edit_attributes(project: Path, rel: str, attributes: list[dict]) -> None:
    path = project / rel
    doc = yaml.safe_load(path.read_text())
    model = doc["models"][0]
    model["config"]["meta"]["dp"]["attributes"] = attributes
    names = {a["name"] for a in attributes}
    model["columns"] = [c for c in model["columns"] if c["name"] not in names]
    model["columns"] += [{"name": a["name"], "data_type": a["data_type"]} for a in attributes]
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


def _errs(project: Path) -> str:
    return "\n".join(validate_project(project))


# --------------------------------------------------------------------------- the worked example
def test_the_worked_example_declares_start_and_end_attributes():
    v2 = _v2(_defs())
    assert v2.lifecycle == "uat"
    assert [(a["name"], a["data_type"], a["take"]) for a in v2.attributes] == ATTRS
    assert validate_project(ROOT) == []


# --------------------------------------------------------------------------- validation
def test_a_status_attribute_declares_take(project):
    _edit_attributes(project, SMOKING_GP, [{"name": "is_vaping", "data_type": "boolean", "description": "x"}])
    assert "status attribute 'is_vaping' must declare take: start or end" in _errs(project)


def test_take_is_start_or_end(project):
    attr = {"name": "is_vaping", "data_type": "boolean", "description": "x", "take": "latest"}
    _edit_attributes(project, SMOKING_GP, [attr])
    assert "attributes.0.take" in _errs(project)  # schema: latest is a future opportunity


def test_take_is_only_for_status(project):
    attr = {"name": "is_x", "data_type": "boolean", "description": "x", "take": "start"}
    _edit_attributes(project, WEIGHT, [attr])
    assert "attribute 'is_x': take is only for status phenotypes" in _errs(project)


def test_a_status_attribute_validates(project):
    attr = {"name": "is_vaping", "data_type": "boolean", "description": "x", "take": "start"}
    _edit_attributes(project, SMOKING_GP, [attr])
    assert "is_vaping" not in _errs(project)


def test_a_later_version_may_not_change_take(project):
    v3 = project / GP_V2.replace("_v2", "_v3")
    v3.write_text(
        (project / GP_V2)
        .read_text()
        .replace("renal_ckd_register_gp_v2", "renal_ckd_register_gp_v3")
        .replace("version: 2", "version: 3")
    )
    v3.with_suffix(".sql").write_text(
        (project / GP_V2)
        .with_suffix(".sql")
        .read_text()
        .replace("2 as definition_version", "3 as definition_version")
    )
    doc = yaml.safe_load(v3.read_text())
    attrs = doc["models"][0]["config"]["meta"]["dp"]["attributes"]
    attrs[2]["take"] = "start"
    v3.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert "renal.ckd_register.gp v3: changes take of attribute 'resolution_code' of v2" in _errs(project)


# --------------------------------------------------------------------------- generation
def test_periods_take_derivation_and_attributes_from_the_assertions():
    defs = _defs()
    groups, _ = load_status_groups(ROOT)
    sql = render_periods(_v2(defs), groups)
    assert "derivation='from_start'" in sql
    assert "inputs=[{'id': 'renal.ckd_register.gp', 'model': 'renal_ckd_register_gp_v2'}]" in sql
    assert "attributes=[['ckd_stage', 'varchar', 'start'], ['recorded_on', 'date', 'start'], " in sql
    assert "['resolution_code', 'varchar', 'end']]" in sql
    assert "terminal_values=['resolved']" in sql


def test_a_pooled_convergence_stays_converged():
    defs = _defs()
    groups, _ = load_status_groups(ROOT)
    pooled = next(d for d in defs if d.id == "renal.ckd_register")
    assert "derivation='converged'" in render_periods(pooled, groups)


def test_presentation_knows_each_status_attributes_take():
    rules = render_attribute_rules(_defs())
    assert "'renal.ckd_register.gp'" in rules
    assert "['resolution_code', 'varchar', 'end']" in rules
    views = render_phenotype_views(_defs())
    sql = views["models/phenotypes/uat/dp_renal_ckd_register_gp_uat.sql"]
    assert "dp_present('status', 'uat'" in sql
    assert "['resolution_code', 'varchar', 'end']" in sql
    assert "models/phenotypes/prod/dp_renal_ckd_register_gp.sql" not in views  # v1 has none (R58)


def test_status_permitted_values_get_a_generated_test():
    tests = render_attribute_tests(_defs())
    sql = tests["test_renal_ckd_register_gp_v2__attribute_values.sql"]
    assert "from {{ ref('renal_ckd_register_gp_v2') }}" in sql
    assert "ckd_stage not in ('3a', '3b', '4', '5')" in sql


def test_the_rules_macro_is_generated():
    assert ROOT / "macros/generated/dp_attribute_rules.sql" in render_all(ROOT)


def test_the_record_shows_take():
    defs = _defs()
    page = record.render_page(ROOT, defs, _v2(defs))
    assert "| Attribute | Type | Take | Meaning | Values |" in page
    assert "| `resolution_code` | varchar | end |" in page


def test_take_is_approved_logic():
    # changing take changes what a column means, so it changes the approval hash
    from dpengine.assurance import _settings

    dp = _v2(_defs()).dp
    flipped = {**dp, "attributes": [{**a, "take": "start"} for a in dp["attributes"]]}
    assert _settings(dp) != _settings(flipped)


def test_generate_reports_a_missing_take(project):
    # generate does not validate first: it must say what is wrong, not crash with a KeyError
    from dpengine.generate import write_all

    _edit_attributes(project, GP_V2, [{"name": "ckd_stage", "data_type": "varchar", "description": "x"}])
    with pytest.raises(
        ValueError, match="renal.ckd_register.gp v2: status attribute 'ckd_stage' must declare take"
    ):
        write_all(project)


def test_one_record_gives_one_assertion_per_value():
    # a period takes its start attributes and derivation from one assertion: two assertions from one
    # record (same lineage, date and value) that differ would be settled by string order, so a
    # generated test fails them
    from dpengine.generate import render_assertion_tests

    tests = render_assertion_tests(_defs())
    sql = tests["test_renal_ckd_register_gp_v2__one_assertion_per_record.sql"]
    assert "from {{ ref('renal_ckd_register_gp_v2') }}" in sql
    assert "derivation, ckd_stage, recorded_on, resolution_code" in sql
    assert "having count(*) > 1" in sql
    assert "test_lifestyle_smoking_gp__one_assertion_per_record.sql" in tests  # derivation alone
    assert not any("diabetes_register" in name for name in tests)  # convergences: no assertions


def test_the_terminal_lookup_reads_what_the_steps_ignored():
    # the ending assertion is one the steps accepted: the lookup reads their ignored rows rather than
    # repeating a platform rule by hand
    sql = (ROOT / "macros/dp_resolve_status.sql").read_text()
    lookup = sql[sql.index("a terminal value ends the period") :]
    assert "i.action = 'ignore'" in lookup
    assert "lds_first_seen" not in lookup[: lookup.index("as y")]

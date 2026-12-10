"""Stage F1: declared attributes (docs/design/phenotype-views.md, R45, R46, R48).

A phenotype emits its type's contract columns, then only the attributes it declares in
`meta.dp.attributes`. The engine packs them into one `attributes` column in canonical (VARIANT on
Snowflake, JSON on DuckDB); within an id, attributes are only ever added.
"""

import shutil
from pathlib import Path

import pytest
import yaml

from dpengine import record
from dpengine.generate import render_all, render_attribute_tests, render_canonical
from dpengine.registry import load_definitions
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
WEIGHT = "models/definitions/lds/clinical/clinical_body_weight/clinical_body_weight.yml"
WEIGHT_V2 = "models/definitions/lds/clinical/clinical_body_weight/clinical_body_weight_v2.yml"
SMOKING_GP = "models/definitions/lds/lifestyle/lifestyle_smoking_gp/lifestyle_smoking_gp.yml"
CONVERTED = {
    "name": "is_converted_from_imperial",
    "data_type": "boolean",
    "description": "True when the weight was recorded in pounds and converted to kilograms.",
}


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


def _edit(project: Path, rel: str, attributes: list[dict], columns: list[dict] | None = None) -> None:
    """Set a model's attributes, and append matching columns unless `columns` is given."""
    path = project / rel
    doc = yaml.safe_load(path.read_text())
    model = doc["models"][0]
    model["config"]["meta"]["dp"]["attributes"] = attributes
    if columns is None:
        columns = [{"name": a["name"], "data_type": a["data_type"]} for a in attributes]
    model["columns"] = [c for c in model["columns"] if c["name"] not in {a["name"] for a in attributes}]
    model["columns"] += columns
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


def _errors(project: Path) -> str:
    return "\n".join(validate_project(project))


# --------------------------------------------------------------------------- the worked example
def test_the_worked_example_declares_an_attribute_and_validates():
    defs, _ = load_definitions(ROOT)
    v2 = next(d for d in defs if d.id == "clinical.body_weight" and d.version == 2)
    assert v2.lifecycle == "uat"
    assert [a["name"] for a in v2.attributes] == ["is_converted_from_imperial"]
    assert validate_project(ROOT) == []


# --------------------------------------------------------------------------- validation
def test_an_attribute_must_follow_the_contract_columns(project):
    _edit(project, WEIGHT, [CONVERTED], columns=[])
    assert "columns do not match the 'measurement' contract and its attributes" in _errors(project)


def test_an_attribute_column_must_have_its_declared_type(project):
    _edit(project, WEIGHT, [CONVERTED], columns=[{"name": CONVERTED["name"], "data_type": "varchar"}])
    assert "column 'is_converted_from_imperial' type 'varchar' != declared 'boolean'" in _errors(project)


def test_attribute_data_types_are_the_portable_ones(project):
    _edit(project, WEIGHT, [{**CONVERTED, "data_type": "variant"}])
    assert "attributes.0.data_type" in _errors(project)


@pytest.mark.parametrize(
    ("attr", "message"),
    [
        ({"name": "std_value", "data_type": "double", "description": "x"}, "clashes with a column"),
        ({"name": "attributes", "data_type": "varchar", "description": "x"}, "clashes with a column"),
        (
            {"name": "converted", "data_type": "boolean", "description": "x"},
            "must start with 'is_' or 'has_'",
        ),
        ({"name": "clinician_name", "data_type": "varchar", "description": "x"}, "free text"),
        ({"name": "weighing_notes", "data_type": "varchar", "description": "x"}, "free text"),
        (
            {"name": "is_x", "data_type": "boolean", "description": "x", "values": {"a": "b"}},
            "`values` only for varchar",
        ),
    ],
)
def test_attribute_rules(project, attr, message):
    _edit(project, WEIGHT, [attr])
    assert message in _errors(project)


def test_attribute_names_are_unique(project):
    _edit(project, WEIGHT, [CONVERTED, CONVERTED])
    assert "attribute 'is_converted_from_imperial' is declared twice" in _errors(project)


def test_status_attributes_wait_for_stage_f3(project):
    _edit(project, SMOKING_GP, [{"name": "is_vaping", "data_type": "boolean", "description": "x"}])
    assert "attributes on status phenotypes arrive in stage F3" in _errors(project)


def test_within_an_id_attributes_are_only_added(project):
    # v2 declares one; a v3 that drops it is an error, as is one that retypes it
    path = project / WEIGHT_V2
    v3 = project / WEIGHT_V2.replace("_v2", "_v3")
    v3.write_text(
        path.read_text()
        .replace("clinical_body_weight_v2", "clinical_body_weight_v3")
        .replace("version: 2", "version: 3")
    )
    (project / str(WEIGHT_V2).replace("_v2.yml", "_v3.sql")).write_text(
        (project / str(WEIGHT_V2).replace(".yml", ".sql"))
        .read_text()
        .replace("2 as definition_version", "3 as definition_version")
    )
    _edit(project, str(v3.relative_to(project)), [])
    assert "clinical.body_weight v3: drops attribute 'is_converted_from_imperial' of v2" in _errors(project)
    _edit(project, str(v3.relative_to(project)), [{**CONVERTED, "data_type": "varchar"}])
    assert "clinical.body_weight v3: retypes attribute 'is_converted_from_imperial'" in _errors(project)


# --------------------------------------------------------------------------- generation
def test_canonical_packs_attributes_and_is_sorted():
    defs, _ = load_definitions(ROOT)
    sql = render_canonical(defs, "measurement", "uat")
    assert '{{ dp_pack_attributes(["is_converted_from_imperial"]) }} as attributes' in sql
    assert "cast(null as {{ dp_attributes_type() }}) as attributes" in sql  # v1 has none
    assert sql.rstrip().endswith("order by data_point_id, entity_key")
    empty = render_canonical(defs, "relational", "uat")
    assert "as attributes" in empty


def test_a_values_list_gets_a_generated_test(project):
    _edit(
        project,
        WEIGHT,
        [
            {
                "name": "scale_kind",
                "data_type": "varchar",
                "description": "x",
                "values": {"clinic": "a", "home": "b"},
            }
        ],
    )
    defs, _ = load_definitions(project)
    tests = render_attribute_tests(defs)
    sql = tests["test_clinical_body_weight__attribute_values.sql"]
    assert "from {{ ref('clinical_body_weight') }}" in sql
    assert "scale_kind not in ('clinic', 'home')" in sql
    assert (
        render_all(project)[project / "tests/generated" / "test_clinical_body_weight__attribute_values.sql"]
        == sql
    )


def test_the_record_lists_attributes():
    defs, _ = load_definitions(ROOT)
    v2 = next(d for d in defs if d.id == "clinical.body_weight" and d.version == 2)
    rec = record.export_record(ROOT, defs, v2, commit=False)
    assert rec["attributes"] == [CONVERTED]
    page = record.render_page(ROOT, defs, v2)
    assert "| `is_converted_from_imperial` | boolean |" in page

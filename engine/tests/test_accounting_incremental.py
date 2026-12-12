"""The optional incremental hook for accounting (docs/design/accounting-at-scale.md).

An accounting definition may declare `accounting.incremental: true` and read only the source rows
loaded since the last build: `where loaded_at >= {{ dp_since() }}`. The engine then keeps every event
in a store it generates (`<model>__events`, incremental) and rebuilds the periods (`__periods`,
incremental) only for patients with new events, or whose periods change because the as-of date moved.
The worked example is urgent_care.ae_attendances_12m v2 (draft): the same periods as v1, which is
built in full (tests/test_accounting_incremental_agrees.sql, scripts/check-incremental.sh).
"""

import shutil
from pathlib import Path

import pytest
import yaml

from dpengine.generate import (
    render_accounting_events,
    render_accounting_periods,
    render_accounting_periods_build,
    render_all,
)
from dpengine.guards import check_sql_text
from dpengine.registry import ACCOUNTING_DIR, load_definitions
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
AE_DIR = "models/definitions/lds/urgent_care/urgent_care_ae_attendances_12m"
V1 = f"{AE_DIR}/urgent_care_ae_attendances_12m.yml"
V2 = f"{AE_DIR}/urgent_care_ae_attendances_12m_v2.yml"
V2_SQL = f"{AE_DIR}/urgent_care_ae_attendances_12m_v2.sql"
WEIGHT_SQL = "models/definitions/lds/clinical/clinical_body_weight/clinical_body_weight.sql"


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


def _v(root: Path, version: int):
    defs, errors = load_definitions(root)
    assert errors == []
    return next(d for d in defs if d.id == "urgent_care.ae_attendances_12m" and d.version == version)


# --------------------------------------------------------------------------- the worked example
def test_the_worked_example_is_an_incremental_draft_of_the_same_measure():
    v1, v2 = _v(ROOT, 1), _v(ROOT, 2)
    assert v2.lifecycle == "draft"
    assert v2.incremental and not v1.incremental
    assert v2.accounting | {"incremental": False} == v1.accounting | {"incremental": False}
    assert "where loaded_at >= {{ dp_since() }}" in (ROOT / V2_SQL).read_text()
    assert validate_project(ROOT) == []


def test_the_hook_passes_the_guards():
    assert check_sql_text("x.sql", (ROOT / V2_SQL).read_text()) == []


# --------------------------------------------------------------------------- validation
def test_incremental_needs_the_hook(project):
    sql = project / V2_SQL
    sql.write_text(sql.read_text().replace("where loaded_at >= {{ dp_since() }}", ""))
    assert any("dp_since()" in e and "incremental" in e for e in validate_project(project))


def test_the_hook_needs_incremental(project):
    _edit_dp(project, V2, lambda dp: dp["accounting"].pop("incremental"))
    assert any("dp_since()" in e and "incremental" in e for e in validate_project(project))


def test_the_hook_is_only_for_accounting(project):
    sql = project / WEIGHT_SQL
    text = sql.read_text().rstrip()
    sql.write_text(text + "\n  and loaded_at >= {{ dp_since() }}\n")
    assert any("dp_since()" in e and "accounting" in e for e in validate_project(project))


@pytest.mark.parametrize("hook", ["{{ dp_since () }}", "{{- dp_since() -}}", "{{ dp_since() | trim }}"])
def test_any_spelling_of_the_hook_counts(project, hook):
    sql = project / V2_SQL
    sql.write_text(sql.read_text().replace("{{ dp_since() }}", hook))
    assert validate_project(project) == []


def test_an_incremental_definition_emits_one_row_per_record(project):
    """A roll-up row read incrementally holds only the day's new records and would replace the day in
    the store (keyed on data_point_key): incremental definitions may not group."""
    sql = project / V2_SQL
    text = sql.read_text().replace(
        "where loaded_at >= {{ dp_since() }}", "where loaded_at >= {{ dp_since() }}\ngroup by 1, 2"
    )
    sql.write_text(text)
    assert any("group by" in e and "incremental" in e for e in validate_project(project))


@pytest.mark.parametrize(
    "roll_up",
    [
        "select distinct",
        "qualify row_number() over (partition by patient_id order by id) = 1",
        "having count(*) > 0",
    ],
)
def test_no_other_form_of_roll_up_either(project, roll_up):
    sql = project / V2_SQL
    text = sql.read_text()
    if roll_up.startswith("select distinct"):
        text = text.replace("select\n", "select distinct\n", 1)
    else:
        text = text.replace(
            "where loaded_at >= {{ dp_since() }}", "where loaded_at >= {{ dp_since() }}\n" + roll_up
        )
    sql.write_text(text)
    assert any("one row per source record" in e for e in validate_project(project))


def test_group_by_in_a_string_is_not_a_roll_up(project):
    sql = project / V2_SQL
    text = sql.read_text().replace(
        "  'observed' as derivation,", "  'observed' as derivation,\n  'no group by here' as note,", 1
    )
    sql.write_text(text)
    errs = validate_project(project)
    assert not any("one row per source record" in e for e in errs), errs


def test_a_commented_out_hook_is_no_hook(project):
    sql = project / V2_SQL
    sql.write_text(
        sql.read_text().replace(
            "where loaded_at >= {{ dp_since() }}", "-- where loaded_at >= {{ dp_since() }}"
        )
    )
    assert any("needs the hook" in e for e in validate_project(project))


def test_the_hook_filters_the_column_that_gives_lds_first_seen(project):
    """dp_since() is the newest lds_first_seen stored: the hook must filter that same column."""
    sql = project / V2_SQL
    sql.write_text(
        sql.read_text().replace(
            "where loaded_at >= {{ dp_since() }}", "where arrival_date >= {{ dp_since() }}"
        )
    )
    assert any("lds_first_seen" in e and "dp_since()" in e for e in validate_project(project))


def test_the_hook_is_inclusive(project):
    sql = project / V2_SQL
    sql.write_text(
        sql.read_text().replace("where loaded_at >= {{ dp_since() }}", "where loaded_at > {{ dp_since() }}")
    )
    assert any(">=" in e for e in validate_project(project))


@pytest.mark.parametrize("internal", ["__events", "__periods_build"])
def test_a_definition_reads_another_through_its_periods_only(project, internal):
    nel = (
        project
        / "models/definitions/nel/segmentation/nel_segmentation_diabetes_frequent_ae/nel_segmentation_diabetes_frequent_ae.sql"
    )
    nel.write_text(
        nel.read_text().replace(
            "ref('urgent_care_ae_attendances_12m__periods')",
            f"ref('urgent_care_ae_attendances_12m_v2{internal}')",
        )
    )
    assert any("engine's own" in e for e in validate_project(project))


def test_a_comment_mentioning_group_by_is_not_a_roll_up(project):
    sql = project / V2_SQL
    sql.write_text("-- no group by here: one row per record\n" + sql.read_text())
    assert validate_project(project) == []


def test_incremental_must_be_a_boolean(project):
    _edit_dp(project, V2, lambda dp: dp["accounting"].update(incremental="yes"))
    assert any("incremental" in e for e in validate_project(project))


# --------------------------------------------------------------------------- what is generated
def test_an_incremental_definition_gets_an_event_store():
    v2 = _v(ROOT, 2)
    assert v2.events_store_model == "urgent_care_ae_attendances_12m_v2__events"
    sql = render_accounting_events(v2)
    assert "materialized='incremental'" in sql
    assert "unique_key='data_point_key'" in sql
    assert "ref('urgent_care_ae_attendances_12m_v2')" in sql


def test_its_periods_are_rebuilt_per_patient():
    v2 = _v(ROOT, 2)
    assert v2.periods_build_model == "urgent_care_ae_attendances_12m_v2__periods_build"
    sql = render_accounting_periods_build(v2)
    assert "dp_accounting_periods_incremental(" in sql
    assert "materialized='incremental'" in sql
    assert "unique_key=['entity_type', 'entity_key']" in sql
    assert "incremental_strategy='delete+insert'" in sql
    assert "store_model='urgent_care_ae_attendances_12m_v2__events'" in sql
    # its ref() to the new events is inside is_incremental(): dbt needs the hint
    assert "-- depends_on: {{ ref('urgent_care_ae_attendances_12m_v2') }}" in sql


def test_the_periods_are_a_view_without_the_rebuild_markers():
    """Every rebuilt patient gets a marker row, so delete+insert clears its old periods even when it
    now has none (the as-of date moved back); the periods everyone reads leave the markers out."""
    sql = render_accounting_periods(_v(ROOT, 2))
    assert "materialized='view'" in sql
    assert "from {{ ref('urgent_care_ae_attendances_12m_v2__periods_build') }}" in sql
    assert "where not is_rebuild_marker" in sql
    for col in ("data_point_key", "valid_from", "valid_to", "tally_value", "tally_unit"):
        assert col in sql
    assert "dp_as_of_end" not in sql


def test_the_store_refuses_a_full_refresh_without_its_definition():
    sql = render_accounting_events(_v(ROOT, 2))
    assert "flags.FULL_REFRESH" in sql
    assert "'model.lds_datapoints.urgent_care_ae_attendances_12m_v2' not in selected_resources" in sql
    assert "raise_compiler_error" in sql


def test_a_definition_without_the_hook_is_built_in_full():
    v1 = _v(ROOT, 1)
    assert v1.events_store_model is None and v1.periods_build_model is None
    sql = render_accounting_periods(v1)
    assert "incremental" not in sql
    assert "dp_accounting_periods(" in sql


def test_generate_writes_the_store_and_the_periods():
    out = render_all(ROOT)
    assert ROOT / ACCOUNTING_DIR / "urgent_care_ae_attendances_12m_v2__events.sql" in out
    assert ROOT / ACCOUNTING_DIR / "urgent_care_ae_attendances_12m_v2__periods.sql" in out
    assert ROOT / ACCOUNTING_DIR / "urgent_care_ae_attendances_12m_v2__periods_build.sql" in out
    assert ROOT / ACCOUNTING_DIR / "urgent_care_ae_attendances_12m__events.sql" not in out

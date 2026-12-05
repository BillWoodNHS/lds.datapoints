"""Status resolution: status groups, endings, pooled convergence and death (docs/design/status-endings.md).

The behaviour itself (periods, endings, flags) is specified by seeds/expected/expected_status_resolution.csv
and expected_quality_flags.csv, checked by `make build`. These tests cover what dpengine checks and writes.
"""

import shutil
from pathlib import Path

import pytest

from dpengine.generate import death_chain, render_all, render_status_steps_union
from dpengine.registry import load_definitions
from dpengine.scope import classify
from dpengine.status_groups import jinja_literal, load_status_groups
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions/certified"
SMOKING_GP = f"{DEFS}/lifestyle/lifestyle_smoking_gp/lifestyle_smoking_gp.yml"
SMOKING = f"{DEFS}/lifestyle/lifestyle_smoking/lifestyle_smoking.yml"
PREGNANCY = f"{DEFS}/maternity/maternity_pregnancy_gp/maternity_pregnancy_gp.yml"
REGISTER = f"{DEFS}/renal/renal_ckd_register/renal_ckd_register.yml"
CORROBORATED = f"{DEFS}/renal/renal_ckd_register_corroborated/renal_ckd_register_corroborated.yml"
DECEASED = f"{DEFS}/demographics/demographics_deceased/demographics_deceased.yml"
QOF_GP = f"{DEFS}/qof/qof_diabetes_gp/qof_diabetes_gp.yml"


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


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))


def _errors_with(project: Path, needle: str) -> list[str]:
    errors = validate_project(project)
    assert any(needle in e for e in errors), errors
    return errors


# --------------------------------------------------------------------------- the examples
def test_example_groups_load_cleanly():
    groups, errors = load_status_groups(ROOT)
    assert errors == []
    assert {"lifestyle.smoking", "renal.ckd_stage", "demographics.deceased"} <= set(groups)
    assert groups["renal.ckd_stage"].ordered and groups["demographics.deceased"].terminal


def test_generated_resolution_models_exist():
    out = render_all(ROOT)
    names = {p.relative_to(ROOT).as_posix() for p in out}
    assert "models/generated/status/lifestyle_smoking_gp__steps.sql" in names
    assert "models/generated/status/lifestyle_smoking_gp__periods.sql" in names
    assert "models/generated/status/lifestyle_smoking__steps.sql" in names
    assert "models/generated/convergence/lifestyle_smoking.sql" in names
    canonical = (ROOT / "models/canonical/prod/dp_canonical_status.sql").read_text()
    assert "ref('lifestyle_smoking_gp__periods')" in canonical
    assert "ref('lifestyle_smoking_gp')" not in canonical


def test_death_applies_to_everything_but_its_own_chain():
    steps = (ROOT / "models/generated/status/lifestyle_smoking__steps.sql").read_text()
    assert 'death_model="demographics_deceased"' in steps
    for exempt in ("demographics_deceased__steps", "demographics_deceased_gp__steps"):
        assert "death_model=none" in (ROOT / f"models/generated/status/{exempt}.sql").read_text()


def test_pooled_components_keep_rank_and_can_reopen():
    steps = (ROOT / "models/generated/status/renal_ckd_register__steps.sql").read_text()
    gp, apc = steps.index("renal.ckd_register.gp"), steps.index("renal.ckd_register.apc")
    assert gp < apc
    assert '"can_reopen": false, "id": "renal.ckd_register.apc"' in steps


def test_highest_rank_start_and_ended_by_are_written():
    assert (
        "start_from='highest_rank'"
        in (ROOT / "models/generated/convergence/demographics_deceased.sql").read_text()
    )
    steps = (ROOT / "models/generated/status/maternity_pregnancy_gp__steps.sql").read_text()
    assert '"model": "maternity_pregnancy_outcome_gp__periods"' in steps
    assert '"from": "start"' in steps


def test_no_death_point_means_no_death(project):
    (project / "governance/platform.yml").write_text("{}\n")
    defs, _ = load_definitions(project)
    assert death_chain(defs, {}) == (None, set())
    steps = render_all(project)[project / "models/generated/status/lifestyle_smoking__steps.sql"]
    assert "death_model=none" in steps


def test_steps_union_is_typed_when_empty():
    assert "where 1 = 0" in render_status_steps_union([])


def test_jinja_literal():
    assert (
        jinja_literal({"b": [1, 2.5, None], "a": True, "c": 'x"y'})
        == '{"a": true, "b": [1, 2.5, none], "c": "x\\"y"}'
    )
    with pytest.raises(TypeError):
        jinja_literal(object())


def test_status_group_paths_have_owners():
    assert classify("status_groups/certified/renal.ckd_stage.yml") == "certified"
    assert classify("status_groups/local/nel/nel.frailty.yml") == "local:nel"


# --------------------------------------------------------------------------- group files
GROUP_FILE = "status_groups/certified/renal.ckd_stage.yml"


@pytest.mark.parametrize(
    "old,new,needle",
    [
        ("ordered: true", "ordered: true\ncolour: red", "Additional properties"),
        ("owner: lds", "owner: nel", "owned by 'lds'"),
        (
            "id: renal.ckd_stage",
            "id: renal.ckd_stages",
            "must be status_groups/certified/renal.ckd_stages.yml",
        ),
        (
            "terminal_values: [resolved]",
            "terminal_values: [resolved, stage_1]",
            "both a value and a terminal value",
        ),
        ("ordered: true", "ordered: false", "max_regression needs an ordered group"),
        ("ordered: true", "ordered: true\nterminal: true", "a terminal group"),
        (
            "ordered: true",
            "ordered: true\ntransitions:\n  - {from: stage_9, to: stage_1, action: ignore}",
            "names values not in the group",
        ),
        (
            "ordered: true",
            "ordered: true\ntransitions:\n  - {from: stage_5, to: stage_1, action: remap}",
            "remap needs 'as'",
        ),
        (
            "ordered: true",
            "ordered: true\ntransitions:\n  - {from: stage_5, to: stage_1, action: ignore, as: stage_4}",
            "'as' is only for remap",
        ),
        (
            "ordered: true",
            "ordered: true\ntransitions:\n  - {from: [stage_1], to: stage_1, action: ignore}",
            "from and to are the same value",
        ),
        ("description:", "description: '{{ env_var(\"X\") }}'\nx:", "Jinja"),
    ],
)
def test_group_file_is_checked(project, old, new, needle):
    _edit(project / GROUP_FILE, old, new)
    _errors_with(project, needle)


def test_local_group_rules(project):
    base = project / "status_groups/local/nel"
    base.mkdir(parents=True)
    (base / "sel.frailty.yml").write_text("id: sel.frailty\nclass: local\nowner: nel\nvalues: [frail]\n")
    _errors_with(project, "must start with 'nel.'")
    (base / "sel.frailty.yml").unlink()
    (project / "status_groups/local/nel.frailty.yml").write_text(
        "id: nel.frailty\nclass: local\nowner: nel\nvalues: [frail]\n"
    )
    _errors_with(project, "must be status_groups/local/nel/nel.frailty.yml")


def test_duplicate_groups_and_foreign_files(project):
    shutil.copy(project / GROUP_FILE, project / "status_groups/certified/notes.txt")
    other = project / "status_groups/local/nel"
    other.mkdir(parents=True)
    (other / "nel.x.yml").write_text("id: renal.ckd_stage\nclass: certified\nowner: lds\nvalues: [a]\n")
    errors = validate_project(project)
    assert any("only .yml status group files" in e for e in errors), errors
    assert any("is already defined" in e for e in errors), errors


# --------------------------------------------------------------------------- definitions
def test_assertion_mode_needs_an_existing_group(project):
    _edit(project / PREGNANCY, "group: maternity.pregnancy\n", "group: maternity.pregnant\n")
    _errors_with(project, "status group 'maternity.pregnant' does not exist")


def test_legacy_keys_are_not_for_assertion_mode(project):
    _edit(
        project / PREGNANCY,
        "            mode: assertions\n",
        "            mode: assertions\n            expiry_days: 3\n",
    )
    _errors_with(project, "status.expiry_days is replaced by the status group file")


def test_endings_need_assertion_mode(project):
    _edit(
        project / QOF_GP,
        "            group: diabetes\n",
        "            group: diabetes\n            expiry: null\n",
    )
    _errors_with(project, "status.expiry needs mode: assertions")


@pytest.mark.parametrize(
    "new_id,needle",
    [
        ("maternity.nothing", "ended_by 'maternity.nothing' does not exist"),
        ("maternity.pregnancy.gp", "a point cannot end itself"),
        ("urgent_care.ae_attendances_12m", "only status points end others"),
    ],
)
def test_ended_by_rules(project, new_id, needle):
    _edit(project / PREGNANCY, "{id: maternity.pregnancy_outcome.gp,", f"{{id: {new_id},")
    _errors_with(project, needle)


def test_terminal_group_cannot_be_ended(project):
    _edit(
        project / DECEASED,
        "            rule: pooled\n",
        "            rule: pooled\n            expiry: {days: 5, from: start}\n",
    )
    _errors_with(project, "is terminal: nothing may end it")


def test_highest_rank_needs_a_terminal_group(project):
    _edit(
        project / SMOKING,
        "            rule: pooled\n",
        "            rule: pooled\n            start_from: highest_rank\n",
    )
    _errors_with(project, "start_from: highest_rank needs a terminal group")


def test_pooled_components_must_be_assertions_in_the_group(project):
    _edit(project / SMOKING, "{id: lifestyle.smoking.mhsds}", "{id: renal.ckd_stage.gp}")
    _errors_with(project, "is in group 'renal.ckd_stage', not 'lifestyle.smoking'")
    _edit(project / SMOKING, "{id: renal.ckd_stage.gp}", "{id: qof.diabetes.gp}")
    _errors_with(project, "must be a status definition in mode: assertions")


@pytest.mark.parametrize(
    "old,new,needle",
    [
        (
            "            rule: all_of\n",
            "            rule: all_of\n            start_from: earliest\n",
            "converge.start_from is only for rule: pooled",
        ),
        (
            "components: [renal.ckd_register.gp, renal.ckd_register.apc]",
            "components: [renal.ckd_register.gp, {id: renal.ckd_register.apc, can_reopen: false}]",
            "can_reopen is only for rule: pooled",
        ),
        (
            "components: [renal.ckd_register.gp, renal.ckd_register.apc]",
            "components: [renal.ckd_stage.gp, renal.ckd_stage.csds]",
            "converging per value gives contradictory periods",
        ),
    ],
)
def test_per_value_convergence_rules(project, old, new, needle):
    _edit(project / CORROBORATED, old, new)
    _errors_with(project, needle)


def test_pooled_needs_a_group(project):
    _edit(project / REGISTER, "            group: renal.ckd_register\n", "")
    _errors_with(project, "'group' is a required property")


@pytest.mark.parametrize(
    "platform,needle",
    [
        ("death_point: demographics.alive\n", "death_point 'demographics.alive' does not exist"),
        ("death_point: qof.diabetes.gp\n", "must be a certified status point resolved by the engine"),
        ("death_point: lifestyle.smoking\n", "must be in a terminal group"),
    ],
)
def test_death_point_is_checked(project, platform, needle):
    (project / "governance/platform.yml").write_text(platform)
    _errors_with(project, needle)


def test_local_point_may_use_certified_and_own_groups_and_enders(project):
    from dpengine.scaffold import new_definition

    (project / "status_groups/local/nel").mkdir(parents=True)
    (project / "status_groups/local/nel/nel.frailty.yml").write_text(
        "id: nel.frailty\nclass: local\nowner: nel\nvalues: [frail]\n"
    )
    new_definition(project, type_="status", klass="local", owner="nel", id_="nel.frailty.gp")
    yml = next((project / "models/definitions/local/nel/frailty").rglob("*.yml"))
    _edit(yml, "group: change.me", "group: nel.frailty")
    _edit(
        yml,
        "            # ended_by:",
        "            ended_by: [{id: demographics.deceased.gp, reason: terminating_clinical_event}]\n            # x:",
    )
    assert [e for e in validate_project(project) if "nel_frailty_gp" in e and "change_me" not in e] == []
    # a certified point may not be ended by a local one
    _edit(project / PREGNANCY, "{id: maternity.pregnancy_outcome.gp,", "{id: nel.frailty.gp,")
    _errors_with(project, "may be ended only by certified points")
    _edit(yml, "group: nel.frailty", "group: sel.frailty")
    (project / "status_groups/local/sel").mkdir(parents=True)
    (project / "status_groups/local/sel/sel.frailty.yml").write_text(
        "id: sel.frailty\nclass: local\nowner: sel\nvalues: [frail]\n"
    )
    _errors_with(project, "status group 'sel.frailty' belongs to sel")

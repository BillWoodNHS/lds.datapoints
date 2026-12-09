"""Status resolution: status groups, endings, pooled convergence and death (docs/design/status-endings.md).

The behaviour itself (periods, endings, flags) is specified by seeds/expected/expected_status_resolution.csv
and expected_quality_flags.csv, checked by `make build`. These tests cover what dpengine checks and writes.
"""

import shutil
from pathlib import Path

import pytest

from dpengine.generate import choose_strategy, death_chain, render_all, render_status_steps_union
from dpengine.registry import load_definitions
from dpengine.scope import classify
from dpengine.status_groups import (
    StatusGroup,
    group_warnings,
    jinja_literal,
    load_status_groups,
    render_group_doc,
    transition_table,
)
from dpengine.validate import project_warnings, validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions/lds"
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
    assert {("lifestyle.smoking", 1), ("renal.ckd_stage", 1), ("demographics.deceased", 1)} <= set(groups)
    assert groups["renal.ckd_stage", 1].ordered and groups["demographics.deceased", 1].terminal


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
    assert classify("status_groups/lds/renal.ckd_stage/v1.yml") == "owner:lds"
    assert classify("status_groups/nel/nel.frailty/v1.yml") == "owner:nel"


# --------------------------------------------------------------------------- group files
GROUP_FILE = "status_groups/lds/renal.ckd_stage/v1.yml"


@pytest.mark.parametrize(
    "old,new,needle",
    [
        ("ordered: true", "ordered: true\ncolour: red", "Additional properties"),
        ("owner: lds", "owner: nel", "must start with 'nel.'"),
        (
            "id: renal.ckd_stage",
            "id: renal.ckd_stages",
            "must be status_groups/lds/renal.ckd_stages/v1.yml",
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
    base = project / "status_groups/nel/sel.frailty"
    base.mkdir(parents=True)
    (base / "v1.yml").write_text("id: sel.frailty\nversion: 1\nowner: nel\nvalues: [frail]\n")
    _errors_with(project, "must start with 'nel.'")
    shutil.rmtree(base)
    (project / "status_groups/nel.frailty.yml").write_text(
        "id: nel.frailty\nversion: 1\nowner: nel\nvalues: [frail]\n"
    )
    _errors_with(project, "must be status_groups/nel/nel.frailty/v1.yml")


def test_duplicate_groups_and_foreign_files(project):
    shutil.copy(project / GROUP_FILE, project / "status_groups/lds/notes.txt")
    other = project / "status_groups/nel/x"
    other.mkdir(parents=True)
    (other / "v1.yml").write_text("id: renal.ckd_stage\nversion: 1\nowner: lds\nvalues: [a]\n")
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
    _edit(project / SMOKING, "{id: lifestyle.smoking.mhsds,", "{id: renal.ckd_stage.gp,")
    _errors_with(project, "is in group 'renal.ckd_stage', not 'lifestyle.smoking'")
    _edit(project / SMOKING, "{id: renal.ckd_stage.gp,", "{id: qof.diabetes.gp,")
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
            "{id: renal.ckd_register.apc, version: 1}",
            "{id: renal.ckd_register.apc, version: 1, can_reopen: false}",
            "can_reopen is only for rule: pooled",
        ),
        (
            "- {id: renal.ckd_register.gp, version: 1}\n              - {id: renal.ckd_register.apc, version: 1}",
            "- {id: renal.ckd_stage.gp, version: 1}\n              - {id: renal.ckd_stage.csds, version: 1}",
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
        ("death_point: qof.diabetes.gp\n", "must be an LDS-owned status point resolved by the engine"),
        ("death_point: lifestyle.smoking\n", "must be in a terminal group"),
    ],
)
def test_death_point_is_checked(project, platform, needle):
    (project / "governance/platform.yml").write_text(platform)
    _errors_with(project, needle)


def test_icb_point_may_use_shared_and_own_groups_and_enders(project):
    from dpengine.scaffold import new_definition

    (project / "status_groups/nel/nel.frailty").mkdir(parents=True)
    (project / "status_groups/nel/nel.frailty/v1.yml").write_text(
        "id: nel.frailty\nversion: 1\nowner: nel\nvalues: [frail]\n"
    )
    new_definition(project, type_="status", owner="nel", id_="nel.frailty.gp")
    yml = next((project / "models/definitions/nel/frailty").rglob("*.yml"))
    _edit(yml, "group: change.me", "group: nel.frailty")
    _edit(
        yml,
        "            # ended_by:",
        "            ended_by: [{id: demographics.deceased.gp, version: 1, reason: terminating_clinical_event}]\n"
        "            # x:",
    )
    assert [e for e in validate_project(project) if "nel_frailty_gp" in e and "change_me" not in e] == []
    # an LDS-owned point may not be ended by an ICB's
    _edit(project / PREGNANCY, "{id: maternity.pregnancy_outcome.gp,", "{id: nel.frailty.gp,")
    _errors_with(project, "may be ended only by LDS-owned points")
    # any partner organisation, not only an ICB (R33): the message says so
    _errors_with(project, "a partner organisation's point by LDS-owned points or its own organisation's")
    _edit(yml, "group: nel.frailty", "group: sel.frailty")
    (project / "status_groups/sel/sel.frailty").mkdir(parents=True)
    (project / "status_groups/sel/sel.frailty/v1.yml").write_text(
        "id: sel.frailty\nversion: 1\nowner: sel\nvalues: [frail]\n"
    )
    _errors_with(project, "status group 'sel.frailty' belongs to sel")


# --------------------------------------------------------------------------- groups as state machines
SMOKING_GROUP = "status_groups/lds/lifestyle.smoking/v1.yml"


@pytest.mark.parametrize(
    "new,needle",
    [
        # the second rule for current_smoker->never_smoked could never apply
        (
            "  - {from: ex_smoker, to: current_smoker, action: accept}\n"
            "  - {from: current_smoker, to: never_smoked, action: ignore}\n",
            "current_smoker->never_smoked is already set by transitions[0]",
        ),
        # a remap that produces ex_smoker, which the group ignores after current_smoker
        (
            "  - {from: ex_smoker, to: current_smoker, action: accept}\n"
            "  - {from: current_smoker, to: ex_smoker, action: ignore}\n",
            "remaps current_smoker->never_smoked as 'ex_smoker', but current_smoker->ex_smoker",
        ),
    ],
)
def test_group_rules_are_checked_as_a_state_machine(project, new, needle):
    _edit(project / SMOKING_GROUP, "  - {from: ex_smoker, to: current_smoker, action: accept}\n", new)
    _errors_with(project, needle)


def test_unlisted_ignore_is_checked_against_remaps(project):
    # unlisted: ignore makes current_smoker->ex_smoker ignored, which the remap to ex_smoker contradicts
    _edit(project / SMOKING_GROUP, "unlisted: accept", "unlisted: ignore")
    _errors_with(project, "but current_smoker->ex_smoker recorded directly is ignored")
    # allowing it explicitly makes the group consistent again
    _edit(project / SMOKING_GROUP, UNLISTED_IGNORE_FIX[0], UNLISTED_IGNORE_FIX[1])
    assert validate_project(project) == []


UNLISTED_IGNORE_FIX = (
    "  - {from: never_smoked, to: ex_smoker, action: accept}\n",
    "  - {from: never_smoked, to: ex_smoker, action: accept}\n"
    "  - {from: current_smoker, to: ex_smoker, action: accept}\n",
)


def test_transition_table_and_absorbing_values(project):
    groups, _ = load_status_groups(ROOT)
    table = transition_table(groups["lifestyle.smoking", 1])
    assert table["current_smoker", "never_smoked"] == ("remap", "ex_smoker", "rule")
    assert table["current_smoker", "ex_smoker"] == ("accept", "ex_smoker", "unlisted: accept")
    assert table["ex_smoker", "current_smoker"] == ("accept", "current_smoker", "rule")
    assert group_warnings(groups) == []
    # unlisted: ignore leaves ex_smoker -> current_smoker as the only way out of ex_smoker, so
    # removing it makes ex_smoker absorbing
    _edit(project / SMOKING_GROUP, "unlisted: accept", "unlisted: ignore")
    _edit(project / SMOKING_GROUP, *UNLISTED_IGNORE_FIX)
    _edit(project / SMOKING_GROUP, "  - {from: ex_smoker, to: current_smoker, action: accept}\n", "")
    groups, errors = load_status_groups(project)
    assert errors == []
    warnings = project_warnings(project)
    assert any("once 'ex_smoker' is current, no other value can follow" in w for w in warnings), warnings
    assert not any("'current_smoker' is current" in w for w in warnings), warnings


def test_group_diagrams_are_generated():
    doc = (ROOT / "docs/status-groups.md").read_text()
    assert doc.startswith("<!-- GENERATED by dpengine")
    assert "    current_smoker --> ex_smoker: never_smoked (remap)" in doc
    assert "    ex_smoker --> current_smoker: current_smoker" in doc
    # unlisted changes are accepted, so they are not drawn
    assert "never_smoked --> current_smoker" not in doc
    assert "    stage_3a --> [*]: resolved" in doc
    assert "max_regression: a fall of 2 or more steps within 30 days" in doc
    assert classify("docs/status-groups.md") == "generated"


def test_unlisted_ignore_draws_every_allowed_change(project):
    _edit(project / SMOKING_GROUP, "unlisted: accept", "unlisted: ignore")
    _edit(project / SMOKING_GROUP, *UNLISTED_IGNORE_FIX)
    groups, errors = load_status_groups(project)
    assert errors == []
    doc = render_group_doc(groups)
    assert "never_smoked --> current_smoker" not in doc  # ignored now
    assert "    never_smoked --> ex_smoker: ex_smoker" in doc
    assert (
        "any change of value not drawn is accepted" not in doc.split("## lifestyle.smoking")[1].split("##")[0]
    )


# --------------------------------------------------------------------------- resolution strategies
def _group(**kw) -> StatusGroup:
    base = dict(
        id="x.y",
        version=1,
        owner="lds",
        values=["a", "b"],
        ordered=False,
        terminal=False,
        terminal_values=[],
        transitions=[],
        unlisted="accept",
        max_regression=None,
        end_precedence=[],
        path=Path("x"),
    )
    base.update(kw)
    return StatusGroup(**base)


REOPEN = [{"id": "x", "model": "x", "can_reopen": True}]
NO_REOPEN = REOPEN + [{"id": "z", "model": "z", "can_reopen": False}]
RULE = [{"from": "a", "to": "b", "action": "ignore"}]
ORDERED_MR = {"ordered": True, "max_regression": {"steps": 1, "within_days": 5}}


@pytest.mark.parametrize(
    "group,inputs,expiry,expected",
    [
        ({}, REOPEN, None, "single_pass"),
        ({}, REOPEN, {"days": 5, "from": "last_evidence"}, "single_pass"),
        ({}, REOPEN, {"days": 5, "from": "start"}, "recursive"),
        ({}, NO_REOPEN, None, "collapsed"),
        ({"transitions": RULE}, REOPEN, None, "collapsed"),
        ({"transitions": RULE}, REOPEN, {"days": 5, "from": "last_evidence"}, "recursive"),
        (ORDERED_MR, REOPEN, None, "recursive"),
    ],
)
def test_strategy_choice(group, inputs, expiry, expected):
    assert choose_strategy(_group(**group), inputs, expiry) == expected


@pytest.mark.parametrize(
    "steps,strategy",
    [
        ("renal_ckd_register_gp__steps", "single_pass"),
        ("demographics_deceased__steps", "single_pass"),
        ("social_homeless_gp__steps", "single_pass"),
        ("lifestyle_smoking__steps", "collapsed"),
        ("renal_ckd_register__steps", "collapsed"),
        ("renal_ckd_stage__steps", "recursive"),
        ("maternity_pregnancy_gp__steps", "recursive"),
    ],
)
def test_examples_use_the_expected_strategy_and_are_checked(steps, strategy):
    sql = (ROOT / f"models/generated/status/{steps}.sql").read_text()
    assert f"strategy='{strategy}'" in sql
    test = ROOT / f"tests/generated/test_{steps}__agrees.sql"
    if strategy == "recursive":
        assert not test.exists()
    else:
        text = test.read_text()
        assert f"ref('{steps}')" in text and "strategy='recursive'" in text
        # the test calls the macro with exactly the model's arguments
        args = sql.split("dp_resolve_status_steps(\n", 1)[1].split("    strategy=")[0]
        assert args in text
    assert classify(f"tests/generated/test_{steps}__agrees.sql") == "generated"

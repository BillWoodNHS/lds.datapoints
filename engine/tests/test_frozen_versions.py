"""OLAF alignment, stage E: frozen versions (docs/design/olaf-alignment.md, "Stage E").

Once a phenotype version is approved or released, what it computes cannot change: its logic, and
everything it pins (value set versions, status group version, input and ender versions). A change is a
new version. Real errors are corrected through governance/amendments.yml.
"""

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from dpengine.assurance import _hasher, check, normalise_sql
from dpengine.cli import main
from dpengine.freeze import check_frozen, load_amendments
from dpengine.generate import render_all, render_convergence
from dpengine.registry import find, input_pins, load_definitions
from dpengine.status_groups import load_status_groups
from dpengine.validate import _check_per_value_convergence, project_warnings, validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions/lds"
SMOKING_GP = f"{DEFS}/lifestyle/lifestyle_smoking_gp/lifestyle_smoking_gp"
SMOKING = f"{DEFS}/lifestyle/lifestyle_smoking/lifestyle_smoking.yml"
PREGNANCY = f"{DEFS}/maternity/maternity_pregnancy_gp/maternity_pregnancy_gp.yml"
QOF_GP = f"{DEFS}/qof/qof_diabetes_gp/qof_diabetes_gp"
SMOKING_GROUP = "status_groups/lds/lifestyle.smoking"
NEL = "nel.segmentation.diabetes_frequent_ae"
PRECEDENCE = "contested_or_countermanded, expiry]"  # a valid change to the smoking rule book
SWAPPED = "expiry, contested_or_countermanded]"
OBSERVED, INFERRED = "'observed' as derivation", "'inferred' as derivation"  # a change of logic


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


@pytest.fixture()
def repo(project):
    """The project as a git repository with one commit: the base the freeze is checked against."""
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "base"],
    ):
        subprocess.run(["git", *args], cwd=project, check=True)
    return project


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))


def _errors_with(project: Path, needle: str) -> list[str]:
    errors = validate_project(project)
    assert any(needle in e for e in errors), errors
    return errors


def _frozen_errors(repo: Path) -> list[str]:
    errors, warnings = check_frozen(repo, "main")
    assert not [w for w in warnings if "not checked" in w], warnings
    return errors


# --------------------------------------------------------------------------- E1: status groups have versions
def test_status_groups_are_versioned_files():
    groups, errors = load_status_groups(ROOT)
    assert errors == []
    assert ("lifestyle.smoking", 1) in groups
    assert groups["lifestyle.smoking", 1].path.relative_to(ROOT).as_posix() == f"{SMOKING_GROUP}/v1.yml"


def test_the_smoking_group_has_a_draft_second_version():
    """Worked example: v2 ignores "never smoked" after smoking, where v1 reads it as ex-smoker."""
    groups, _ = load_status_groups(ROOT)
    v1, v2 = groups["lifestyle.smoking", 1], groups["lifestyle.smoking", 2]
    assert any(t["action"] == "remap" for t in v1.transitions)
    assert not any(t["action"] == "remap" for t in v2.transitions)


def test_a_group_file_must_be_its_version(project):
    path = project / SMOKING_GROUP / "v1.yml"
    _edit(path, "version: 1", "version: 3")
    _errors_with(project, "must be status_groups/lds/lifestyle.smoking/v3.yml")


def test_a_group_file_in_the_old_place_is_rejected(project):
    shutil.copy(project / SMOKING_GROUP / "v1.yml", project / "status_groups/lds/lifestyle.smoking.yml")
    _errors_with(project, "status_groups/<owner>/<group id>/v<N>.yml")


def test_a_status_point_pins_its_group_version(project):
    _edit(project / f"{SMOKING_GP}.yml", "            group_version: 1\n", "")
    _errors_with(project, "needs group_version")
    _edit(
        project / f"{SMOKING_GP}.yml",
        "group: lifestyle.smoking\n",
        "group: lifestyle.smoking\n            group_version: 7\n",
    )
    _errors_with(project, "status group 'lifestyle.smoking' has no version 7")


def test_pooled_components_share_the_convergence_group_version(project):
    _edit(project / f"{SMOKING_GP}.yml", "            group_version: 1\n", "            group_version: 2\n")
    _errors_with(project, "is in group 'lifestyle.smoking' v2, not v1")


# --------------------------------------------------------------------------- E1: inputs, components and enders pinned
def test_convergence_components_pin_a_version(project):
    _edit(project / SMOKING, "{id: lifestyle.smoking.gp, version: 1}", "{id: lifestyle.smoking.gp}")
    _errors_with(project, "component 'lifestyle.smoking.gp' needs a version")
    _edit(project / SMOKING, "{id: lifestyle.smoking.gp}", "{id: lifestyle.smoking.gp, version: 5}")
    _errors_with(project, "'lifestyle.smoking.gp' has no version 5")


def test_ended_by_pins_a_version(project):
    _edit(
        project / PREGNANCY,
        "{id: maternity.pregnancy_outcome.gp, version: 1,",
        "{id: maternity.pregnancy_outcome.gp,",
    )
    _errors_with(project, "ended_by 'maternity.pregnancy_outcome.gp' needs a version")


def test_a_convergence_reads_the_component_version_it_pins():
    """The smoking GP point has a draft v2; the convergence still reads v1, the version it pins."""
    defs, _ = load_definitions(ROOT)
    smoking = next(d for d in defs if d.id == "lifestyle.smoking")
    assert {d.version for d in defs if d.id == "lifestyle.smoking.gp"} == {1, 2}
    assert input_pins(smoking, defs)["lifestyle.smoking.gp"] == 1
    steps = render_all(ROOT)[ROOT / "models/generated/status/lifestyle_smoking__steps.sql"]
    assert '"lifestyle_smoking_gp"' in steps and "lifestyle_smoking_gp_v2" not in steps


def test_a_constellation_pins_inputs_by_the_models_it_refs():
    defs, _ = load_definitions(ROOT)
    nel = next(d for d in defs if d.id == NEL)
    assert input_pins(nel, defs) == {"qof.diabetes.register": 1, "urgent_care.ae_attendances_12m": 1}


def test_a_per_value_convergence_uses_its_pinned_components():
    defs, _ = load_definitions(ROOT)
    reg = next(d for d in defs if d.id == "qof.diabetes.register")
    sql = render_convergence(defs, reg)
    assert "'qof_diabetes_gp'" in sql


# --------------------------------------------------------------------------- E1: what the hash covers
def test_comments_and_spacing_do_not_change_the_hash():
    a = "select 1 as x -- a note\nfrom t   where y = 'a -- b'"
    b = "/* new header */ select 1 as x\n\n  from t where y = 'a -- b'   {# jinja note #}"
    assert normalise_sql(a) == normalise_sql(b)


def test_a_change_inside_a_string_changes_the_hash():
    assert normalise_sql("select 'a -- b'") != normalise_sql("select 'a -- c'")
    assert normalise_sql("where code = 'a  b'") != normalise_sql("where code = 'a b'")


def test_an_escaped_quote_does_not_end_a_string():
    a = "select 'it\\'s -- x' as x, 1 as y"
    b = "select 'it\\'s -- x' as x, 2 as y"
    assert normalise_sql(a) != normalise_sql(b)


def test_jinja_inside_a_sql_comment_is_logic():
    """dbt renders Jinja before SQL comments mean anything: a `{% set %}` in `--` still runs."""
    a = "-- {% set min_age = 18 %}\nselect 1 where age >= {{ min_age }}"
    b = "-- {% set min_age = 21 %}\nselect 1 where age >= {{ min_age }}"
    assert normalise_sql(a) != normalise_sql(b)
    assert normalise_sql("/* {{ x }} */ select 1") != normalise_sql("/* {{ y }} */ select 1")


def test_a_jinja_comment_is_never_logic():
    assert normalise_sql("{# {% set a = 1 %} #} select 1") == normalise_sql("select 1")


def test_the_hash_covers_the_pinned_group_version(project):
    defs, _ = load_definitions(project)
    gp = next(d for d in defs if d.id == "lifestyle.smoking.gp" and d.version == 1)
    before = _hasher(project)(gp)
    _edit(project / SMOKING_GROUP / "v1.yml", PRECEDENCE, SWAPPED)
    assert _hasher(project)(gp) != before


def test_the_hash_covers_a_constellations_input_versions(project):
    defs, _ = load_definitions(project)
    nel = next(d for d in defs if d.id == NEL)
    before = _hasher(project)(nel)
    sql = (
        project
        / "models/definitions/nel/segmentation/nel_segmentation_diabetes_frequent_ae/nel_segmentation_diabetes_frequent_ae.sql"
    )
    _edit(
        sql,
        "ref('urgent_care_ae_attendances_12m__periods')",
        "ref('urgent_care_ae_attendances_12m_v2__periods')",
    )
    defs, _ = load_definitions(project)
    nel = next(d for d in defs if d.id == NEL)
    assert _hasher(project)(nel) != before


# --------------------------------------------------------------------------- the deadlock is gone (review, issue 1)
def test_changing_an_approved_component_no_longer_blocks_validate(project):
    (project / f"{QOF_GP}.sql").write_text(
        (project / f"{QOF_GP}.sql").read_text().replace("where", "where 1 = 1 and", 1)
    )
    assert validate_project(project) == []
    warns = [
        w
        for w in project_warnings(project)
        if "qof.diabetes.gp" in w and "differs from what was approved" in w
    ]
    assert warns, project_warnings(project)


def test_an_approval_keeps_counting_while_its_content_differs(project):
    (project / f"{QOF_GP}.sql").write_text(
        (project / f"{QOF_GP}.sql").read_text().replace("where", "where 1 = 1 and", 1)
    )
    state = check(project)
    assert state.best_level("qof.diabetes.gp", 1) == 3


# --------------------------------------------------------------------------- E2: freeze against the base
def test_nothing_changed_nothing_frozen_fails(repo):
    assert _frozen_errors(repo) == []


def test_a_released_version_cannot_change(repo):
    path = repo / f"{SMOKING_GP}.sql"
    path.write_text(path.read_text().replace(OBSERVED, INFERRED))
    errors = _frozen_errors(repo)
    assert any("lifestyle.smoking.gp v1" in e and "add version 3" in e and "its SQL" in e for e in errors), (
        errors
    )


def test_a_frozen_versions_readers_are_named(repo):
    path = repo / f"{SMOKING_GP}.sql"
    path.write_text(path.read_text().replace(OBSERVED, INFERRED))
    errors = _frozen_errors(repo)
    assert any("read by lifestyle.smoking v1" in e for e in errors), errors


def test_comment_edits_to_a_frozen_version_are_allowed(repo):
    path = repo / f"{SMOKING_GP}.sql"
    path.write_text("-- reworded header\n" + path.read_text())
    assert _frozen_errors(repo) == []


def test_descriptive_fields_of_a_frozen_version_may_change(repo):
    _edit(repo / f"{QOF_GP}.yml", "          purpose: ", "          purpose: Reworded. ")
    assert _frozen_errors(repo) == []


def test_a_draft_may_change(repo):
    path = repo / f"{SMOKING_GP}_v2.sql"
    path.write_text(path.read_text().replace(OBSERVED, INFERRED))
    assert _frozen_errors(repo) == []


def test_an_approved_draft_is_frozen(repo):
    subprocess.run(
        [
            "dpengine",
            "approve",
            "--project-dir",
            str(repo),
            "--authority",
            "lds_peer_review",
            "--id",
            "lifestyle.smoking.gp",
            "--version",
            "2",
            "--level",
            "2",
            "--use",
            "exploratory",
            "--decided-on",
            "2026-12-10",
            "--decision-ref",
            "PLACEHOLDER",
            "--recorded-by",
            "t",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "approve"],
        cwd=repo,
        check=True,
    )
    path = repo / f"{SMOKING_GP}_v2.sql"
    path.write_text(path.read_text().replace(OBSERVED, INFERRED))
    errors, _ = check_frozen(repo, "HEAD")
    assert any("lifestyle.smoking.gp v2" in e for e in errors), errors


def test_a_pinned_group_version_cannot_change(repo):
    _edit(repo / SMOKING_GROUP / "v1.yml", PRECEDENCE, SWAPPED)
    errors = _frozen_errors(repo)
    assert any("status group lifestyle.smoking v1" in e for e in errors), errors


def test_a_pinned_value_set_version_cannot_change(repo):
    path = repo / "seeds/value_sets/lds/qof/vs_qof_diabetes_dx.csv"
    path.write_text(path.read_text() + "1,999999\n")
    errors = _frozen_errors(repo)
    assert any("qof.diabetes.gp v1" in e and "value set" in e for e in errors), errors


def test_a_frozen_version_is_retired_not_deleted(repo):
    for suffix in (".yml", ".sql"):
        (repo / f"{SMOKING_GP}_v2{suffix}").unlink()  # a draft: may go
    assert _frozen_errors(repo) == []
    (repo / "models/definitions/lds/social/social_homeless_gp/social_homeless_gp_v2.sql").unlink()
    (repo / "models/definitions/lds/social/social_homeless_gp/social_homeless_gp_v2.yml").unlink()
    errors = _frozen_errors(repo)
    assert any("social.homeless.gp v2" in e and "retire" in e for e in errors), errors


def _commit(repo: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", message],
        cwd=repo,
        check=True,
    )


def test_a_missing_base_fails(repo):
    errors, _ = check_frozen(repo, "no-such-ref")
    assert any("frozen versions not checked" in e for e in errors), errors


def test_an_unreadable_base_fails_closed(repo):
    """A base this engine cannot read, in the same definition format, is an error: anything else would
    let a broken file on main switch the freeze off."""
    path = repo / SMOKING_GROUP / "v1.yml"
    path.write_text(path.read_text().replace("version: 1\n", "", 1))
    _commit(repo, "a broken group on the base")
    path.write_text("version: 1\n" + path.read_text())
    errors, _ = check_frozen(repo, "main")
    assert any("frozen versions not checked" in e for e in errors), errors


def test_a_change_of_definition_format_warns(repo):
    """A pull request that changes the definition format (platform code, reviewed by the platform)
    cannot be compared with its base: a warning, as on the stage E pull request itself."""
    engine = repo / "engine/dpengine/freeze.py"
    _edit(engine, "DEFINITION_FORMAT = 2", "DEFINITION_FORMAT = 1")
    path = repo / SMOKING_GROUP / "v1.yml"
    path.write_text(path.read_text().replace("version: 1\n", "", 1))
    _commit(repo, "the old format")
    _edit(engine, "DEFINITION_FORMAT = 1", "DEFINITION_FORMAT = 2")
    path.write_text("version: 1\n" + path.read_text())
    errors, warnings = check_frozen(repo, "main")
    assert errors == [] and any("definition format" in w for w in warnings), warnings


# --------------------------------------------------------------------------- E2: amendments
def _amend(repo: Path, **kw) -> None:
    doc = {"amendments": [kw]}
    (repo / "governance/amendments.yml").write_text(yaml.safe_dump(doc, sort_keys=False))


def _hash_now(repo: Path, id_: str, version: int) -> str:
    defs, _ = load_definitions(repo)
    return _hasher(repo)(next(d for d in defs if d.id == id_ and d.version == version))


def test_an_amendment_allows_one_change(repo):
    before = _hash_now(repo, "qof.diabetes.gp", 1)
    path = repo / f"{QOF_GP}.sql"
    path.write_text(path.read_text().replace("where", "where 1 = 1 and", 1))
    after = _hash_now(repo, "qof.diabetes.gp", 1)
    _amend(
        repo,
        phenotype="qof.diabetes.gp",
        version=1,
        from_hash=before,
        to_hash=after,
        reason="A wrong code (worked example)",
        decided_on="2026-12-10",
        decided_by="lds",
        agreed_by=["london_cdg"],
        decision_ref="PLACEHOLDER",
    )
    sql = path.read_text()
    path.write_text(sql.replace("where 1 = 1 and", "where", 1))
    _commit(repo, "the amendment, merged first")
    path.write_text(sql)
    assert _frozen_errors(repo) == []
    assert validate_project(repo) == []
    warns = [w for w in project_warnings(repo) if "qof.diabetes.gp" in w and "amended after approval" in w]
    assert warns, project_warnings(repo)


def test_an_amendment_needs_every_approving_authority(repo):
    _amend(
        repo,
        phenotype="qof.diabetes.gp",
        version=1,
        from_hash="0" * 16,
        to_hash="1" * 16,
        reason="x",
        decided_on="2026-12-10",
        decided_by="lds",
        agreed_by=[],
        decision_ref="PLACEHOLDER",
    )
    _errors_with(repo, "agreed_by must include london_cdg")


def test_an_amendment_names_an_existing_version(repo):
    _amend(
        repo,
        phenotype="qof.diabetes.gp",
        version=9,
        from_hash="0" * 16,
        to_hash="1" * 16,
        reason="x",
        decided_on="2026-12-10",
        decided_by="lds",
        agreed_by=["london_cdg"],
        decision_ref="PLACEHOLDER",
    )
    _errors_with(repo, "'qof.diabetes.gp' has no version 9")


def test_no_amendments_file_is_no_amendments(tmp_path):
    assert load_amendments(tmp_path) == ([], [])


# --------------------------------------------------------------------------- E3: new-version
def test_new_version_copies_the_latest_as_a_draft(project, capsys):
    assert main(["new-version", "--project-dir", str(project), "--id", "qof.diabetes.gp"]) == 0
    out = capsys.readouterr().out
    yml = project / f"{QOF_GP}_v2.yml"
    sql = project / f"{QOF_GP}_v2.sql"
    text = yml.read_text()
    assert "name: qof_diabetes_gp_v2" in text and "lifecycle: draft" in text
    assert "          version: 2" in text and "2 as definition_version" in sql.read_text()
    assert "qof.diabetes.register" in out  # its reader, which pins v1
    assert [e for e in validate_project(project) if "qof_diabetes_gp_v2" in e] == []


def test_new_version_of_an_unknown_id_fails(project):
    assert main(["new-version", "--project-dir", str(project), "--id", "no.such.thing"]) == 1


def _amend_qof_gp(repo: Path, from_hash: str, to_hash: str) -> None:
    _amend(
        repo,
        phenotype="qof.diabetes.gp",
        version=1,
        from_hash=from_hash,
        to_hash=to_hash,
        reason="A wrong code (worked example)",
        decided_on="2026-12-10",
        decided_by="lds",
        agreed_by=["london_cdg"],
        decision_ref="PLACEHOLDER",
    )


def test_an_amendment_in_the_same_pull_request_does_not_count(repo):
    """An amendment is merged before the change it allows: the freeze reads amendments at the base."""
    before = _hash_now(repo, "qof.diabetes.gp", 1)
    path = repo / f"{QOF_GP}.sql"
    path.write_text(path.read_text().replace("where", "where 1 = 1 and", 1))
    _amend_qof_gp(repo, before, _hash_now(repo, "qof.diabetes.gp", 1))
    errors = _frozen_errors(repo)
    assert any("qof.diabetes.gp v1" in e for e in errors), errors


def test_an_amendment_starts_from_the_frozen_hash(repo):
    path = repo / f"{QOF_GP}.sql"
    sql = path.read_text()
    path.write_text(sql.replace("where", "where 1 = 1 and", 1))
    after = _hash_now(repo, "qof.diabetes.gp", 1)
    path.write_text(sql)
    _amend_qof_gp(repo, "0" * 16, after)
    _commit(repo, "an amendment from the wrong hash")
    path.write_text(sql.replace("where", "where 1 = 1 and", 1))
    errors = _frozen_errors(repo)
    assert any("qof.diabetes.gp v1" in e for e in errors), errors


# --------------------------------------------------------------------------- review fixes
def test_new_version_sets_the_version_whatever_the_layout(project):
    yml = project / f"{QOF_GP}.yml"
    _edit(yml, "          version: 1\n", "          version: 1   # first release\n")
    _edit(
        yml,
        "          citations:\n",
        "          citations:\n            - version: 1\n              publisher: x\n",
    )
    assert main(["new-version", "--project-dir", str(project), "--id", "qof.diabetes.gp"]) == 0
    defs, _ = load_definitions(project)
    v2 = find(defs, "qof.diabetes.gp", 2)
    assert v2 is not None and v2.name == "qof_diabetes_gp_v2" and v2.lifecycle == "draft"


def test_new_version_sets_definition_version_in_any_form(project):
    sql = project / f"{QOF_GP}.sql"
    _edit(sql, "1 as definition_version", "cast(1 as integer) as definition_version")
    assert main(["new-version", "--project-dir", str(project), "--id", "qof.diabetes.gp"]) == 0
    assert "cast(2 as integer) as definition_version" in (project / f"{QOF_GP}_v2.sql").read_text()


def test_a_per_value_convergence_checks_the_pinned_version():
    groups, _ = load_status_groups(ROOT)
    v1 = SimpleNamespace(id="x", version=1, is_assertions=False, status_group=None, status_group_version=None)
    v2 = SimpleNamespace(
        id="x", version=2, is_assertions=True, status_group="lifestyle.smoking", status_group_version=1
    )
    conv = SimpleNamespace(components=[{"id": "x", "version": 2}])
    errors = _check_per_value_convergence("c", conv, [v1, v2], groups)
    assert any("several values" in e for e in errors), errors


def test_group_version_only_where_a_group_file_is_followed(project):
    reg = project / f"{DEFS}/qof/qof_diabetes_register/qof_diabetes_register.yml"
    _edit(reg, "          converge:\n", "          converge:\n            group_version: 1\n")
    _errors_with(project, "converge.group_version is only for rule: pooled")
    gp = project / f"{QOF_GP}.yml"
    _edit(gp, "            group: diabetes\n", "            group: diabetes\n            group_version: 1\n")
    _errors_with(project, "status.group_version needs mode: assertions")


def test_the_death_point_checked_is_the_released_version(project):
    """validate checks the version generate uses: the released one."""
    folder = project / f"{DEFS}/demographics/demographics_deceased"
    v1 = folder / "demographics_deceased.yml"
    text = v1.read_text()
    (folder / "demographics_deceased_v2.yml").write_text(
        text.replace("- name: demographics_deceased\n", "- name: demographics_deceased_v2\n", 1)
        .replace("          version: 1\n", "          version: 2\n", 1)
        .replace("            group: demographics.deceased\n", "            group: lifestyle.smoking\n", 1)
    )
    _edit(v1, "lifecycle: released", "lifecycle: retired")
    _errors_with(project, "must be in a terminal group")

"""OLAF alignment, stage C: approving authorities, assurance records, the weakest-input rule
(docs/design/olaf-alignment.md, sections 5 and 6)."""

import shutil
from pathlib import Path

import pytest
import yaml
from _record import fill_record

from dpengine.assurance import check as load_state
from dpengine.assurance import load_authorities, record_approval
from dpengine.cli import main
from dpengine.generate import render_assurance
from dpengine.registry import load_definitions
from dpengine.scope import check_scope, classify
from dpengine.validate import project_warnings, validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions"
NEL_ID = "nel.segmentation.diabetes_frequent_ae"
NEL_YML = (
    f"{DEFS}/nel/segmentation/nel_segmentation_diabetes_frequent_ae/nel_segmentation_diabetes_frequent_ae.yml"
)
GP = f"{DEFS}/lds/qof/qof_diabetes_gp/qof_diabetes_gp"
QOF = ["qof.diabetes.gp", "qof.diabetes.sus", "qof.diabetes.css", "qof.diabetes.register"]
AE = "urgent_care.ae_attendances_12m"


@pytest.fixture()
def project(tmp_path):
    """A copy of the repository with no assurance records, so each test sets its own."""
    dst = tmp_path / "p"
    shutil.copytree(
        ROOT,
        dst,
        ignore=shutil.ignore_patterns(
            "target", "dbt_packages", ".git", "logs", "*.egg-info", "__pycache__", ".venv"
        ),
    )
    shutil.rmtree(dst / "governance/assurance", ignore_errors=True)
    return dst


def approve(project: Path, authority: str, phenotype: str, level: int, use: str, **kw) -> Path:
    args = {
        "decided_on": "2026-12-01",
        "decision_ref": "PLACEHOLDER minute 1",
        "recorded_by": "lds-datapoints-engine",
        "evidence": "PLACEHOLDER link to the evidence pack",
    }
    args.update(kw)
    fill_record(project, phenotype, level)  # the minimum record is tested in test_minimum_record.py
    return record_approval(project, authority=authority, phenotype_id=phenotype, level=level, use=use, **args)


def errors_with(project: Path, needle: str) -> list[str]:
    errors = validate_project(project)
    assert any(needle in e for e in errors), errors
    return errors


def clean(project: Path) -> None:
    assert validate_project(project) == []


def _edit(project: Path, rel: str, old: str, new: str) -> None:
    path = project / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1))


# --------------------------------------------------------------------------- authorities
def test_authorities_follow_oq38():
    authorities, errors = load_authorities(ROOT)
    assert errors == []
    for icb in ("nel", "ncl", "nwl", "sel", "swl"):
        peer, cdg = authorities[f"{icb}_peer_review"], authorities[f"{icb}_cdg"]
        assert (peer.grants, peer.scope, peer.owners) == ([2], icb, [icb])  # peer review of its own
        assert (cdg.grants, cdg.scope, cdg.owners) == ([3], icb, "any")
    assert (authorities["london_cdg"].grants, authorities["london_cdg"].scope) == ([3], "london")
    assert authorities["onelondon"].grants == [4]
    assert authorities["onelondon"].recommended_by == "london_cdg"


def test_an_authority_needs_known_fields(project):
    path = project / "governance/authorities.yml"
    path.write_text(path.read_text() + "  - id: odd\n    grants: [5]\n    scope: london\n")
    _, errors = load_authorities(project)
    assert errors, errors


# --------------------------------------------------------------------------- records
def test_a_record_is_written_to_its_authoritys_folder_with_version_and_hash(project):
    path = approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    assert path.relative_to(project).as_posix() == "governance/assurance/lds_peer_review/qof.diabetes.gp.yml"
    doc = yaml.safe_load(path.read_text())
    assert doc["phenotype"] == "qof.diabetes.gp"
    (rec,) = doc["approvals"]
    assert rec["version"] == 1 and rec["level"] == 2 and rec["use"] == "exploratory"
    assert len(rec["content_hash"]) == 16
    assert rec["recorded_by"] == "lds-datapoints-engine"  # the delegate who entered it
    clean(project)


def test_a_second_record_is_appended(project):
    approve(project, "london_cdg", "qof.diabetes.gp", 3, "planning_and_analysis")
    path = approve(project, "london_cdg", "qof.diabetes.gp", 3, "direct_care")
    assert len(yaml.safe_load(path.read_text())["approvals"]) == 2


def test_record_in_an_unknown_authoritys_folder(project):
    path = approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    other = project / "governance/assurance/nobody"
    other.mkdir()
    shutil.move(path, other / path.name)
    errors_with(project, "unknown authority 'nobody'")


def test_record_for_an_unknown_phenotype_or_version(project):
    path = approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    path.write_text(path.read_text().replace("version: 1", "version: 7"))
    errors_with(project, "no version 7")
    shutil.move(path, path.with_name("qof.nothing.yml"))
    errors_with(project, "qof.nothing")


@pytest.mark.parametrize(
    "authority, phenotype, level, use, needle",
    [
        ("nel_peer_review", NEL_ID, 3, "planning_and_analysis", "grants level(s) [2]"),
        ("lds_peer_review", "qof.diabetes.gp", 2, "planning_and_analysis", "levels 1 and 2 are exploratory"),
        ("nel_peer_review", "qof.diabetes.gp", 2, "exploratory", "may approve phenotypes owned by ['nel']"),
        ("london_cdg", "qof.diabetes.gp", 3, "case_finding", "use 'case_finding'"),
        ("onelondon", "qof.diabetes.gp", 4, "planning_and_analysis", "replicated_in"),
    ],
)
def test_record_rules(project, authority, phenotype, level, use, needle):
    approve(project, authority, phenotype, level, use)
    errors_with(project, needle)


def test_level_4_needs_a_recommendation_and_two_icbs(project):
    approve(
        project,
        "onelondon",
        "qof.diabetes.gp",
        4,
        "planning_and_analysis",
        replicated_in=["nel"],
        recommendation_ref="PLACEHOLDER CDG minute",
    )
    errors_with(project, "at least two ICBs")
    shutil.rmtree(project / "governance/assurance")
    approve(project, "onelondon", "qof.diabetes.gp", 4, "planning_and_analysis", replicated_in=["nel", "sel"])
    errors_with(project, "recommendation_ref")


def test_a_new_use_is_configuration(project):
    _edit(project, "governance/platform.yml", "  direct_care: 3\n", "  direct_care: 3\n  case_finding: 3\n")
    approve(project, "london_cdg", "qof.diabetes.gp", 3, "case_finding")
    clean(project)


def test_a_record_needs_who_decided_and_who_recorded_it(project):
    path = approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    path.write_text(path.read_text().replace("recorded_by:", "entered_by:"))
    errors_with(project, "recorded_by")


# --------------------------------------------------------------------------- tied to the logic
def test_changing_the_logic_is_flagged_and_the_approval_still_counts(project):
    """Stage E: an approved version is frozen (`dpengine scope --base` refuses the change); here, on a
    branch, the difference is a warning and the approval keeps counting, so nothing built on it is
    blocked (code review, issue 1)."""
    approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    sql = project / f"{GP}.sql"
    sql.write_text(sql.read_text().replace("where", "where 1 = 1 and", 1))
    assert validate_project(project) == []
    warnings = project_warnings(project)
    assert any("qof.diabetes.gp" in w and "differs from what was approved" in w for w in warnings), warnings
    assert "false" in [row[-2] for row in _rows(render_assurance(project))]  # is_as_approved
    assert load_state(project).best_level("qof.diabetes.gp", 1) == 2


def test_a_comment_is_not_a_change(project):
    approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    sql = project / f"{GP}.sql"
    sql.write_text(sql.read_text() + "\n-- a reworded comment\n")
    assert not any("differs" in w for w in project_warnings(project))


def test_moving_lifecycle_or_editing_the_description_keeps_an_approval(project):
    approve(project, "nel_peer_review", NEL_ID, 2, "exploratory")
    _edit(project, NEL_YML, "lifecycle: released", "lifecycle: uat")
    _edit(
        project,
        NEL_YML,
        "          role: standalone",
        "          description: edited\n          role: standalone",
    )
    assert not any("differs from what was approved" in w for w in project_warnings(project))


def test_a_changed_value_set_is_flagged(project):
    approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    vs = project / "seeds/value_sets/lds/qof/vs_qof_diabetes_dx.csv"
    vs.write_text(vs.read_text() + "1,999999\n")
    assert any("differs from what was approved" in w for w in project_warnings(project))


def test_unestablished_authority_is_a_warning(project):
    approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    clean(project)
    assert any("lds_peer_review" in w and "not established" in w for w in project_warnings(project))


# --------------------------------------------------------------------------- weakest input
def _approve_qof(project: Path, authority: str = "london_cdg", use: str = "planning_and_analysis") -> None:
    for p in QOF:
        approve(project, authority, p, 3, use)


def test_a_composite_is_no_higher_than_its_weakest_input(project):
    approve(project, "london_cdg", "qof.diabetes.register", 3, "planning_and_analysis")
    errors_with(project, "qof.diabetes.gp")  # components unapproved: level 1
    shutil.rmtree(project / "governance/assurance")
    _approve_qof(project)
    clean(project)


def test_a_constellation_needs_each_input_at_its_level_and_use(project):
    # the F4 amendments name only the authorities that approved the versions then: a new approval of
    # an amended version needs its authority to agree (R42), which is not what this test is about
    (project / "governance/amendments.yml").write_text("amendments: []\n")
    _approve_qof(project)
    approve(project, "nel_cdg", NEL_ID, 3, "planning_and_analysis")
    errors = errors_with(project, AE)
    assert not any("'qof.diabetes.register'" in e for e in errors), errors
    approve(project, "london_cdg", AE, 3, "planning_and_analysis")
    clean(project)


def test_an_input_approved_for_another_icb_does_not_count(project):
    _approve_qof(project)
    approve(project, "sel_cdg", AE, 3, "planning_and_analysis")
    approve(project, "nel_cdg", NEL_ID, 3, "planning_and_analysis")
    errors_with(project, AE)


def test_an_input_approved_for_another_use_does_not_count(project):
    _approve_qof(project)
    approve(project, "london_cdg", AE, 3, "direct_care")
    approve(project, "nel_cdg", NEL_ID, 3, "planning_and_analysis")
    errors_with(project, AE)


def test_any_approval_covers_exploratory_use_of_an_input(project):
    _approve_qof(project)
    approve(project, "lds_peer_review", AE, 2, "exploratory")
    approve(project, "nel_peer_review", NEL_ID, 2, "exploratory")
    clean(project)


# --------------------------------------------------------------------------- release switch
def test_minimum_level_to_release_is_off_by_default(project):
    clean(project)


def test_minimum_level_to_release_when_switched_on(project):
    _edit(project, "governance/platform.yml", "  enabled: false", "  enabled: true")
    errors = errors_with(project, "needs assurance level 2 to be released")
    assert not any(NEL_ID in e for e in errors)  # local needs level 1, which every phenotype has
    assert not any("qof.diabetes.register_all" in e for e in errors)  # uat: not released


# --------------------------------------------------------------------------- outputs
def _rows(sql: str) -> list[list[str]]:
    return [
        [v.strip(" '") for v in line.strip(" (),").split(",")]
        for line in sql.splitlines()
        if line.strip().startswith("('")
    ]


def test_generated_assurance_model(project):
    approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    sql = render_assurance(project)
    assert sql.startswith("-- GENERATED by dpengine")
    for col in ("data_point_id", "approved_use", "assurance_level", "scope", "authority", "is_as_approved"):
        assert f"as {col}" in sql
    (row,) = _rows(sql)
    assert row[:6] == ["qof.diabetes.gp", "1", "exploratory", "2", "london", "lds_peer_review"]
    assert row[-2:] == ["true", "false"]  # is_as_approved, is_established


def test_generated_assurance_model_when_empty(project):
    assert "where 1 = 0" in render_assurance(project)


def test_catalogue_shows_assurance(project):
    from dpengine.generate import render_catalogue

    approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    defs, _ = load_definitions(project)
    text = render_catalogue(defs, project)
    line = next(x for x in text.splitlines() if x.startswith("| [`qof.diabetes.gp`]"))
    assert line.endswith("| 2 exploratory (london) |"), line


# --------------------------------------------------------------------------- scope and CLI
def test_approvals_are_their_own_change():
    assert classify("governance/assurance/nel_cdg/nel.x.y.yml") == "approval:nel_cdg"
    approval = "governance/assurance/nel_cdg/nel.x.y.yml"
    assert check_scope([approval, "CHANGELOG.md"])[1] == []
    assert check_scope([approval, f"{DEFS}/nel/x/y/y.sql"])[1]  # never with the logic it approves
    assert check_scope([approval, "governance/assurance/sel_cdg/a.b.yml"])[1]  # one authority
    assert check_scope([approval, "engine/dpengine/validate.py"])[1]


def test_cli_approve(project, capsys):
    rc = main(
        [
            "approve",
            "--project-dir",
            str(project),
            "--authority",
            "lds_peer_review",
            "--id",
            "qof.diabetes.gp",
            "--level",
            "2",
            "--use",
            "exploratory",
            "--decided-on",
            "2026-12-01",
            "--decision-ref",
            "PLACEHOLDER minute 1",
            "--recorded-by",
            "lds-datapoints-engine",
        ]
    )
    assert rc == 0, capsys.readouterr().out
    assert "governance/assurance/lds_peer_review/qof.diabetes.gp.yml" in capsys.readouterr().out
    clean(project)


def test_cli_approve_refuses_an_unknown_phenotype(project, capsys):
    rc = main(
        ["approve", "--project-dir", str(project), "--authority", "lds_peer_review", "--id", "x.y"]
        + ["--level", "2", "--use", "exploratory", "--decided-on", "2026-12-01"]
        + ["--decision-ref", "r", "--recorded-by", "t"]
    )
    assert rc == 1 and "x.y" in capsys.readouterr().out


def test_the_repositorys_worked_examples_are_valid():
    assert validate_project(ROOT) == []
    assert (ROOT / "governance/assurance").is_dir()


def test_a_written_record_indents_its_list_for_yamllint(project):
    path = approve(project, "lds_peer_review", "qof.diabetes.gp", 2, "exploratory")
    assert "\napprovals:\n  - version: 1\n    level: 2\n" in path.read_text()

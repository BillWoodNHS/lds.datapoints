"""OLAF alignment, stage C2: partner organisations (docs/design/olaf-alignment.md, R33 to R40).

Organisations are a list of their own (governance/organisations.yml). Any organisation may own
phenotypes and hold approving authorities; only subscribers (governance/subscribers.yml) receive
data. A subscriber may opt out of any phenotype visible to it; subscribers in one key set receive the
same keys.
"""

import shutil
from pathlib import Path

import pytest
from _record import fill_record

from dpengine.assurance import record_approval
from dpengine.generate import render_groups, render_subscribers
from dpengine.organisations import load_organisations
from dpengine.scaffold import new_definition
from dpengine.scope import check_scope, classify
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
DEFS = "models/definitions"
GSTT_ID = "gstt.diabetes.weight_recorded"
GSTT_DIR = f"{DEFS}/gstt/diabetes/gstt_diabetes_weight_recorded"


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
    shutil.rmtree(dst / "governance/assurance", ignore_errors=True)
    return dst


def _edit(project: Path, rel: str, old: str, new: str) -> None:
    path = project / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1))


def errors_with(project: Path, needle: str) -> list[str]:
    errors = validate_project(project)
    assert any(needle in e for e in errors), errors
    return errors


def approve(project: Path, authority: str, phenotype: str, level: int, use: str, **kw) -> Path:
    args = {"decided_on": "2026-12-01", "decision_ref": "PLACEHOLDER", "recorded_by": "t"}
    args.update(kw)
    fill_record(project, phenotype, level)  # the minimum record is tested in test_minimum_record.py
    return record_approval(project, authority=authority, phenotype_id=phenotype, level=level, use=use, **args)


# --------------------------------------------------------------------------- organisations
def test_the_repositorys_organisations():
    orgs, errors = load_organisations(ROOT)
    assert errors == []
    assert {"lds", "nel", "ncl", "nwl", "sel", "swl", "gstt"} <= set(orgs)
    assert orgs["gstt"].kind == "provider" and orgs["gstt"].parent == "sel"
    assert orgs["nel"].kind == "icb"
    assert all(o.codes for o in orgs.values())  # OQ47: every organisation carries a code
    assert {c["system"] for o in orgs.values() for c in o.codes} <= {"ods", "ons", "local"}


@pytest.mark.parametrize(
    "old, new, needle",
    [
        ("kind: provider", "kind: hospital", "hospital"),
        ("system: ods, code: TBC_ODS_GSTT", "system: nacs, code: TBC_ODS_GSTT", "nacs"),
        ("parent: sel", "parent: nobody", "parent"),
        ("parent: sel", "parent: gstt", "parent"),  # a parent is an ICB
    ],
)
def test_organisation_checks(project, old, new, needle):
    _edit(project, "governance/organisations.yml", old, new)
    errors_with(project, needle)


def test_an_organisation_needs_a_code(project):
    _edit(project, "governance/organisations.yml", "codes: [{system: ods, code: TBC_ODS_GSTT}]", "codes: []")
    errors_with(project, "codes")


def test_london_is_not_an_organisation_id(project):
    """`london` names the London-wide scope of an authority."""
    _edit(project, "governance/organisations.yml", "id: gstt,", "id: london,")
    errors_with(project, "london")


# --------------------------------------------------------------------------- subscribers
def test_a_subscriber_is_an_organisation(project):
    _edit(project, "governance/subscribers.yml", "id: gstt,", "id: kch,")
    errors_with(project, "'kch' is not an organisation")


def test_a_subscriber_names_its_key_set(project):
    _edit(
        project,
        "governance/subscribers.yml",
        "key_set: london, ",
        "",
    )
    errors_with(project, "key_set")


def test_gstt_receives_sels_cut_and_keys():
    """R35, R39: GSTT gets SEL's entitlement and, for now, the same keys as every subscriber."""
    sql = render_subscribers(ROOT)
    assert "as key_set" in sql
    rows = {
        line.split(",")[0].strip(" ('"): line for line in sql.splitlines() if line.strip().startswith("('")
    }
    assert "'SEL'" in rows["gstt"] and "'SEL'" in rows["sel"]
    assert all("'london'" in line for line in rows.values())


# --------------------------------------------------------------------------- owners
def test_a_provider_owns_a_phenotype():
    """The worked example: a GSTT-owned constellation in its own folder (R34)."""
    assert (ROOT / GSTT_DIR / "gstt_diabetes_weight_recorded.yml").exists()
    assert validate_project(ROOT) == []


def test_an_owner_is_an_organisation(project, tmp_path):
    new_definition(project, type_="status", owner="kch", id_="kch.renal.x")
    errors_with(project, "owner 'kch' is not an organisation")


def test_dbt_groups_follow_the_organisation(project):
    assert "name: org_gstt" in render_groups(ROOT)
    _edit(project, f"{GSTT_DIR}/gstt_diabetes_weight_recorded.yml", "group: org_gstt", "group: icb_gstt")
    errors_with(project, "org_gstt")


def test_local_provenance_is_any_partner_organisation(project):
    new_definition(project, type_="constellation", owner="gstt", id_="gstt.renal.other")
    assert not [e for e in validate_project(project) if "provenance" in e and "gstt" in e]


def test_scope_is_by_organisation():
    gstt = f"{GSTT_DIR}/gstt_diabetes_weight_recorded.sql"
    assert classify(gstt) == "owner:gstt"
    assert check_scope([gstt, "CHANGELOG.md"])[1] == []
    assert check_scope([gstt, f"{DEFS}/sel/x/y/y.sql"])[1]  # two partner organisations


# --------------------------------------------------------------------------- authorities
def test_an_authority_belongs_to_an_organisation(project):
    _edit(project, "governance/authorities.yml", "organisation: gstt", "organisation: nobody")
    errors_with(project, "nobody")


def test_an_authority_scope_is_london_or_an_organisation(project):
    _edit(project, "governance/authorities.yml", "scope: gstt", "scope: south_london")
    errors_with(project, "south_london")


def test_an_organisations_approval_covers_only_itself(project):
    """R36: GSTT's governance body approves for GSTT; an approval scoped to another organisation does
    not cover GSTT's composite, a London one does."""
    for p in ["qof.diabetes.gp", "qof.diabetes.sus", "qof.diabetes.css", "qof.diabetes.register"]:
        approve(project, "london_cdg", p, 3, "planning_and_analysis")
    approve(project, "nel_cdg", "clinical.body_weight", 3, "planning_and_analysis")
    approve(project, "gstt_governance", GSTT_ID, 3, "planning_and_analysis")
    errors = errors_with(project, "'clinical.body_weight'")
    assert not any("qof.diabetes.register'" in e for e in errors), errors
    approve(project, "gstt_governance", "clinical.body_weight", 3, "planning_and_analysis")
    assert validate_project(project) == []


def test_gstt_peer_review_approves_gstt_phenotypes_only(project):
    approve(project, "gstt_peer_review", "qof.diabetes.gp", 2, "exploratory")
    errors_with(project, "may approve phenotypes owned by ['gstt']")


def test_level_4_replication_counts_icbs_only(project):
    """R38: GSTT subscribes, but it is not an ICB."""
    approve(
        project,
        "onelondon",
        "qof.diabetes.gp",
        4,
        "planning_and_analysis",
        replicated_in=["sel", "gstt"],
        recommendation_ref="PLACEHOLDER",
    )
    errors_with(project, "at least two ICBs")


# --------------------------------------------------------------------------- opt-outs
def test_a_subscriber_may_opt_out_of_a_shared_phenotype():
    """R37: SEL opts out of a national phenotype in the repository's worked example."""
    assert "qof.diabetes.gp" in (ROOT / "governance/subscriptions/sel.yml").read_text()
    assert validate_project(ROOT) == []


def test_an_opt_out_names_a_phenotype(project):
    _edit(project, "governance/subscriptions/sel.yml", "- qof.diabetes.gp", "- qof.diabetes.nothing")
    errors_with(project, "qof.diabetes.nothing")


def test_only_a_subscriber_opts_out(project):
    (project / "governance/subscriptions/lds.yml").write_text(
        "subscriber: lds\nexclude:\n  - qof.diabetes.gp\n"
    )
    errors_with(project, "unknown subscriber 'lds'")


def test_a_subscription_file_speaks_only_for_its_own_subscriber(project):
    """CODEOWNERS protects subscriptions/<subscriber>.yml by its path, so the file may opt out only the
    subscriber it is named for: NEL's file may not change SEL's opt-outs."""
    (project / "governance/subscriptions/nel.yml").write_text(
        "subscriber: sel\nexclude:\n  - qof.diabetes.register\n"
    )
    errors_with(project, "governance/subscriptions/nel.yml: subscriber 'sel' must be 'nel'")


def test_a_subscription_file_that_is_not_a_mapping_is_an_error_not_a_crash(project):
    (project / "governance/subscriptions/nel.yml").write_text("- qof.diabetes.gp\n")
    errors_with(
        project, "governance/subscriptions/nel.yml: must be a mapping with `subscriber` and `exclude`"
    )


def test_an_exclude_that_is_not_a_list_is_named_not_split_into_characters(project):
    (project / "governance/subscriptions/nel.yml").write_text("subscriber: nel\nexclude: qof.diabetes.gp\n")
    errors = errors_with(
        project, "governance/subscriptions/nel.yml: `exclude` must be a list of phenotype ids"
    )
    assert not any("'q' is not a defined data point" in e for e in errors), errors


def test_a_subscription_file_that_is_not_valid_yaml_is_an_error_not_a_crash(project):
    (project / "governance/subscriptions/nel.yml").write_text("subscriber: nel\nexclude: [qof.diabetes.gp\n")
    errors_with(project, "governance/subscriptions/nel.yml: not valid YAML")

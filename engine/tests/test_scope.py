"""`dpengine scope`: one pull request changes one owner's files, so review routing stays clear."""

import subprocess

import pytest

from dpengine.cli import main
from dpengine.scope import check_scope, classify

NEL_SQL = "models/definitions/local/nel/nel_x/nel_x.sql"
SEL_SQL = "models/definitions/local/sel/sel_y/sel_y.sql"
CERT = "models/definitions/certified/qof/qof_a/qof_a.yml"


@pytest.mark.parametrize(
    "path,scope",
    [
        (NEL_SQL, "local:nel"),
        ("governance/subscriptions/sel.yml", "subscription:sel"),
        (CERT, "certified"),
        ("models/canonical/prod/dp_canonical_status.sql", "generated"),
        ("models/generated/dp_registry.sql", "generated"),
        ("models/canonical/schema.yml", "platform"),  # hand-written tests beside generated models
        ("macros/generated/dp_contracts.sql", "generated"),
        ("CHANGELOG.md", "changelog"),
        ("governance/subscribers.yml", "platform"),
        ("engine/dpengine/validate.py", "platform"),
        ("dbt_project.yml", "platform"),
        (".github/workflows/pr-checks.yml", "platform"),
    ],
)
def test_classify(path, scope):
    assert classify(path) == scope


def test_one_icb_with_its_own_subscription_is_fine():
    scopes, errors = check_scope([NEL_SQL, "governance/subscriptions/nel.yml", "CHANGELOG.md"])
    assert errors == []
    assert scopes == ["local:nel", "subscription:nel"]


def test_two_icbs_in_one_pr_is_rejected():
    _, errors = check_scope([NEL_SQL, SEL_SQL, "CHANGELOG.md"])
    assert any("more than one ICB" in e for e in errors)


def test_partner_files_with_platform_files_is_rejected():
    _, errors = check_scope([NEL_SQL, "dbt_project.yml", "CHANGELOG.md"])
    assert any("platform" in e for e in errors)


def test_subscription_with_certified_is_rejected():
    _, errors = check_scope(["governance/subscriptions/sel.yml", CERT, "CHANGELOG.md"])
    assert errors


def test_promotion_local_to_certified_is_allowed():
    scopes, errors = check_scope([NEL_SQL, CERT, "models/generated/dp_registry.sql", "CHANGELOG.md"])
    assert errors == []
    assert scopes == ["certified", "local:nel"]


def test_engine_change_with_worked_examples_is_allowed():
    _, errors = check_scope(["engine/dpengine/generate.py", CERT, "CHANGELOG.md"])
    assert errors == []


def test_changelog_required_when_asked():
    _, errors = check_scope([NEL_SQL], require_changelog=True)
    assert any("CHANGELOG" in e for e in errors)
    _, errors = check_scope([NEL_SQL], require_changelog=False)
    assert errors == []


def test_empty_change_is_fine():
    assert check_scope([], require_changelog=True) == ([], [])


def test_cli_with_explicit_files(capsys):
    assert main(["scope", "--files", NEL_SQL, "CHANGELOG.md"]) == 0
    assert "local:nel" in capsys.readouterr().out
    assert main(["scope", "--require-changelog", "--files", NEL_SQL, SEL_SQL]) == 1


def test_cli_against_a_git_base(tmp_path, capsys):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    (tmp_path / "README.md").write_text("x\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("checkout", "-q", "-b", "dp/nel/x")
    target = tmp_path / NEL_SQL
    target.parent.mkdir(parents=True)
    target.write_text("select 1 as x\n")
    (tmp_path / "CHANGELOG.md").write_text("- x\n")
    git("add", ".")
    git("commit", "-q", "-m", "change")
    assert main(["scope", "--project-dir", str(tmp_path), "--base", "main", "--require-changelog"]) == 0
    assert "local:nel" in capsys.readouterr().out

"""Interim value sets: files, pins, ownership and immutability (structure-and-value-sets.md, section 4)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from dpengine.cli import main
from dpengine.generate import render_value_sets
from dpengine.scope import classify
from dpengine.validate import validate_project
from dpengine.value_sets import load_value_sets, value_set_calls

ROOT = Path(__file__).resolve().parents[2]
VS = "seeds/value_sets/lds/qof"
GP = "models/definitions/lds/qof/qof_diabetes_gp/qof_diabetes_gp"
NEL = "models/definitions/nel/segmentation/nel_segmentation_diabetes_frequent_ae/nel_segmentation_diabetes_frequent_ae"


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


def _value_set(
    project: Path, folder: str, vid: str, provenance: str, owner: str, rows: str = "1,123\n", extra: str = ""
) -> None:
    name = "vs_" + vid.replace(".", "_")
    d = project / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.csv").write_text("value_set_version,code\n" + rows)
    (d / f"{name}.yml").write_text(
        "version: 2\nseeds:\n"
        f"  - name: {name}\n"
        "    config:\n      meta:\n        value_set:\n"
        f"          id: {vid}\n          provenance: {provenance}\n          owner: {owner}\n{extra}"
        "          code_system: snomed\n"
        '          versions: [{version: "1", source: "synthetic"}]\n'
    )


def _errors(project: Path) -> list[str]:
    return validate_project(project)


# --------------------------------------------------------------------------- the example
def test_example_value_sets_load_cleanly():
    sets, errors = load_value_sets(ROOT)
    assert errors == []
    assert {"qof.diabetes_dx", "qof.diabetes_resolved", "renal.ckd_icd10"} <= {s.id for s in sets}


def test_generated_model_unions_every_value_set():
    text = (ROOT / "models/generated/dp_value_sets.sql").read_text()
    assert "ref('vs_qof_diabetes_dx')" in text and "ref('vs_qof_diabetes_resolved')" in text


def test_no_value_sets_gives_a_typed_empty_model():
    text = render_value_sets([])
    assert "where 1 = 0" in text and "cast(null as varchar) as code_system" in text


def test_value_set_calls_need_literal_ids():
    ids, bad = value_set_calls("{{ dp_value_set('a.b') }} {{ dp_value_set(name) }}")
    assert ids == {"a.b"} and bad == ["dp_value_set(name)"]


# --------------------------------------------------------------------------- pins against SQL
def test_sql_reading_an_unpinned_value_set_fails(project):
    _edit(project / f"{GP}.yml", '            - {value_set: qof.diabetes_resolved, version: "1"}\n', "")
    assert any("terminology declares" in e for e in _errors(project))


def test_pin_not_read_by_the_sql_fails(project):
    css = project / "models/definitions/lds/qof/qof_diabetes_css/qof_diabetes_css.yml"
    _edit(
        css,
        '[{value_set: qof.diabetes_dx, version: "1"}]',
        '[{value_set: qof.diabetes_dx, version: "1"}, {value_set: qof.diabetes_resolved, version: "1"}]',
    )
    assert any("terminology declares" in e for e in _errors(project))


def test_non_literal_value_set_argument_fails(project):
    sql = project / f"{GP}.sql"
    _edit(sql, "dp_value_set('qof.diabetes_resolved')", "dp_value_set(some_name)")
    assert any("quoted literal" in e for e in _errors(project))


def test_pin_to_a_missing_value_set_or_version_fails(project):
    _edit(
        project / f"{GP}.yml",
        '{value_set: qof.diabetes_dx, version: "1"}',
        '{value_set: qof.diabetes_dx, version: "9"}',
    )
    _edit(
        project / f"{GP}.yml",
        "{value_set: qof.diabetes_resolved,",
        "{value_set: qof.diabetes_gone,",
    )
    errors = _errors(project)
    assert any("has no version '9'" in e for e in errors), errors
    assert any("'qof.diabetes_gone', which does not exist" in e for e in errors), errors


def test_same_value_set_pinned_twice_fails(project):
    _edit(
        project / f"{GP}.yml",
        '            - {value_set: qof.diabetes_resolved, version: "1"}\n',
        '            - {value_set: qof.diabetes_resolved, version: "1"}\n'
        '            - {value_set: qof.diabetes_resolved, version: "1"}\n',
    )
    assert any("pinned more than once" in e for e in _errors(project))


# --------------------------------------------------------------------------- ownership
def test_lds_phenotype_may_not_use_an_icbs_value_set(project):
    _value_set(project, "seeds/value_sets/nel/renal", "nel.renal.ckd_codes", "local", "nel")
    _edit(project / f"{GP}.yml", "{value_set: qof.diabetes_resolved,", "{value_set: nel.renal.ckd_codes,")
    _edit(
        project / f"{GP}.sql", "dp_value_set('qof.diabetes_resolved')", "dp_value_set('nel.renal.ckd_codes')"
    )
    assert any("may use only LDS-owned value sets" in e for e in _errors(project))


def _pin_in_nel(project: Path, vid: str) -> None:
    _edit(
        project / f"{NEL}.yml",
        "          lifecycle: released\n",
        f'          lifecycle: released\n          terminology: [{{value_set: {vid}, version: "1"}}]\n',
    )
    sql = project / f"{NEL}.sql"
    sql.write_text(
        sql.read_text().rstrip() + f"\n  and exists (select 1 from {{{{ dp_value_set('{vid}') }}}} as vs)\n"
    )


def test_icb_phenotype_may_use_its_own_value_set(project):
    _value_set(project, "seeds/value_sets/nel/renal", "nel.renal.ckd_codes", "local", "nel")
    _pin_in_nel(project, "nel.renal.ckd_codes")
    assert [e for e in _errors(project) if "value set" in e or "terminology" in e] == []


def test_icb_phenotype_may_not_use_another_icbs_value_set(project):
    _value_set(project, "seeds/value_sets/sel/renal", "sel.renal.ckd_codes", "local", "sel")
    _pin_in_nel(project, "sel.renal.ckd_codes")
    assert any("belongs to sel" in e for e in _errors(project))


# --------------------------------------------------------------------------- files
@pytest.mark.parametrize(
    "folder,vid,provenance,owner,needle",
    [
        (
            "seeds/value_sets/lds/renal",
            "qof.other",
            "london",
            "lds",
            "must sit in seeds/value_sets/lds/qof/",
        ),
        (
            "seeds/value_sets/nel/qof",
            "nel.qof.other",
            "london",
            "nel",
            "provenance 'london' does not match its definition authority 'nel'",
        ),
        (
            "seeds/value_sets/nel/renal",
            "sel.renal.x",
            "local",
            "nel",
            "must start with 'nel.<domain>.'",
        ),
        (
            "seeds/value_sets/nel",
            "nel.renal.x",
            "local",
            "nel",
            "must sit in seeds/value_sets/nel/renal/",
        ),
        ("seeds/value_sets/nel/renal", "nel.renal.x", "other", "nel", "provenance must be one of"),
    ],
)
def test_value_set_folder_provenance_and_owner(project, folder, vid, provenance, owner, needle):
    _value_set(project, folder, vid, provenance, owner)
    errors = _errors(project)
    assert any(needle in e for e in errors), errors


@pytest.mark.parametrize(
    "old,new,needle",
    [
        ("    config:\n", "    tests: [unique]\n    config:\n", "seed keys not allowed"),
        (
            "      meta:\n",
            "      post_hook: grant select on x to role y\n      meta:\n",
            "may hold only 'meta'",
        ),
        ("          id:", "          extra: 1\n          id:", "not allowed ['extra']"),
        ("code_system: snomed", "code_system: read2", "code_system must be one of"),
        ("id: qof.diabetes_dx", "id: Qof", "dotted snake_case"),
        ("id: qof.diabetes_dx", "id: qof.diabetes_other", "must be named 'vs_qof_diabetes_other'"),
        ('{version: "1", source:', '{version: "1 x", source:', "each version needs"),
        ("description:", "description: \"{{ env_var('X') }}\"\n    x:", "Jinja"),
        ("seeds:\n", "sources: []\nseeds:\n", "holds only 'version' and 'seeds'"),
        ("        value_set:\n", "        dp: {}\n        value_set:\n", "holds only a 'value_set' block"),
    ],
)
def test_value_set_yaml_shape_is_strict(project, old, new, needle):
    _edit(project / f"{VS}/vs_qof_diabetes_dx.yml", old, new)
    errors = _errors(project)
    assert any(needle in e for e in errors), errors


def test_two_seeds_in_one_file_are_rejected(project):
    yml = project / f"{VS}/vs_qof_diabetes_dx.yml"
    yml.write_text(yml.read_text() + "  - name: other\n")
    assert any("exactly one seed" in e for e in _errors(project))


@pytest.mark.parametrize(
    "csv,needle",
    [
        ("version,code\n1,44054006\n", "header must be exactly"),
        ("value_set_version,code\n1,44054006\n1,44054006\n", "duplicate rows"),
        ("value_set_version,code\n1,44054006\n2,1\n", "versions in the CSV"),
        ("value_set_version,code\n1,\n", "needs a version and a code"),
    ],
)
def test_value_set_csv_is_checked(project, csv, needle):
    (project / f"{VS}/vs_qof_diabetes_dx.csv").write_text(csv)
    errors = _errors(project)
    assert any(needle in e for e in errors), errors


def test_unpaired_and_foreign_files_are_rejected(project):
    (project / f"{VS}/vs_qof_diabetes_dx.csv").unlink()
    (project / f"{VS}/notes.txt").write_text("x")
    errors = _errors(project)
    assert any("needs both a .csv and a .yml" in e for e in errors), errors
    assert any("only .csv and .yml" in e for e in errors), errors


def test_duplicate_value_set_ids_are_rejected(project):
    _value_set(project, "seeds/value_sets/lds/qof/more", "qof.diabetes_dx", "national", "lds")
    errors = _errors(project)
    assert any("already defined" in e for e in errors), errors


def test_generate_refuses_broken_value_sets(project):
    (project / f"{VS}/vs_qof_diabetes_dx.csv").write_text("bad\n")
    assert main(["generate", "--project-dir", str(project)]) == 1


# --------------------------------------------------------------------------- ownership and immutability
def test_value_set_paths_have_owners():
    assert classify("seeds/value_sets/lds/qof/vs_qof_diabetes_dx.csv") == "owner:lds"
    assert classify("seeds/value_sets/nel/renal/vs_nel_renal_x.csv") == "owner:nel"
    assert classify("seeds/expected/expected_register_all.csv") == "platform"


def _git_project(project: Path):
    def git(*args):
        subprocess.run(["git", *args], cwd=project, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("checkout", "-q", "-b", "dp/lds/codes")
    return git


def test_a_pinned_version_may_not_change(project, capsys):
    git = _git_project(project)
    csv = project / f"{VS}/vs_qof_diabetes_dx.csv"
    csv.write_text(csv.read_text() + "1,999999\n")
    git("commit", "-qam", "edit pinned version")
    assert main(["scope", "--project-dir", str(project), "--base", "main"]) == 1
    out = capsys.readouterr().out
    assert "qof.diabetes.gp v1" in out and "value set" in out, out


def test_a_new_version_may_be_added(project, capsys):
    git = _git_project(project)
    csv = project / f"{VS}/vs_qof_diabetes_dx.csv"
    csv.write_text(csv.read_text() + "2,44054006\n2,999999\n")
    yml = project / f"{VS}/vs_qof_diabetes_dx.yml"
    _edit(
        yml,
        '            - {version: "1"',
        '            - {version: "2", source: "synthetic v2"}\n            - {version: "1"',
    )
    git("commit", "-qam", "add version 2")
    assert main(["scope", "--project-dir", str(project), "--base", "main"]) == 0, capsys.readouterr().out
    assert _errors(project) == []


# --------------------------------------------------------------------------- owners and definition authority
def test_a_value_set_owner_is_an_organisation(project):
    _value_set(project, "seeds/value_sets/acme/renal", "acme.renal.x", "local", "acme")
    errors = _errors(project)
    assert any("owner 'acme' is not an organisation" in e for e in errors), errors


def test_a_national_value_set_names_its_national_body(project):
    _value_set(project, "seeds/value_sets/nel/renal", "nel.renal.x", "national", "nel")
    errors = _errors(project)
    assert any("provenance 'national' does not match its definition authority 'nel'" in e for e in errors), (
        errors
    )
    shutil.rmtree(project / "seeds/value_sets/nel/renal")
    _value_set(
        project,
        "seeds/value_sets/nel/renal",
        "nel.renal.x",
        "national",
        "nel",
        extra="          definition_authority: nhs_england\n",
    )
    assert not [e for e in _errors(project) if "nel.renal.x" in e or "vs_nel_renal_x" in e]


def test_the_qof_value_sets_name_nhs_england():
    sets, errors = load_value_sets(ROOT)
    assert errors == []
    by_id = {s.id: s for s in sets}
    assert by_id["qof.diabetes_dx"].definition_authority == "nhs_england"
    assert by_id["lifestyle.smoking_current"].definition_authority == "lds"

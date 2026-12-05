"""Guards on partner-authored definitions: file allowlist, forbidden constructs, undeclared reads.

Partner SQL runs in LDS's Snowflake account, so these checks reject anything a definition does not
need. They are a second line of defence behind the least-privilege build role (docs/checks.md).
"""

import shutil
from pathlib import Path

import pytest

from dpengine.guards import check_file_allowlist, check_sql_text, check_yaml_doc
from dpengine.validate import validate_project

ROOT = Path(__file__).resolve().parents[2]
NEL = "models/definitions/local/nel/segmentation/nel_segmentation_diabetes_frequent_ae"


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


def _sql(body: str) -> list[str]:
    return check_sql_text("x.sql", body)


# --------------------------------------------------------------------------- the example is clean
def test_example_definitions_pass_every_guard():
    assert validate_project(ROOT) == []


# --------------------------------------------------------------------------- file allowlist
@pytest.mark.parametrize(
    "rel",
    [
        f"{NEL}/setup.py",
        f"{NEL}/notes.txt",
        f"{NEL}/extra.yaml",  # .yml only, one spelling
        f"{NEL}/data.csv",  # csv only as a unit-test fixture
        "models/definitions/local/nel/stray.sql",  # a model with no meta.dp definition
        "data/real_extract.csv",  # data/ holds synthetic data only
    ],
)
def test_file_outside_the_allowlist_is_rejected(project, rel):
    path = project / rel
    path.write_text("select 1 as x\n")
    errors = validate_project(project)
    assert any(rel in e for e in errors), errors


def test_fixture_csv_and_readme_are_allowed(project):
    (project / NEL / "fixtures").mkdir()
    (project / NEL / "fixtures" / "given_register.csv").write_text("entity_key\np1\n")
    (project / NEL / "README.md").write_text("# notes\n")
    assert validate_project(project) == []


def test_allowlist_reports_sql_with_no_definition(project):
    errors = check_file_allowlist(project, model_names=set())
    assert any("nel_segmentation_diabetes_frequent_ae.sql" in e for e in errors), errors


# --------------------------------------------------------------------------- jinja constructs
@pytest.mark.parametrize(
    "snippet",
    [
        "{% set r = run_query('select 1') %}",
        "{% call statement('x') %}select 1{% endcall %}",
        "{% do adapter.drop_relation(this) %}",
        "{{ config(materialized='incremental', post_hook='grant select on x to role y') }}",
        "{{ env_var('SNOWFLAKE_PASSWORD') }}",
        "{% macro sneaky() %}select 1{% endmacro %}",
        "{{ api.Relation.create(database='olids', schema='raw', identifier='patient') }}",
        "{% if target.name == 'prod' %}select 1{% endif %}",
        "{{ graph.nodes }}",
        "{{ ''.__class__ }}",
        "{{ var('dp_key_salt') }}",  # only allow-listed vars
        "{{ var(some_name) }}",  # var name must be a literal
        "-- {{ run_query('drop table x') }}",  # jinja in a SQL comment still runs
    ],
)
def test_forbidden_jinja_is_rejected(snippet):
    assert _sql(f"select 1 as x\n{snippet}\n"), snippet


def test_allowed_jinja_passes():
    body = (
        "{% set as_of = \"cast('\" ~ var('dp_as_of_date') ~ \"' as date)\" %}\n"
        "with a as (select id from {{ source('olids', 'observation') }})\n"
        "select {{ dp_key(\"'x.y'\", 'id') }} as k, {{ dbt.dateadd('year', -1, as_of) }} as d\n"
        "from a\n"
        "{% if 1 == 1 %}where 1 = 1{% endif %}\n"
    )
    assert _sql(body) == []


def test_words_inside_jinja_strings_are_not_constructs():
    assert _sql("select {{ dp_key(\"'config'\", 'target_entity_key') }} as k from {{ ref('m') }}") == []


# --------------------------------------------------------------------------- SQL statements
@pytest.mark.parametrize(
    "body",
    [
        "select 1 as x; drop table olids.observation",
        "create table x as select 1 as y",
        "grant select on table x to role y",
        "insert into x select 1",
        "delete from x",
        "merge into x using y on 1 = 1 when matched then delete",
        "copy into @stage from x",
        "call system$something()",
        "execute immediate 'select 1'",
    ],
)
def test_statements_other_than_a_single_select_are_rejected(body):
    assert _sql(body), body


def test_keywords_in_comments_and_strings_are_ignored():
    body = (
        "-- drop table x; grant all\n/* create table */\nselect 'delete; insert' as note from {{ ref('m') }}"
    )
    assert _sql(body) == []


# --------------------------------------------------------------------------- undeclared reads
@pytest.mark.parametrize(
    "body",
    [
        "select * from olids.raw.patient",
        "select * from patient",
        "select o.id from {{ source('olids', 'observation') }} as o inner join lds.reference.secret as s on 1 = 1",
        "select * from {{ ref('m') }} as a, olids.raw.patient as b",  # comma join
        "select * from table(identifier('olids.raw.patient'))",
        "select * from identifier('olids.raw.patient')",
        'select * from "OLIDS"."RAW"."PATIENT"',
        "with a as (select 1 as x) select * from a left join olids.raw.patient as p on 1 = 1",
    ],
)
def test_reading_anything_but_source_ref_or_a_cte_is_rejected(body):
    assert _sql(body), body


def test_ctes_subqueries_and_function_from_are_allowed():
    body = (
        "with recursive a as (select id, extract(year from d) as y from {{ source('s', 't') }}),\n"
        "b as (select trim(both ' ' from y) as y, substring(y from 2 for 1) as z from a)\n"
        "select (select min(b.y) from b where b.y is distinct from a.y) as m\n"
        "from a\n"
        "inner join (select * from b) as bb on a.id = bb.y\n"
        "cross join lateral (select 1 as one) as l\n"
        "left join unnest([1, 2]) as u on true"
    )
    assert _sql(body) == [], _sql(body)


def test_generated_convergence_body_is_allowed():
    body = "-- GENERATED by dpengine.\n{{ dp_converge_status(definition_id='a.b', components=[]) }}\n"
    assert _sql(body) == []


# --------------------------------------------------------------------------- properties YAML
@pytest.mark.parametrize(
    "doc,needle",
    [
        ({"version": 2, "sources": [{"name": "olids"}]}, "sources"),
        ({"version": 2, "macros": [{"name": "m"}]}, "macros"),
        ({"models": [{"name": "m", "config": {"post_hook": "grant ..."}}]}, "post_hook"),
        ({"models": [{"name": "m", "config": {"materialized": "incremental"}}]}, "materialized"),
        ({"models": [{"name": "m", "config": {"schema": "public"}}]}, "schema"),
        ({"models": [{"name": "m", "post-hook": "grant ..."}]}, "post-hook"),
        (
            {
                "unit_tests": [
                    {"name": "t", "given": [{"input": "ref('m')", "format": "sql", "rows": "select 1"}]}
                ]
            },
            "format: sql",
        ),
    ],
)
def test_yaml_outside_the_definition_shape_is_rejected(doc, needle):
    errors = check_yaml_doc("x.yml", doc)
    assert any(needle in e for e in errors), errors


def test_yaml_with_unit_tests_and_column_tests_is_allowed():
    doc = {
        "version": 2,
        "models": [
            {
                "name": "m",
                "description": "d",
                "config": {"contract": {"enforced": True}, "group": "icb_nel", "meta": {}, "tags": ["x"]},
                "columns": [{"name": "c", "data_type": "varchar", "data_tests": ["not_null"]}],
            }
        ],
        "unit_tests": [
            {
                "name": "t",
                "model": "m",
                "given": [{"input": "ref('a')", "format": "csv", "rows": "id\n1"}],
                "expect": {"rows": [{"id": 1}]},
            }
        ],
    }
    assert check_yaml_doc("x.yml", doc) == []


def test_forbidden_sql_in_a_definition_fails_validate(project):
    sql = project / NEL / "nel_segmentation_diabetes_frequent_ae.sql"
    sql.write_text(sql.read_text() + "\n{{ env_var('SNOWFLAKE_PASSWORD') }}\n")
    errors = validate_project(project)
    assert any("env_var" in e for e in errors), errors


@pytest.mark.parametrize(
    "type_", ["status", "measurement", "relational", "accounting", "constellation", "convergence"]
)
def test_scaffolded_definitions_pass_the_guards(project, type_):
    from dpengine.scaffold import new_definition

    new_definition(project, type_=type_, klass="local", owner="nel", id_=f"nel.trial.try_{type_}")
    # The only errors left are the scaffold's change.me placeholders, which the author replaces.
    errors = [e for e in validate_project(project) if "change.me" not in e]
    assert errors == []


@pytest.mark.parametrize(
    "text",
    [
        "    description: \"{{ env_var('SNOWFLAKE_PASSWORD') }}\"\n",
        '    description: "{% set x = 1 %}"\n',
    ],
)
def test_jinja_in_definition_yaml_is_rejected(project, text):
    yml = project / NEL / "nel_segmentation_diabetes_frequent_ae.yml"
    lines = yml.read_text().splitlines(keepends=True)
    i = next(n for n, line in enumerate(lines) if line.strip().startswith("- name:"))
    lines.insert(i + 1, text)
    yml.write_text("".join(lines))
    errors = validate_project(project)
    assert any("Jinja" in e for e in errors), errors

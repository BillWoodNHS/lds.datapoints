"""Row identity (PR 11 review): `data_point_key` names the same point in every version of an id, so
the key with `definition_version` identifies a row. Production builds one released version per id,
so there the key alone is unique. Generated dbt tests hold both."""

from pathlib import Path

from dpengine.generate import BASE_TYPES, render_all, render_key_tests

ROOT = Path(__file__).resolve().parents[2]


def test_each_canonical_table_gets_a_key_test():
    tests = render_key_tests()
    for t in BASE_TYPES:
        uat = tests[f"test_dp_canonical_{t}_uat__key_unique.sql"]
        assert f"ref('dp_canonical_{t}_uat')" in uat
        assert "group by data_point_key, definition_version" in uat
        prod = tests[f"test_dp_canonical_{t}__key_unique.sql"]
        assert f"ref('dp_canonical_{t}')" in prod
        assert "group by data_point_key\n" in prod  # the key alone: one released version per id


def test_key_tests_are_written_by_generate():
    out = render_all(ROOT)
    assert ROOT / "tests/generated/test_dp_canonical_measurement_uat__key_unique.sql" in out

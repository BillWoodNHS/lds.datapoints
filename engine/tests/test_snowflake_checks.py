"""The Snowflake check scripts (scripts/snowflake-checks/) stay valid SQL and give the answer they
state, on DuckDB. Whether Snowflake accepts them is checked by hand (docs/known-gaps.md)."""

from pathlib import Path

import duckdb  # pinned in requirements.txt, with dbt-duckdb

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/snowflake-checks/use_filter_exists_in_or.sql"


def _statements(path: Path) -> list[str]:
    lines = [x for x in path.read_text().splitlines() if not x.lstrip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def test_use_filter_check_gives_the_same_rows_both_ways():
    first, second = _statements(SCRIPT)
    con = duckdb.connect()
    expected = [("s1", "a", 1), ("s2", "a", 1), ("s2", "b", 1)]
    assert con.execute(first).fetchall() == expected
    assert con.execute(second).fetchall() == expected

#!/usr/bin/env bash
# The incremental hook for accounting (docs/design/accounting-at-scale.md), built twice on DuckDB:
#   1. as of 2025-06-01, with only the ECDS rows loaded before then;
#   2. as of the project's as-of date, with every row: later loads, a late attendance (p5, dated
#      2025-12-20, loaded 2026-11-01) and p27's window ending between the two as-of dates.
# The second build of urgent_care.ae_attendances_12m v2 is incremental. Its periods must equal v1's,
# built in full (tests/test_accounting_incremental_agrees.sql), and its own model must hold only the
# rows loaded after the first build's last load. Uses its own database: target/incremental.duckdb.
set -euo pipefail
cd "$(dirname "$0")/.."

DBT="dbt --no-send-anonymous-usage-stats"
export DP_DUCKDB_PATH=target/incremental.duckdb
FULL=data/synthetic/ecds/attendances.csv
PART=target/incremental_attendances.csv
CUTOFF="2025-06-01"
mkdir -p target
rm -f "$DP_DUCKDB_PATH" "$PART"

# the rows loaded before the cutoff (loaded_at is the 4th column)
awk -F, -v c="$CUTOFF" 'NR == 1 || $4 < c' "$FULL" > "$PART"
last_load=$(awk -F, 'NR > 1 { print $4 }' "$PART" | sort | tail -1)
expected_delta=$(awk -F, -v l="$last_load" 'NR > 1 && $4 > l' "$FULL" | wc -l | tr -d ' ')

echo "== build 1: as of $CUTOFF, rows loaded before it (last load $last_load)"
$DBT run --profiles-dir . --target dev -s +urgent_care_ae_attendances_12m_v2__periods \
  --vars "{dp_as_of_date: '$CUTOFF', dp_ecds_attendances_csv: '$PART'}"

echo "== build 2: incremental, every row, the project's as-of date"
$DBT build --profiles-dir . --target dev --indirect-selection empty \
  -s +urgent_care_ae_attendances_12m_v2__periods +urgent_care_ae_attendances_12m__periods \
     test_accounting_incremental_agrees

delta=$(python3 - <<'PY'
import duckdb
con = duckdb.connect("target/incremental.duckdb", read_only=True)
schema = con.execute(
    "select table_schema from information_schema.tables where table_name = 'urgent_care_ae_attendances_12m_v2'"
).fetchone()[0]
print(con.execute(f'select count(*) from "{schema}".urgent_care_ae_attendances_12m_v2').fetchone()[0])
PY
)
if [ "$delta" != "$expected_delta" ]; then
  echo "FAIL: the second build read $delta rows; expected only the $expected_delta loaded after $last_load" >&2
  exit 1
fi
echo "OK: the second build read $delta new rows, and its periods equal the full build's"

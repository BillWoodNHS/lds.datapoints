#!/usr/bin/env bash
# The incremental hook for accounting (docs/design/accounting-at-scale.md), built five times on DuckDB
# in its own database (target/incremental.duckdb). urgent_care.ae_attendances_12m v2 is incremental;
# v1, built in full each time, is what it must equal (tests/test_accounting_incremental_agrees.sql).
#   1. as of 2025-06-01, with only the ECDS rows loaded before then;
#   2. every row, but only the definition and its event store: as if the periods build had failed.
#      The definition must read only the rows loaded at or after build 1's last load;
#   3. the periods, as of the project's as-of date: the store's new rows from build 2, among them late
#      attendances for patients that already had periods (p6, dated 2025-03-01, loaded 2026-10-15; p25,
#      dated 2023-08-01, loaded 2026-10-20, whose window closed before either as-of date, so only the
#      store's new rows find it), and windows ending between the two as-of dates for patients with no
#      new rows (p2, p27);
#   4. as of 2025-06-01 again: the as-of date moves back, and patients whose events are all later
#      (p1, p5, p7) must lose every period;
#   5. p2's attendances deleted from the source: a full refresh of the definition and its store (the
#      store refuses one alone), then the periods incrementally: p2, which still has periods after
#      build 4, must lose them.
set -euo pipefail
cd "$(dirname "$0")/.."

DBT="dbt --no-send-anonymous-usage-stats"
export DP_DUCKDB_PATH=target/incremental.duckdb
FULL=data/synthetic/ecds/attendances.csv
PART=target/incremental_attendances.csv
DELETED=target/incremental_attendances_without_p2.csv
CUTOFF="2025-06-01"
V2=urgent_care_ae_attendances_12m_v2
mkdir -p target
rm -f "$DP_DUCKDB_PATH" "$PART" "$DELETED"

# the rows loaded before the cutoff (loaded_at is the 4th column)
awk -F, -v c="$CUTOFF" 'NR == 1 || $4 < c' "$FULL" > "$PART"
awk -F, 'NR == 1 || $2 != "p2"' "$FULL" > "$DELETED"
last_load=$(awk -F, 'NR > 1 { print $4 }' "$PART" | sort | tail -1)
expected_delta=$(awk -F, -v l="$last_load" 'NR > 1 && $4 >= l' "$FULL" | wc -l | tr -d ' ')

compare() {  # the agreement test, with v1 rebuilt in full for the same as-of date
  $DBT build --profiles-dir . --target dev --indirect-selection empty \
    -s "+${V2}__periods" +urgent_care_ae_attendances_12m__periods test_accounting_incremental_agrees "$@"
}

echo "== build 1: as of $CUTOFF, rows loaded before it (last load $last_load)"
$DBT run --profiles-dir . --target dev -s "+${V2}__periods" \
  --vars "{dp_as_of_date: '$CUTOFF', dp_ecds_attendances_csv: '$PART'}"

echo "== build 2: every row, the definition and its store only"
$DBT run --profiles-dir . --target dev -s "+${V2}__events"
delta=$(python3 - "$V2" <<'PY'
import sys
import duckdb
con = duckdb.connect("target/incremental.duckdb", read_only=True)
name = sys.argv[1]
schema = con.execute(
    "select table_schema from information_schema.tables where table_name = ?", [name]
).fetchone()[0]
print(con.execute(f'select count(*) from "{schema}"."{name}"').fetchone()[0])
PY
)
if [ "$delta" != "$expected_delta" ]; then
  echo "FAIL: build 2 read $delta rows; expected the $expected_delta loaded at or after $last_load" >&2
  exit 1
fi

echo "== build 3: the periods, incrementally, as of the project's as-of date"
compare

echo "== build 4: the as-of date moves back to $CUTOFF"
compare --vars "{dp_as_of_date: '$CUTOFF'}"

echo "== build 5: p2 deleted from the source; the definition and store refreshed, the periods incremental"
$DBT run --profiles-dir . --target dev --full-refresh -s "$V2" "${V2}__events" \
  --vars "{dp_ecds_attendances_csv: '$DELETED'}"
compare --vars "{dp_ecds_attendances_csv: '$DELETED'}"

echo "OK: build 2 read $delta rows; builds 3, 4 and 5 equal full builds"

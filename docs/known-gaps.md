# Known gaps and choices made in v0

Verified on DuckDB with synthetic data: validation, generation, full `dbt build`, expected convergence results, departure closure, opt-outs.

NOT verified: anything on Snowflake (profiles, secure views, `CURRENT_ACCOUNT()` lookup, `listagg`, date functions, contract type mapping), the Azure DevOps and GitHub pipelines, the custom partner-quorum check (not built).

Choices made that need a decision:
1. Visibility bound date per type (contracts.yml): status uses `presumed_start`, measurement `measured_at`, relational `start_date`, accounting `window_end`, constellation `valid_from`. A point is visible when that date is on or before the end of the patient's relationship to the commissioner.
2. Departure closure uses the LAST departure (maximum end date of the relationship), for status points only.
3. `lineage_evidence` is not exposed in presented views.
4. Per-subscriber key remap is a salted-hash placeholder (`dp_remap_key`), not the production mapping.
5. Convergence lineage lists every component period that overlaps an output period, including ones not needed to establish it.
6. The PMI is built from canonical (not per-subscriber); a presented PMI overlay is not built.
7. Research (SDE) account entitlement is not modelled.
8. Subscriber commissioner ids and account names are placeholders.
9. Accounting window anchor (`dp_as_of_date`) and as-known reproducibility are open decisions.

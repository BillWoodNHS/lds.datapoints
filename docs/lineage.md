# Lineage

Every row carries `lineage_evidence`: a JSON array of evidence sets, each an array of `{"ref": <table or definition id>, "keys": [...]}`.
- Several sets = alternatives, any one suffices (for example convergence any_of: one set per component period).
- One set with several items = a conjunction, all needed (all_of, min_n, constellations).
- Periods the engine resolves (`mode: assertions`, `pooled`) carry one evidence set per assertion behind the period, with the source record keys: the record that started it, the records that confirmed it, and same-day records that lost the tie. Ignored assertions are not in it; they are in `dp_quality_flags`.
- Converged (`any_of`, `all_of`, `min_n`) and constellation rows reference component data point keys; resolve to source records through the components' own lineage.
- v1 applies no source-based filtering to converged points (IG decision on publication-based allocation is deferred).
- Lineage is not exposed in the presented views in v0.

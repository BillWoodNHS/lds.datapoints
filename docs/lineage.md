# Lineage

Every row carries `lineage_evidence`: a JSON array of evidence sets, each an array of `{"ref": <table or definition id>, "keys": [...]}`.
- Several sets = alternatives, any one suffices (for example convergence any_of: one set per component period).
- One set with several items = a conjunction, all needed (all_of, min_n, constellations).
- Converged and constellation rows reference component data point keys; resolve to source records through the components' own lineage.
- v1 applies no source-based filtering to converged points (IG decision on publication-based allocation is deferred).
- Lineage is not exposed in the presented views in v0.

# Contributing

1. Raise an issue using the "Propose a data point definition" form.
2. Branch, then scaffold: `dpengine new-definition --type status --class local --owner <icb> --id <icb>.<name>`.
3. Write the SQL (sources via `source()`, other data points via `ref()`), fill in `meta.dp`.
4. `dpengine generate && dpengine validate && dbt build --profiles-dir .`
5. Open a PR. Stage starts at `uat`. Promotion to `local` or `certified` is a separate reviewed change.
6. Changing the rules of an existing definition: add a new version (new model, `_vN`), and attach the old-versus-new comparison.

Review: local definitions need the owning ICB team and LDS engineering; certified definitions need every partner team (partner-quorum). See `docs/governance-setup.md`.

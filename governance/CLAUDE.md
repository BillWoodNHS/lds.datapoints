# governance/: notes for agents

- `subscriptions/<subscriber>.yml` belongs to that subscriber alone. Change only the file of the
  subscriber you are working for. It may exclude any phenotype (R37); the exclusion hides only that
  phenotype's rows for that subscriber (R40), checked by `tests/test_optout_hides_only_its_phenotype.sql`. Its `subscriber:` must be the
  file's own name (`validate` fails otherwise): CODEOWNERS protects the file by its name.
- `organisations.yml` lists partner organisations (owners and authority holders, R34);
  `subscribers.yml` the organisations that receive data, their cut, key set and permitted uses (R35, R39, OQ50);
  `authorities.yml` the approving authorities. Codes and team names are placeholders.
- `platform.yml` holds `death_point`, `definition_levels` (the provenance each kind of organisation
  implies as a definition authority), the minimum record, citation values and approved uses
  (placeholders in `docs/placeholders.md`).
- `subscribers.yml` and `quorum.yml` are platform files (LDS data engineering). Their account
  names, commissioner ids and team names are placeholders (`docs/placeholders.md`): do not replace
  them with real values without the owner's sign-off, and never with real Snowflake account
  identifiers while the repository is public.
- After any change here, run `make generate` (opt-outs and subscribers are generated into
  `models/generated/`), then `make check` and `make build-sel`.
- `amendments.yml` (platform, LDS) is the one way to change a frozen phenotype version in place (R41,
  R42): `agreed_by` must name every authority that approved the version, and the amendment is merged
  in its own pull request before the change it allows. Never add one to get a check to pass.

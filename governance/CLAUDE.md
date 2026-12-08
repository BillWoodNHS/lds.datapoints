# governance/: notes for agents

- `subscriptions/<icb>.yml` belongs to that ICB alone. Change only the file of the ICB you are
  working for, and only to exclude phenotypes **owned by another ICB**; phenotypes LDS owns for
  every subscriber cannot be excluded (`dpengine validate` and a dbt test check both).
- `platform.yml` holds `death_point` and `provenance_owners` (which owners may hold which OLAF
  provenance; placeholders in `docs/placeholders.md`).
- `subscribers.yml` and `quorum.yml` are platform files (LDS data engineering). Their account
  names, commissioner ids and team names are placeholders (`docs/placeholders.md`): do not replace
  them with real values without the owner's sign-off, and never with real Snowflake account
  identifiers while the repository is public.
- After any change here, run `make generate` (opt-outs and subscribers are generated into
  `models/generated/`), then `make check` and `make build-sel`.

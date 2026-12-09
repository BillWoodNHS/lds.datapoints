# Value sets (interim)

Code lists that definitions read with `{{ dp_value_set('<id>') }}`, pinned in
`meta.dp.terminology`. They are seeds until the ontology project supplies value sets as a source
(docs/design/structure-and-value-sets.md, section 4); definitions will not change when it does.

- `seeds/value_sets/lds/<domain>/vs_<id_underscored>.{csv,yml}`: owned by `lds`, usable by everyone.
- `seeds/value_sets/<org>/<domain>/vs_<id_underscored>.{csv,yml}`: one partner organisation's own,
  usable only by its phenotypes.
- A value set is an OLAF cluster: its metadata carries `provenance` (national, london, local) as
  well as `owner`, and `definition_authority` when another body is responsible for the list (the QOF
  clusters name `nhs_england`). The provenance must match that body's kind, as for phenotypes.
- The CSV holds `value_set_version,code`, codes only (no descriptions: licensing, OQ28).
- A version pinned by a released phenotype never changes: add a new version and move the pin.

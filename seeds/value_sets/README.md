# Value sets (interim)

Code lists that definitions read with `{{ dp_value_set('<id>') }}`, pinned in
`meta.dp.terminology`. They are seeds until the ontology project supplies value sets as a source
(docs/design/structure-and-value-sets.md, section 4); definitions will not change when it does.

- `seeds/value_sets/certified/<domain>/vs_<id_underscored>.{csv,yml}`: certified, owned by `lds`.
- `seeds/value_sets/local/<icb>/<domain>/vs_<id_underscored>.{csv,yml}`: one ICB's own, usable only by its local
  definitions.
- The CSV holds `value_set_version,code`, codes only (no descriptions: licensing, OQ28).
- A version pinned by an active definition never changes: add a new version and move the pin.

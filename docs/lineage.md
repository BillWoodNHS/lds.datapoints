# Lineage

**In plain English.** Every data point can say which records it came from, so anyone checking a
number can trace it back to the GP observation, hospital spell or other data point behind it.
Some points rest on any one of several records (the register says "diabetes" if any source does);
others need several records together (both conditions in a constellation). Lineage records both.

**Technically.** Every row carries `lineage_evidence`: a JSON array of **evidence sets**, each an
array of items `{"ref": <source table or phenotype id>, "keys": [...]}`.

- **Several sets are alternatives**: any one is enough (convergence `any_of`: one set per component
  period; a resolved status period: one set per assertion behind it).
- **Several items in one set are a conjunction**: all are needed (`all_of`, `min_n`,
  constellations).
- `dp_lineage_json()` builds the aggregated form in a definition's SQL.

```mermaid
flowchart LR
  R[qof.diabetes.register row<br/>p2, from 2019-01-15] -->|set 1| S[qof.diabetes.sus row]
  R -->|set 2| G[qof.diabetes.gp row]
  R -->|set 3| C[qof.diabetes.css row]
  S --> S1[sus.apc_spells s1, s3]
  G --> G1[olids.observation o2]
  C --> C1[css.contacts c2]
```

## 🧪 Worked examples (from the seeds)

A component, `qof.diabetes.sus`, p2: one set, the two spells that together evidence it.

```json
[[{"ref": "sus.apc_spells", "keys": ["s1", "s3"]}]]
```

A convergence, `qof.diabetes.register` (`any_of`), p2: three alternative sets, each a component's
`data_point_key`. Follow a key to that component's row, and its lineage, to reach the source records.

```json
[[{"ref": "qof.diabetes.sus", "keys": ["42062ec0ffe8150870993b267e4fd37f"]}],
 [{"ref": "qof.diabetes.gp",  "keys": ["82ab0e89177db48a7b260e91e525cfb4"]}],
 [{"ref": "qof.diabetes.css", "keys": ["34705be51c7ffb6bb9e3f9c26456d056"]}]]
```

A resolved status period, `lifestyle.smoking.gp` v1, p16, ex-smoker 2013-01-01 to 2015-12-31: one
set per assertion behind the period. `o-s16d` and `o-s16e` are the ex-smoker records; `o-s16f` and
`o-s16g` are the 2015 "never smoked" records, **remapped** to ex-smoker by group version 1.

```json
[[{"ref": "olids.observation", "keys": ["o-s16d"]}],
 [{"ref": "olids.observation", "keys": ["o-s16e"]}],
 [{"ref": "olids.observation", "keys": ["o-s16f"]}],
 [{"ref": "olids.observation", "keys": ["o-s16g"]}]]
```

In v2, which **ignores** those records, the set holds only `o-s16d` and `o-s16e`. Ignored records
are never in lineage; they are in `dp_quality_flags`, with their own lineage and the rule that
fired.

## 🔗 What the engine puts in lineage

- Periods the engine resolves (`mode: assertions`, `rule: pooled`): one evidence set per assertion
  behind the period: the record that started it, the records that confirmed it, and same-day
  records that lost the tie. Ignored and not-reopened assertions are not in it.
- Converged (`any_of`, `all_of`, `min_n`) and constellation rows: component data point keys.
  `ref` names the component by id, without a version, and a data point keeps its key in every
  version of its id (R57). To resolve a key, read the version the converging row's own definition
  pins: the convergence's `components` (`{id, version}`), or the version a constellation `ref()`s.
  That version is fixed for a given `definition_version` of the reader (stage E), so a key and the
  reader's version always lead to one row.
- v1 applies no source-based filtering to converged points (the IG decision on publication-based
  allocation is deferred: OQ82).
- Lineage is not exposed in the presented views in v0 ([known-gaps.md](known-gaps.md)).

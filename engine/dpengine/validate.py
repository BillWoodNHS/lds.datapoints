"""Validation of definitions, governance files and (optionally) the dbt manifest."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from jsonschema import Draft202012Validator

from . import assurance, contracts, guards, record
from .generate import (
    PHENOTYPES_DIR,
    PMI_COLUMNS,
    hand_written_view_files,
    planned_views,
    pmi_filled_columns,
    removed_production_views,
)
from .organisations import check_subscribers, load_organisations
from .registry import (
    CONVERGENCE_DIR,
    MAY_READ,
    SHARED_OWNER,
    Definition,
    ender_pins,
    find,
    input_pins,
    load_definitions,
    load_platform,
    load_subscribers,
    load_subscriptions,
    read_subscription,
)
from .status_groups import group_warnings, load_status_groups
from .value_sets import check_definitions as check_value_set_use
from .value_sets import load_value_sets

_SCHEMA = json.loads(Path(__file__).with_name("dp_meta.schema.json").read_text())
_VALIDATOR = Draft202012Validator(_SCHEMA)

# The incremental hook (docs/design/accounting-at-scale.md). Read with comments and string literals
# blanked: dp_since( anywhere inside {{ }} or {% %}; the column it bounds; roll-ups of any form.
_SQL_COMMENT_RE = re.compile(r"\{#.*?#\}|--[^\n]*|/\*.*?\*/", re.DOTALL)
_SQL_STRING_RE = re.compile(r"'(?:[^']|'')*'")
_DP_SINCE_RE = re.compile(r"\{[{%][^}]*\bdp_since\s*\(", re.DOTALL)
_HOOK_RE = re.compile(r"([\w.]+)\s*(>=|>)\s*\{\{-?\s*dp_since\s*\(\s*\)[^}]*\}\}")
_ROLL_UP_RE = re.compile(
    r"\bgroup\s+by\b|\bselect\s+distinct\b|\bqualify\b|\bhaving\b|\bover\s*\(|\bdp_lineage_json\s*\(",
    re.IGNORECASE,
)
_REF_RE = re.compile(r"\bref\(\s*['\"]([^'\"]+)['\"]\s*\)")


def _sql_code(d: Definition) -> str:
    """The definition's SQL without comments, and with string literals blanked."""
    if not d.sql_path.exists():
        return ""
    text = _SQL_COMMENT_RE.sub(" ", d.sql_path.read_text())
    out, last = [], 0  # blank string literals outside Jinja only: ref('x') keeps its name
    for m in _SQL_STRING_RE.finditer(text):
        inside_jinja = text.rfind("{{", 0, m.start()) > text.rfind("}}", 0, m.start())
        out.append(text[last : m.start()] + (m.group(0) if inside_jinja else "''"))
        last = m.end()
    return "".join(out) + text[last:]


def _check_pmi(d: Definition, where: str) -> list[str]:
    """`pmi` (stage F5, R51): columns of the latest shape or declared attributes, each once; a
    relational phenotype only with one target per source on any date (R59); not a hidden one (it is
    not presented)."""
    if not d.pmi_promote:
        return []
    errs = []
    if d.output_type == "relational" and not d.has_one_target:
        errs.append(
            f"{where}: pmi: a relational phenotype is promoted only with one target per source on any "
            f"date (relationship.cardinality one_to_one or many_to_one), not {d.cardinality} (R59)"
        )
    if d.visibility == "hidden":
        errs.append(f"{where}: pmi: a hidden phenotype is not presented, so it is not promoted")
    filled = pmi_filled_columns(d.output_type)
    allowed = filled + [a["name"] for a in d.attributes]
    for c in d.pmi_columns:
        if c in PMI_COLUMNS and c not in filled:
            errs.append(
                f"{where}: pmi.columns '{c}': a {d.output_type} PMI column never fills it (use {filled})"
            )
        elif c not in allowed:
            errs.append(f"{where}: pmi.columns '{c}' is not one of {allowed}")
    dupes = sorted({c for c in d.pmi_columns if d.pmi_columns.count(c) > 1})
    if dupes:
        errs.append(f"{where}: pmi.columns lists {dupes} more than once")
    return errs


def _check_incremental(d: Definition, where: str) -> list[str]:
    """The flag and the hook together, only on accounting; one row per source record; the hook
    inclusive, on the column that gives lds_first_seen (dp_since() is the newest stored)."""
    code = _sql_code(d)
    uses_since = _DP_SINCE_RE.search(code) is not None
    if uses_since and d.type != "accounting":
        return [f"{where}: dp_since() is only for accounting phenotypes (accounting.incremental: true)"]
    if uses_since and d.accounting.get("incremental") is not True:
        return [f"{where}: the SQL reads dp_since(): declare accounting.incremental: true"]
    if d.accounting.get("incremental") is not True:
        return []
    if not uses_since:
        return [
            f"{where}: accounting.incremental: true needs the hook in the SQL: where loaded_at >= {{{{ dp_since() }}}}"
        ]
    errs = []
    if _ROLL_UP_RE.search(code):
        errs.append(
            f"{where}: an incremental definition emits one row per source record (no group by, distinct, "
            "qualify, having, window functions or dp_lineage_json): a roll-up read incrementally holds "
            "only the new records and would replace the stored row"
        )
    hook = _HOOK_RE.search(code)
    if hook is None:
        errs.append(f"{where}: write the hook as a comparison: where <load column> >= {{{{ dp_since() }}}}")
        return errs
    column, op = hook.group(1), hook.group(2)
    if op != ">=":
        errs.append(
            f"{where}: the hook is inclusive: {column} >= {{{{ dp_since() }}}} (rows loaded at the last "
            "load's instant are read again; the event store keeps one of each)"
        )
    bare = re.escape(column.split(".")[-1])
    qualified = re.escape(column)
    first_seen = re.compile(
        rf"(?:cast\(\s*(?:{qualified}|{bare})\s+as\s+timestamp\s*\)|\b(?:{qualified}|{bare}))\s+as\s+lds_first_seen\b",
        re.IGNORECASE,
    )
    if not first_seen.search(code):
        errs.append(
            f"{where}: dp_since() is the newest lds_first_seen stored, so the column the hook filters "
            f"({column}) must give lds_first_seen: cast({column} as timestamp) as lds_first_seen"
        )
    return errs


def _check_internal_refs(defs: list[Definition]) -> list[str]:
    """A definition reads another data point through its output model, never the engine's own models
    (status steps, an incremental store or periods build table, which holds rebuild markers)."""
    internal = {}
    for d in defs:
        for name in (d.steps_model, d.events_store_model, d.periods_build_model):
            if name and name != d.output_model:
                internal[name] = d
    errs = []
    for d in defs:
        for name in _REF_RE.findall(_sql_code(d)):
            if name in internal:
                owner = internal[name]
                errs.append(
                    f"{d.yml_path.parent.name} [{d.name}]: ref('{name}') reads one of the engine's own models; "
                    f"read {owner.id} v{owner.version} through ref('{owner.output_model}')"
                )
    return errs


def validate_project(root: Path, manifest_path: Path | None = None) -> list[str]:
    return check_project(root, manifest_path)[0]


def project_warnings(root: Path) -> list[str]:
    """Things a reviewer should see that are not errors. Reading a retired phenotype is an error
    (`_check_lifecycle_reads`): a retired version is not built."""
    return check_project(root)[1]


def check_project(root: Path, manifest_path: Path | None = None) -> tuple[list[str], list[str]]:
    """(errors, warnings) for the whole project, loading and hashing everything once."""
    defs, errors = load_definitions(root)
    warnings: list[str] = []

    orgs, org_errors = load_organisations(root)
    errors += org_errors + check_subscribers(root, orgs)
    for d in defs:
        errs = _check_definition(root, d)
        if not errs and orgs and d.owner not in orgs:
            errs.append(
                f"{d.yml_path.relative_to(root)} [{d.name}]: owner '{d.owner}' is not an organisation "
                "(governance/organisations.yml)"
            )
        errors += errs

    errors += _check_versions(defs)
    by_id: dict[str, list[Definition]] = defaultdict(list)
    for d in defs:
        by_id[d.id].append(d)
    errors += _check_pins(defs, by_id)
    errors += _check_lifecycle_reads(defs, by_id)
    errors += _check_convergence(defs, by_id)
    errors += _check_constellation(defs, by_id)
    errors += _check_governance(root, by_id)
    errors += _check_superseded_ids(by_id)
    errors += _check_views(root, defs)
    errors += _check_internal_refs(defs)
    errors += guards.check_definition_files(root, {d.name for d in defs})
    groups, group_errors = load_status_groups(root)
    errors += group_errors
    for g in groups.values():
        if orgs and g.owner not in orgs:
            errors.append(f"status group '{g.id}': owner '{g.owner}' is not an organisation")
    errors += _check_status_resolution(root, defs, by_id, groups)
    value_sets, vs_errors = load_value_sets(root)
    errors += vs_errors
    errors += check_value_set_use(root, defs, value_sets)
    if not group_errors:
        warnings += group_warnings(groups)
    if not vs_errors and not group_errors:
        state = assurance.check(root, defs)
        record_errors, record_warnings = record.check(root, defs, state)
        errors += state.errors + record_errors
        warnings += state.warnings + record_warnings

    if manifest_path is not None:
        errors += _check_manifest(defs, manifest_path)

    return errors, warnings


# --------------------------------------------------------------------------- #
def _check_definition(root: Path, d: Definition) -> list[str]:
    errs: list[str] = []
    where = f"{d.yml_path.relative_to(root)} [{d.name}]"

    for e in sorted(_VALIDATOR.iter_errors(d.dp), key=lambda e: list(e.path)):
        loc = ".".join(str(p) for p in e.path) or "meta.dp"
        errs.append(f"{where}: meta.dp {loc}: {e.message}")
    if errs:  # structural problems make the remaining checks noisy
        return errs

    if not d.contract_enforced:
        errs.append(f"{where}: config.contract.enforced must be true")

    errs += _check_path(root, d, where)
    if d.group and d.group != f"org_{d.dp['owner']}" and not d.is_shared:
        errs.append(f"{where}: config.group '{d.group}' should be 'org_{d.dp['owner']}'")
    errs += _check_supersedes(d, where)

    # Model name must be unique per id+version and follow <id with underscores>[_vN]
    expected = d.id.replace(".", "_")
    if d.version > 1:
        expected += f"_v{d.version}"
    if d.name != expected:
        errs.append(
            f"{where}: model name must be '{expected}' (id with dots as underscores, _v<N> for version > 1)"
        )

    # Contract columns, then the declared attributes (R45)
    out_type = d.output_type
    contract = (
        contracts.definition_columns(out_type)
        if d.type != "convergence"
        else contracts.contract_columns(out_type)
    )
    want = contract + [{"name": a["name"], "data_type": a["data_type"]} for a in d.attributes]
    have = d.columns
    if [c["name"] for c in have] != [c["name"] for c in want]:
        errs.append(
            f"{where}: columns do not match the '{out_type}' contract and its attributes "
            f"(expected {[c['name'] for c in want]}, found {[c['name'] for c in have]})"
        )
    else:
        for i, (h, w) in enumerate(zip(have, want, strict=True)):
            if h["data_type"] != w["data_type"]:
                kind = "contract" if i < len(contract) else "declared"
                errs.append(
                    f"{where}: column '{h['name']}' type '{h['data_type']}' != {kind} '{w['data_type']}'"
                )
    errs += _check_attributes(d, where)
    # An accounting phenotype declares what it tallies, over which window (stage F4, R55)
    if d.type == "accounting" and not d.accounting:
        errs.append(
            f"{where}: an accounting phenotype declares meta.dp.accounting (measure, window, tally, tally_unit)"
        )
    if d.type != "accounting" and "accounting" in d.dp:
        errs.append(f"{where}: meta.dp.accounting is only for accounting phenotypes")
    errs += _check_incremental(d, where)
    errs += _check_pmi(d, where)
    if d.output_type == "relational" and d.type != "convergence" and not d.cardinality:
        errs.append(
            f"{where}: a relational phenotype declares meta.dp.relationship.cardinality "
            "(one_to_one, many_to_one, one_to_many or many_to_many)"
        )
    if d.output_type != "relational" and "relationship" in d.dp:
        errs.append(f"{where}: meta.dp.relationship is only for relational phenotypes")
    if d.own_view and d.visibility != "visible":
        errs.append(
            f"{where}: present.own_view has no effect on a hidden phenotype, which is never presented"
        )

    # Status extras
    if d.type == "status":
        status = d.dp["status"]
        if "contesting_groups" in status and status["group"] not in status["contesting_groups"]:
            # allowed (a status may leave its own group) but worth flagging
            pass

    # Hidden components only make sense for components
    if d.visibility == "hidden" and d.role != "component":
        errs.append(f"{where}: only role 'component' definitions may be hidden")

    # Convergence SQL is generated into models/generated/convergence/, never written beside the YAML
    if d.type == "convergence" and d.sql_path.exists():
        errs.append(
            f"{where}: convergence SQL is generated by dpengine into {CONVERGENCE_DIR}/; "
            f"remove {d.sql_path.name} from the definition folder"
        )
    if d.type != "convergence" and not d.sql_path.exists():
        errs.append(f"{where}: missing model file {d.sql_path.name}")
    return errs


def _check_path(root: Path, d: Definition, where: str) -> list[str]:
    """Folders follow the owner (R28): lds/<domain>/<id_underscored>/ with domain = first id
    segment; <org>/<domain>/<id_underscored>/ with id = <org>.<domain>.<...>."""
    rel = d.yml_path.relative_to(root / "models" / "definitions").parts
    folder = d.id.replace(".", "_")
    parts = d.id.split(".")
    owner = d.owner
    if d.is_shared:
        want = f"{owner}/{parts[0]}/{folder}/"
        ok = len(rel) == 4 and rel[0] == owner and rel[1] == parts[0] and rel[2] == folder
        return [] if ok else [f"{where}: '{d.id}' (owner {owner}) must sit in {want}"]
    if len(parts) < 3 or parts[0] != owner:
        return [
            f"{where}: id '{d.id}' must start with '{owner}.{parts[1] if len(parts) > 2 else '<domain>'}.' "
            f"(<owner>.<domain>.<name>)"
        ]
    want = f"{owner}/{parts[1]}/{folder}/"
    ok = len(rel) == 4 and rel[0] == owner and rel[1] == parts[1] and rel[2] == folder
    return [] if ok else [f"{where}: '{d.id}' (owner {owner}) must sit in {want}"]


def _check_supersedes(d: Definition, where: str) -> list[str]:
    if d.dp.get("supersedes") and not d.is_shared:
        return [
            f"{where}: only an LDS-owned phenotype may declare supersedes (adopting a partner organisation's)"
        ]
    return []


def _check_superseded_ids(by_id: dict[str, list[Definition]]) -> list[str]:
    errs = []
    for versions in by_id.values():
        for d in versions:
            for old in d.dp.get("supersedes", []):
                target = by_id.get(old)
                if not target or any(v.is_shared for v in target):
                    errs.append(
                        f"{d.yml_path.name} [{d.name}]: supersedes '{old}', which must be an existing phenotype owned by a partner organisation"
                    )
    return errs


def _references(d: Definition, defs: list[Definition]) -> list[tuple[str, str, int | None]]:
    """(kind, id, pinned version) of every definition this one depends on (stage E pins)."""
    pins = input_pins(d, defs)
    refs = [("input", i, pins.get(i)) for i in d.dp.get("inputs", [])]
    refs += [("component", c["id"], c["version"]) for c in d.components]
    refs += [("ended_by", i, v) for i, v in ender_pins(d).items()]
    return refs


def _check_pins(defs: list[Definition], by_id: dict[str, list[Definition]]) -> list[str]:
    """Stage E: a phenotype version names the version of everything it reads, so what it computes
    cannot change under it. Convergence components and ended_by points pin a version; a
    constellation's versions are the models it ref()s."""
    errs: list[str] = []
    for d in defs:
        where = f"{d.yml_path.name} [{d.name}]"
        pinned = [("component", c["id"], c["version"]) for c in d.components]
        pinned += [("ended_by", i, v) for i, v in ender_pins(d).items()]
        for kind, id_, version in pinned:
            if id_ not in by_id:
                continue  # reported where the reference is checked
            if version is None:
                errs.append(f"{where}: {kind} '{id_}' needs a version: {{id: {id_}, version: N}}")
            elif find(defs, id_, version) is None:
                errs.append(f"{where}: {kind} '{id_}' has no version {version}")
        if d.type == "constellation":
            pins = input_pins(d, defs)
            for i in d.dp.get("inputs", []):
                if i in by_id and i not in pins:
                    errs.append(f"{where}: input '{i}' is listed, but the SQL ref()s no version of it")
    return errs


_FREE_TEXT = ("_name", "_text", "_notes")

# Words an attribute may not be named: it is written into SQL unquoted (packing, the generated values
# test, the phenotype's view). DuckDB's keywords that break an unquoted column reference, and
# Snowflake's reserved keywords. Refusing is simpler than quoting everywhere, and keeps view columns
# readable without quotes.
_SQL_RESERVED = frozenset(
    """
    account all alter analyse analyze and anti any array as asc asof asymmetric at authorization between
    binary both by case cast check collate collation column concurrently connect connection constraint
    create cross current current_date current_time current_timestamp current_user database default
    deferrable delete desc describe distinct do drop else end except exists false fetch following for
    foreign freeze from full glob grant group gscluster having ilike in increment initially inner insert
    intersect into is isnull issue join lambda lateral leading left like limit localtime localtimestamp
    minus natural not notnull null of offset on only or order organization outer overlaps pivot
    pivot_longer pivot_wider placing positional primary qualify references regexp returning revoke right
    rlike row rows sample schema select semi set show similar some start summarize symmetric table
    tablesample then to trailing trigger true try_cast union unique unpack unpivot update using values
    variadic verbose view when whenever where window with
    """.split()
)


def _check_attributes(d: Definition, where: str) -> list[str]:
    """Declared attributes (stage F1, R46): named, typed and described; never free text."""
    if not d.attributes:
        return []
    if d.type == "convergence":
        return [f"{where}: a convergence is generated by the engine and declares no attributes"]
    errs: list[str] = []
    reserved = {c["name"] for c in contracts.contract_columns(d.output_type)}
    reserved |= {c["name"] for c in contracts.canonical_metadata()} | {"attributes", "departure_closed"}
    seen: set[str] = set()
    for a in d.attributes:
        name = a["name"]
        if name in seen:
            errs.append(f"{where}: attribute '{name}' is declared twice")
        seen.add(name)
        if name in reserved:
            errs.append(
                f"{where}: attribute '{name}' clashes with a column of the contract or canonical table"
            )
        if name in _SQL_RESERVED:
            errs.append(f"{where}: attribute '{name}' is a reserved SQL word; choose another name")
        if a["data_type"] == "boolean" and not name.startswith(("is_", "has_")):
            errs.append(
                f"{where}: boolean attribute '{name}' must start with 'is_' or 'has_' (a yes/no question)"
            )
        if name.endswith(_FREE_TEXT):
            errs.append(
                f"{where}: attribute '{name}' looks like free text or a person's name, which may not be "
                "presented (names ending _name, _text or _notes are refused)"
            )
        if "values" in a and a["data_type"] != "varchar":
            errs.append(f"{where}: attribute '{name}': `values` only for varchar attributes")
        # A status period takes each attribute from one assertion (stage F3, R47)
        if d.output_type == "status" and "take" not in a:
            errs.append(f"{where}: status attribute '{name}' must declare take: start or end")
        if d.output_type != "status" and "take" in a:
            errs.append(f"{where}: attribute '{name}': take is only for status phenotypes")
    return errs


def _check_attributes_only_added(id_: str, group: list[Definition]) -> list[str]:
    """Within an id, attributes are only added (R48): a later version keeps every earlier one's
    attributes with the same type, so a per-phenotype view never loses or retypes a column."""
    errs: list[str] = []
    ordered = sorted(group, key=lambda d: d.version)
    for prev, cur in zip(ordered, ordered[1:], strict=False):  # each version with the next
        pair: list[str] = []  # this pair's errors only: an earlier pair's must not hide a reorder here
        types = {a["name"]: a["data_type"] for a in cur.attributes}
        takes = {a["name"]: a.get("take") for a in cur.attributes}
        for a in prev.attributes:
            if a["name"] not in types:
                pair.append(
                    f"{id_} v{cur.version}: drops attribute '{a['name']}' of v{prev.version}; within an id "
                    "attributes are only added (a new id is needed to remove one)"
                )
            elif types[a["name"]] != a["data_type"]:
                pair.append(
                    f"{id_} v{cur.version}: retypes attribute '{a['name']}' of v{prev.version} "
                    f"({a['data_type']} to {types[a['name']]}); a new id is needed"
                )
            elif takes[a["name"]] != a.get("take"):
                pair.append(
                    f"{id_} v{cur.version}: changes take of attribute '{a['name']}' of v{prev.version} "
                    f"({a.get('take')} to {takes[a['name']]}); the column would change meaning, a new "
                    "id is needed"
                )
        kept = [a["name"] for a in prev.attributes]
        if not pair and [a["name"] for a in cur.attributes[: len(kept)]] != kept:
            pair.append(
                f"{id_} v{cur.version}: new attributes go after those of v{prev.version} "
                f"({', '.join(kept)}), in the same order, so the phenotype's view keeps its columns"
            )
        errs += pair
    return errs


def _check_versions(defs: list[Definition]) -> list[str]:
    errs: list[str] = []
    by_id: dict[str, list[Definition]] = defaultdict(list)
    for d in defs:
        by_id[d.id].append(d)
    for id_, group in by_id.items():
        versions = [d.version for d in group]
        if len(versions) != len(set(versions)):
            errs.append(f"{id_}: duplicate version numbers {sorted(versions)}")
        released = [d for d in group if d.is_released]
        if len(released) > 1:
            errs.append(
                f"{id_}: more than one released version ({[d.version for d in released]}); one at a time"
            )
        for attr, label in (("type", "type"), ("owner", "owner"), ("output_type", "converged type")):
            if len({getattr(d, attr) for d in group}) > 1:
                errs.append(f"{id_}: versions disagree on {label}")
        names = [d.name for d in group]
        if len(names) != len(set(names)):
            errs.append(f"{id_}: duplicate model names")
        errs += _check_attributes_only_added(id_, group)
    return errs


def _check_views(root: Path, defs: list[Definition]) -> list[str]:
    """Stage F2. The views generate will write have unique names that clash with no other model; a
    released id never loses its committed production view; models/phenotypes holds only generated
    views."""
    errs: list[str] = []
    planned = planned_views(defs)
    seen: dict[str, str] = {}
    for _, name, d in planned:
        if name in seen and seen[name] != d.id:
            errs.append(f"two views would be named '{name}' ({seen[name]} and {d.id}); rename an id")
        seen.setdefault(name, d.id)
    others = {d.name for d in defs} | {d.output_model for d in defs} | {d.steps_model for d in defs}
    others |= {
        p.stem for p in (root / "models").rglob("*.sql") if not p.is_relative_to(root / PHENOTYPES_DIR)
    }
    for name, id_ in sorted(seen.items()):
        if name in others:
            errs.append(f"view '{name}' of {id_} clashes with another model; rename the id")
    errs += removed_production_views(root, defs)
    for p in hand_written_view_files(root):
        errs.append(
            f"{p.relative_to(root)} is not generated: models/phenotypes holds only the views dpengine writes"
        )
    return errs


def _check_convergence(defs: list[Definition], by_id: dict[str, list[Definition]]) -> list[str]:
    errs: list[str] = []
    for d in defs:
        if d.type != "convergence" or "converge" not in d.dp:
            continue
        c = d.dp["converge"]
        where = f"{d.yml_path.name} [{d.name}]"
        for comp in d.component_ids:
            versions = by_id.get(comp)
            if not versions:
                errs.append(f"{where}: component '{comp}' does not exist")
                continue
            if versions[0].type != d.dp["converges"]:
                errs.append(
                    f"{where}: component '{comp}' is '{versions[0].type}', expected '{d.dp['converges']}'"
                )
            if versions[0].role != "component":
                errs.append(f"{where}: component '{comp}' must have role: component")
        if c["rule"] == "min_n":
            n = c.get("n")
            if n is None:
                errs.append(f"{where}: rule min_n requires n")
            elif n > len(d.component_ids):
                errs.append(f"{where}: n={n} exceeds the number of components")
        elif "n" in c:
            errs.append(f"{where}: n is only valid with rule min_n")
        if d.id in d.component_ids:
            errs.append(f"{where}: a convergence cannot be its own component")
    return errs


_LEGACY_STATUS_KEYS = ("contesting_groups", "expiry_days", "direction")
_ENDING_KEYS = ("ended_by", "end_precedence", "expiry")


def _check_lifecycle_reads(defs: list[Definition], by_id: dict[str, list[Definition]]) -> list[str]:
    """A phenotype reads only inputs built where it is built: released reads released; uat reads uat
    or released; draft reads anything not retired (design/olaf-alignment.md, section 4)."""
    errs: list[str] = []
    for d in defs:
        allowed = MAY_READ.get(d.lifecycle)
        if not allowed or d.lifecycle == "retired":
            continue
        for kind, ref, version in _references(d, defs):
            versions = [v for v in by_id.get(ref, []) if version is None or v.version == version]
            if versions and not any(v.lifecycle in allowed for v in versions):
                found = sorted({v.lifecycle for v in versions})
                label = f"'{ref}'" + (f" v{version}" if version is not None else "")
                errs.append(
                    f"{d.yml_path.name} [{d.name}]: {d.lifecycle} phenotype reads {kind} {label}, which is "
                    f"{'/'.join(found)}; it needs a {' or '.join(allowed)} version"
                )
    return errs


def _may_use(user: Definition, owner: str) -> bool:
    """LDS-owned points use LDS-owned things only; a partner organisation's points use LDS-owned ones or
    their own organisation's."""
    return owner == SHARED_OWNER or (not user.is_shared and owner == user.owner)


def _check_status_resolution(root: Path, defs: list[Definition], by_id: dict, groups: dict) -> list[str]:
    """Status groups, assertion mode, endings and pooled convergence (docs/design/status-endings.md)."""
    errs: list[str] = []
    for d in defs:
        where = f"{d.yml_path.name} [{d.name}]"
        status = d.dp.get("status") or {}
        conv = d.converge
        if d.type == "status" and not d.is_assertions:
            for k in (*_ENDING_KEYS, "group_version"):
                if k in status:
                    why = (
                        "only a group file has versions"
                        if k == "group_version"
                        else "the engine applies endings"
                    )
                    errs.append(f"{where}: status.{k} needs mode: assertions ({why})")
        if d.type == "convergence" and not d.is_pooled:
            for k in (*_ENDING_KEYS, "group", "group_version", "start_from"):
                if k in conv:
                    errs.append(f"{where}: converge.{k} is only for rule: pooled")
            if any(isinstance(c, dict) and "can_reopen" in c for c in conv.get("components", [])):
                errs.append(f"{where}: can_reopen is only for rule: pooled")
        if not d.resolves:
            if d.type == "convergence":
                errs += _check_per_value_convergence(where, d, defs, groups)
            continue
        if d.is_assertions:
            for k in _LEGACY_STATUS_KEYS:
                if k in status:
                    errs.append(
                        f"{where}: status.{k} is replaced by the status group file in mode: assertions"
                    )
        if d.status_group_version is None:
            errs.append(
                f"{where}: status group '{d.status_group}': needs group_version, the version of the group "
                "it follows (stage E)"
            )
            continue
        group = groups.get((d.status_group, d.status_group_version))
        if group is None:
            if any(gid == d.status_group for gid, _ in groups):
                errs.append(
                    f"{where}: status group '{d.status_group}' has no version {d.status_group_version}"
                )
            else:
                errs.append(f"{where}: status group '{d.status_group}' does not exist (status_groups/)")
            continue
        if not _may_use(d, group.owner):
            errs.append(
                f"{where}: status group '{group.id}' belongs to {group.owner}; use an LDS-owned one or your own"
            )
        endings = d.endings
        if group.terminal and (endings["ended_by"] or endings["expiry"]):
            errs.append(
                f"{where}: group '{group.id}' is terminal: nothing may end it (no ended_by, no expiry)"
            )
        for e in endings["ended_by"] or []:
            enders = by_id.get(e["id"])
            if not enders:
                errs.append(f"{where}: ended_by '{e['id']}' does not exist")
                continue
            x = find(defs, e["id"], e.get("version")) or enders[0]
            if x.id == d.id:
                errs.append(f"{where}: a point cannot end itself")
            elif x.output_type != "status":
                errs.append(
                    f"{where}: ended_by '{x.id}' is a {x.output_type} point; only status points end others"
                )
            elif not _may_use(d, x.owner):
                errs.append(
                    f"{where}: ended_by '{x.id}': an LDS-owned point may be ended only by LDS-owned points, "
                    "a partner organisation's point by LDS-owned points or its own organisation's"
                )
        if d.is_pooled:
            if conv.get("start_from") == "highest_rank" and not group.terminal:
                errs.append(
                    f"{where}: start_from: highest_rank needs a terminal group (once started, never ends)"
                )
            for c in d.components:
                comp = c["id"]
                versions = by_id.get(comp)
                x = find(defs, comp, c["version"]) or (versions[0] if versions else None)
                if x is not None and not x.is_assertions:
                    errs.append(
                        f"{where}: pooled component '{comp}' must be a status definition in mode: assertions"
                    )
                elif x is not None and x.status_group != group.id:
                    errs.append(
                        f"{where}: pooled component '{comp}' is in group '{x.status_group}', not '{group.id}'"
                    )
                elif x is not None and x.status_group_version not in (None, group.version):
                    errs.append(
                        f"{where}: pooled component '{comp}' is in group '{group.id}' v{x.status_group_version}, "
                        f"not v{group.version}: pooled components follow one version of the rule book"
                    )
                if versions and not _may_use(d, versions[0].owner):
                    errs.append(
                        f"{where}: component '{comp}' may not be used by a convergence owned by {d.owner}"
                    )
    errs += _check_death_point(root, by_id, groups)
    return errs


def _check_per_value_convergence(where: str, d: Definition, defs: list, groups: dict) -> list[str]:
    """any_of / all_of / min_n converge one value: wrong for a group with several values (S1, K1).
    Each component is checked at the version the convergence pins."""
    for c in d.components:
        x = find(defs, c["id"], c["version"])
        if x is not None and x.is_assertions:
            group = groups.get((x.status_group, x.status_group_version))
            if group is not None and len(group.values) > 1:
                return [
                    f"{where}: group '{group.id}' has several values; converging per value gives contradictory "
                    "periods: use rule: pooled"
                ]
    return []


def _check_death_point(root: Path, by_id: dict, groups: dict) -> list[str]:
    death_id = load_platform(root).get("death_point")
    if not death_id:
        return []
    where = f"governance/platform.yml: death_point '{death_id}'"
    versions = by_id.get(death_id)
    if not versions:
        return [f"{where} does not exist"]
    released = [v for v in versions if v.is_released]
    d = max(released or versions, key=lambda v: v.version)  # the version generate uses (death_chain)
    if not d.is_shared or not d.resolves:
        return [f"{where} must be an LDS-owned status point resolved by the engine (assertions or pooled)"]
    group = groups.get((d.status_group, d.status_group_version))
    if group is not None and not group.terminal:
        return [f"{where} must be in a terminal group"]
    return []


def _check_constellation(defs: list[Definition], by_id: dict[str, list[Definition]]) -> list[str]:
    errs: list[str] = []
    for d in defs:
        if d.type != "constellation":
            continue
        for inp in d.dp.get("inputs", []):
            if inp not in by_id:
                errs.append(f"{d.yml_path.name} [{d.name}]: input '{inp}' does not exist")
            elif inp == d.id:
                errs.append(f"{d.yml_path.name} [{d.name}]: a constellation cannot take itself as input")
    return errs


def _check_governance(root: Path, by_id: dict[str, list[Definition]]) -> list[str]:
    errs: list[str] = []
    subs = {s["id"] for s in load_subscribers(root)}
    for yml in sorted((root / "governance" / "subscriptions").glob("*.yml")):
        doc, problem = read_subscription(yml)
        if problem:
            errs.append(f"governance/subscriptions/{yml.name}: {problem}")
            continue
        # CODEOWNERS protects the file by its name, so it speaks only for that subscriber
        named = doc.get("subscriber", yml.stem)
        if named != yml.stem:
            errs.append(f"governance/subscriptions/{yml.name}: subscriber '{named}' must be '{yml.stem}'")
    for sub, excluded in load_subscriptions(root).items():
        if subs and sub not in subs:
            errs.append(f"governance/subscriptions: unknown subscriber '{sub}'")
        for id_ in excluded:
            versions = by_id.get(id_)
            if not versions:
                errs.append(f"governance/subscriptions/{sub}.yml: '{id_}' is not a defined data point")
    return errs


def _check_manifest(defs: list[Definition], manifest_path: Path) -> list[str]:
    """Compare declared sources / inputs with what dbt actually parsed."""
    errs: list[str] = []
    manifest = json.loads(manifest_path.read_text())
    nodes = manifest["nodes"]
    # a definition's own model, and the periods the engine builds from it (status assertions, accounting)
    model_to_id = {d.name: d.id for d in defs} | {d.output_model: d.id for d in defs}
    for d in defs:
        if d.type == "convergence":
            continue
        node = next(
            (n for n in nodes.values() if n["resource_type"] == "model" and n["name"] == d.name), None
        )
        if node is None:
            errs.append(f"{d.name}: not found in dbt manifest (run `dbt parse` first)")
            continue
        used_sources = {
            ".".join(dep.split(".")[-2:]) for dep in node["depends_on"]["nodes"] if dep.startswith("source.")
        }
        declared = set(d.dp.get("sources", []))
        if used_sources != declared:
            errs.append(
                f"{d.name}: declared sources {sorted(declared)} != sources used in SQL {sorted(used_sources)}"
            )
        if d.type == "constellation":
            used_inputs = {
                model_to_id[nodes[dep]["name"]]
                for dep in node["depends_on"]["nodes"]
                if dep.startswith("model.") and nodes[dep]["name"] in model_to_id
            }
            declared_inputs = set(d.dp.get("inputs", []))
            if used_inputs != declared_inputs:
                errs.append(
                    f"{d.name}: declared inputs {sorted(declared_inputs)} != definitions referenced {sorted(used_inputs)}"
                )
    return errs

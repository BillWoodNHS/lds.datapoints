"""OLAF assurance: approving authorities and their records (docs/design/olaf-alignment.md, 5 and 6).

    governance/authorities.yml                              who may grant which level, for where
    governance/assurance/<authority id>/<phenotype id>.yml  that authority's approvals (R31)

An approval names a phenotype version, a use, a level, the scope it applies to (the authority's)
and a hash of the logic it approved. A version with an approval is frozen (freeze.py), so the hash
keeps matching; when it does not, the approval still counts, with a warning and `is_as_approved`
false, until the authority re-records it (R44). A composite phenotype (constellation or convergence) is
no higher than its weakest input, for the same use and scope. Every phenotype is at level 1 without
a record.

Approvals are their own change (`dpengine scope`), made by the authority's team or by a technical
user it delegates to, named in `recorded_by`. `dpengine approve` writes a record with the hash.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .guards import check_yaml_text
from .organisations import icb_ids, load_organisations
from .registry import (
    COMPOSITE_TYPES,
    MAY_READ,
    Definition,
    find,
    input_pins,
    load_definitions,
    load_platform,
    pick_version,
    well_formed_attributes,
)
from .status_groups import load_status_groups
from .value_sets import load_value_sets

AUTHORITIES_FILE = "governance/authorities.yml"
ASSURANCE_DIR = "governance/assurance"
LONDON = "london"
EXPLORATORY = "exploratory"
# meta.dp keys that do not change what a phenotype computes: changing them keeps its approvals.
_NOT_LOGIC = {
    "lifecycle",
    "description",
    "visibility",
    "pmi",
    "present",  # whether it has a view of its own (stage F2): presentation, not what it computes
    "compute",  # the warehouse size class: how it is run, not what it computes
    # a relational phenotype's cardinality: a claim about its rows, checked by a generated test; it
    # changes no row (stage F5)
    "relationship",
    # the minimum record (stage D): who is responsible and what it is for, not what it computes
    "provenance",
    "definition_authority",
    "name",
    "purpose",
    "intended_users",
    "coverage",
    "contact_role",
    "limitations",
    "variant_of",
    "effective_from",
    "review_by",
    "licence",
    "citations",
}

_SLUG = "^[a-z][a-z0-9_]*$"
_AUTHORITY_SCHEMA = Draft202012Validator(
    {
        "type": "object",
        "required": ["authorities"],
        "additionalProperties": False,
        "properties": {
            "authorities": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id", "name", "organisation", "grants", "scope", "owners", "established"],
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "string", "pattern": _SLUG},
                        "name": {"type": "string"},
                        "organisation": {"type": "string", "pattern": _SLUG},
                        "grants": {
                            "type": "array",
                            "minItems": 1,
                            "uniqueItems": True,
                            "items": {"enum": [2, 3, 4]},
                        },
                        "scope": {"type": "string", "pattern": _SLUG},
                        "owners": {
                            "oneOf": [
                                {"const": "any"},
                                {"type": "array", "items": {"type": "string", "pattern": _SLUG}},
                            ]
                        },
                        "recommended_by": {"type": "string", "pattern": _SLUG},
                        "github_team": {"type": "string"},
                        "established": {"type": "boolean"},
                    },
                },
            }
        },
    }
)
_RECORD_SCHEMA = Draft202012Validator(
    {
        "type": "object",
        "required": ["phenotype", "approvals"],
        "additionalProperties": False,
        "properties": {
            "phenotype": {"type": "string"},
            "approvals": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": [
                        "version",
                        "level",
                        "use",
                        "content_hash",
                        "decided_on",
                        "decision_ref",
                        "recorded_by",
                    ],
                    "additionalProperties": False,
                    "properties": {
                        "version": {"type": "integer", "minimum": 1},
                        "level": {"enum": [2, 3, 4]},
                        "use": {"type": "string", "pattern": _SLUG},
                        "content_hash": {"type": "string", "pattern": "^[0-9a-f]{16}$"},
                        "decided_on": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
                        "decision_ref": {"type": "string", "minLength": 1},
                        "recorded_by": {"type": "string", "minLength": 1},
                        "evidence": {"type": "string"},
                        "conditions": {"type": "string"},
                        "replicated_in": {"type": "array", "items": {"type": "string"}},
                        "recommendation_ref": {"type": "string"},
                    },
                },
            },
        },
    }
)


@dataclass
class Authority:
    id: str
    name: str
    organisation: str
    grants: list[int]
    scope: str
    owners: list[str] | str
    established: bool
    recommended_by: str | None = None
    github_team: str | None = None

    def may_approve(self, owner: str) -> bool:
        return self.owners == "any" or owner in self.owners


@dataclass
class Approval:
    authority: str
    phenotype: str
    version: int
    level: int
    use: str
    content_hash: str
    decided_on: str
    decision_ref: str
    recorded_by: str
    path: Path
    replicated_in: list[str] = field(default_factory=list)
    recommendation_ref: str | None = None
    is_as_approved: bool = False  # the hash matches what the phenotype computes now
    amendment: dict | None = None  # the amendment that explains a difference, if any
    scope: str = ""


@dataclass
class AssuranceState:
    authorities: dict[str, Authority]
    approvals: list[Approval]
    errors: list[str]
    warnings: list[str]

    def level(self, phenotype: str, version: int, use: str, scope: str) -> int:
        """The phenotype version's level for a use in a scope: its best approval for that use (any
        approval covers exploratory use) by an authority whose scope covers it; 1 without one. An
        approval keeps counting when the content differs (stage E): a frozen version changes only
        through an amendment, and the difference is a warning for the approver to review."""
        best = 1
        for a in self.approvals:
            if (a.phenotype, a.version) != (phenotype, version):
                continue
            if a.scope not in (LONDON, scope):
                continue
            if a.use == use or use == EXPLORATORY:
                best = max(best, a.level)
        return best

    def best_level(self, phenotype: str, version: int) -> int:
        return max(
            [a.level for a in self.approvals if (a.phenotype, a.version) == (phenotype, version)],
            default=1,
        )


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def load_authorities(root: Path) -> tuple[dict[str, Authority], list[str]]:
    path = root / AUTHORITIES_FILE
    if not path.exists():
        return {}, []
    doc = yaml.safe_load(path.read_text()) or {}
    errs = [
        f"{AUTHORITIES_FILE}: {'.'.join(str(p) for p in e.path) or 'file'}: {e.message}"
        for e in sorted(_AUTHORITY_SCHEMA.iter_errors(doc), key=lambda e: list(e.path))
    ]
    if errs:
        return {}, errs
    out: dict[str, Authority] = {}
    for a in doc["authorities"]:
        if a["id"] in out:
            errs.append(f"{AUTHORITIES_FILE}: authority '{a['id']}' is listed twice")
        out[a["id"]] = Authority(**a)
    orgs, _ = load_organisations(root)
    for a in out.values():
        if orgs and a.organisation not in orgs:
            errs.append(f"{AUTHORITIES_FILE}: {a.id} organisation '{a.organisation}' is not an organisation")
        if orgs and a.scope != LONDON and a.scope not in orgs:
            errs.append(f"{AUTHORITIES_FILE}: {a.id} scope '{a.scope}' must be london or an organisation id")
        if orgs and a.owners != "any":
            for o in a.owners:
                if o not in orgs:
                    errs.append(f"{AUTHORITIES_FILE}: {a.id} owner '{o}' is not an organisation")
        if a.recommended_by and a.recommended_by not in out:
            errs.append(f"{AUTHORITIES_FILE}: {a.id} recommended_by '{a.recommended_by}' is not an authority")
    return out, errs


def _normalise(doc):
    """YAML reads an unquoted date as a date: records hold it as text."""
    for rec in (doc or {}).get("approvals") or [] if isinstance(doc, dict) else []:
        if isinstance(rec, dict) and isinstance(rec.get("decided_on"), dt.date):
            rec["decided_on"] = rec["decided_on"].isoformat()
    return doc


def load_approvals(root: Path) -> tuple[list[Approval], list[str]]:
    base = root / ASSURANCE_DIR
    out: list[Approval] = []
    errs: list[str] = []
    if not base.exists():
        return out, errs
    for path in sorted(p for p in base.rglob("*") if p.is_file()):
        rel = _rel(root, path)
        if path.name == "README.md":
            continue
        parts = path.relative_to(base).parts
        if path.suffix != ".yml" or len(parts) != 2:
            errs.append(f"{rel}: approvals are {ASSURANCE_DIR}/<authority>/<phenotype id>.yml")
            continue
        text = path.read_text()
        errs += check_yaml_text(rel, text)
        doc = _normalise(yaml.safe_load(text))
        problems = [
            f"{rel}: {'.'.join(str(p) for p in e.path) or 'record'}: {e.message}"
            for e in sorted(_RECORD_SCHEMA.iter_errors(doc), key=lambda e: list(e.path))
        ]
        if problems:
            errs += problems
            continue
        if path.stem != doc["phenotype"]:
            errs.append(f"{rel}: the file must be named after its phenotype, '{doc['phenotype']}.yml'")
        for rec in doc["approvals"]:
            out.append(
                Approval(
                    authority=parts[0],
                    phenotype=doc["phenotype"],
                    version=rec["version"],
                    level=rec["level"],
                    use=rec["use"],
                    content_hash=rec["content_hash"],
                    decided_on=rec["decided_on"],
                    decision_ref=rec["decision_ref"],
                    recorded_by=rec["recorded_by"],
                    replicated_in=list(rec.get("replicated_in") or []),
                    recommendation_ref=rec.get("recommendation_ref"),
                    path=path,
                )
            )
    return out, errs


# --------------------------------------------------------------------------- content hash
_QUOTES = ("'", '"')
_JINJA_CODE = ("{{", "{%")


def normalise_sql(sql: str) -> str:
    """The SQL as it bears on what it computes: Jinja comments ({# #}) removed, SQL comments (--,
    /* */) removed unless they hold Jinja code (dbt renders Jinja first, so a `{% set %}` inside a
    SQL comment still runs), and runs of whitespace made one space, except inside quoted strings,
    which are kept exactly (a backslash escapes the next character). Rewording a comment or
    reformatting is not a change of logic; a change inside a string is."""
    out: list[str] = []

    def space() -> None:
        if out and out[-1] != " ":
            out.append(" ")

    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c in _QUOTES:
            j = i + 1
            while j < n and sql[j] != c:
                j += 2 if sql[j] == "\\" else 1
            out.append(sql[i : j + 1])
            i = j + 1
        elif sql.startswith("{#", i):
            j = sql.find("#}", i + 2)
            i = n if j < 0 else j + 2
            space()
        elif sql.startswith("--", i) or sql.startswith("/*", i):
            if sql[i + 1] == "-":
                j = sql.find("\n", i)
                j = n if j < 0 else j
            else:
                j = sql.find("*/", i + 2)
                j = n if j < 0 else j + 2
            comment = sql[i:j]
            if any(code in comment for code in _JINJA_CODE):
                space()
                out.append(" ".join(comment.split()))
            space()
            i = j
        elif c.isspace():
            space()
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out).strip()


# The parts of what a phenotype version computes, named for messages (freeze.py).
PART_NAMES = {
    "sql": "its SQL",
    "settings": "its settings (meta.dp, less the descriptive fields)",
    "value_sets": "the codes of a value set version it pins",
    "status_group": "the status group version it pins",
    "inputs": "the input versions it reads",
}


def _settings(dp: dict) -> dict:
    """meta.dp less the descriptive fields. An attribute's name, type and permitted values are logic;
    its description and the meaning of each value are not (stage F1)."""
    out = {k: v for k, v in dp.items() if k not in _NOT_LOGIC}
    if "attributes" in out:
        out["attributes"] = [
            {
                k: (sorted(map(str, v)) if k == "values" and isinstance(v, dict) else v)
                for k, v in a.items()
                if k != "description"
            }
            for a in well_formed_attributes(out["attributes"])
        ]
    return out


def phenotype_parts(d: Definition, value_sets: dict, groups: dict, defs: list[Definition]) -> dict:
    """What a phenotype version computes, part by part: its SQL (comments and spacing aside), its
    meta.dp less the descriptive fields, the codes of the value set versions it pins, the status
    group version it pins and the versions of the inputs it reads."""
    pins = {}
    for t in d.dp.get("terminology") or []:
        vs = value_sets.get(t.get("value_set"))
        ver = str(t.get("version"))
        pins[f"{t.get('value_set')}@{ver}"] = sorted(r[1] for r in (vs.rows if vs else []) if r[0] == ver)
    group = groups.get((d.status_group, d.status_group_version))
    group_doc = {}
    if group is not None:
        group_doc = yaml.safe_load(group.path.read_text()) or {}
        group_doc.pop("description", None)
    return {
        "sql": normalise_sql(d.sql_path.read_text()) if d.sql_path.exists() else "",
        "settings": _settings(d.dp),
        "value_sets": pins,
        "status_group": group_doc,
        "inputs": input_pins(d, defs),
    }


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def phenotype_hash(d: Definition, value_sets: dict, groups: dict, defs: list[Definition]) -> str:
    return _digest(phenotype_parts(d, value_sets, groups, defs))


def part_digests(d: Definition, value_sets: dict, groups: dict, defs: list[Definition]) -> dict[str, str]:
    return {k: _digest(v) for k, v in phenotype_parts(d, value_sets, groups, defs).items()}


def _hasher(root: Path, defs: list[Definition] | None = None):
    value_sets = {s.id: s for s in load_value_sets(root)[0]}
    groups = load_status_groups(root)[0]
    if defs is None:
        defs, _ = load_definitions(root)
    return lambda d: phenotype_hash(d, value_sets, groups, defs)


# --------------------------------------------------------------------------- checks
def _read_version(versions: list[Definition], reader: Definition) -> Definition | None:
    """The version of an input that is built where the reader is built (the latest such)."""
    allowed = MAY_READ.get(reader.lifecycle, ())
    built = sorted((v for v in versions if v.lifecycle in allowed), key=lambda v: v.version)
    return built[-1] if built else None


def check(root: Path, defs: list[Definition] | None = None) -> AssuranceState:
    if defs is None:
        defs, _ = load_definitions(root)
    authorities, errs = load_authorities(root)
    approvals, record_errs = load_approvals(root)
    errs += record_errs
    warnings: list[str] = []
    platform = load_platform(root)
    uses = platform.get("approved_uses") or {EXPLORATORY: 1}
    icbs = icb_ids(root)
    by_key = {(d.id, d.version): d for d in defs}
    by_id: dict[str, list[Definition]] = {}
    for d in defs:
        by_id.setdefault(d.id, []).append(d)
    hash_of = _hasher(root, defs)
    from .freeze import load_amendments  # freeze imports this module

    amendments, amendment_errors = load_amendments(root)
    errs += amendment_errors
    if not amendment_errors:
        from .freeze import check_amendments

        errs += check_amendments(amendments, defs, approvals)
    unestablished: set[str] = set()

    for a in approvals:
        where = f"{_rel(root, a.path)}: {a.phenotype} v{a.version} level {a.level} ({a.use})"
        auth = authorities.get(a.authority)
        if auth is None:
            errs.append(f"{where}: unknown authority '{a.authority}' (governance/authorities.yml)")
            continue
        a.scope = auth.scope
        if not auth.established:
            unestablished.add(auth.id)
        if a.phenotype not in by_id:
            errs.append(f"{where}: phenotype '{a.phenotype}' does not exist")
            continue
        d = by_key.get((a.phenotype, a.version))
        if d is None:
            errs.append(f"{where}: '{a.phenotype}' has no version {a.version}")
            continue
        if a.level not in auth.grants:
            errs.append(f"{where}: {auth.id} grants level(s) {auth.grants}, not {a.level}")
        if a.use not in uses:
            errs.append(f"{where}: use '{a.use}' is not in governance/platform.yml approved_uses")
        elif a.level < uses[a.use]:
            errs.append(f"{where}: use '{a.use}' needs level {uses[a.use]} or above")
        if a.level <= 2 and a.use != EXPLORATORY:
            errs.append(f"{where}: levels 1 and 2 are exploratory only")
        if not auth.may_approve(d.owner):
            errs.append(f"{where}: {auth.id} may approve phenotypes owned by {auth.owners}, not '{d.owner}'")
        if a.level == 4:
            if len({i for i in a.replicated_in if i in icbs}) < 2:
                errs.append(f"{where}: level 4 needs replicated_in: at least two ICBs")
            if auth.recommended_by and not a.recommendation_ref:
                errs.append(
                    f"{where}: level 4 needs recommendation_ref (a {auth.recommended_by} recommendation)"
                )
        now = hash_of(d)
        a.is_as_approved = now == a.content_hash
        if not a.is_as_approved:
            a.amendment = next(
                (
                    m
                    for m in amendments
                    if (m["phenotype"], m["version"]) == (a.phenotype, a.version) and m["to_hash"] == now
                ),
                None,
            )
            if a.amendment is not None:
                warnings.append(
                    f"{where}: amended after approval ({a.amendment['decided_on']}: {a.amendment['reason']}). "
                    f"The approval still counts; {a.authority} should review it"
                )
            else:
                warnings.append(
                    f"{where}: content differs from what was approved (hash {a.content_hash}, now {now}) and "
                    "no amendment explains it. The approval still counts, but an approved or released "
                    "version may change only through governance/amendments.yml (`dpengine scope --base` "
                    "refuses anything else): restore it, or make a new version"
                )

    state = AssuranceState(authorities, approvals, errs, warnings)
    for a in approvals:  # weakest input
        d = by_key.get((a.phenotype, a.version))
        if d is None or d.type not in COMPOSITE_TYPES or not a.scope:
            continue
        pins = input_pins(d, defs)
        for ref in list(d.dp.get("inputs") or []) + d.component_ids:
            inp = find(defs, ref, pins.get(ref)) or _read_version(by_id.get(ref, []), d)
            if inp is None:
                continue
            got = state.level(inp.id, inp.version, a.use, a.scope)
            if got < a.level:
                errs.append(
                    f"{_rel(root, a.path)}: {a.phenotype} v{a.version} at level {a.level} for {a.use} "
                    f"({a.scope}) is higher than its input '{ref}' (level {got} for that use and scope): "
                    "a composite phenotype is no higher than its weakest input"
                )

    rule = platform.get("release_requires_level") or {}
    if rule.get("enabled"):
        for d in defs:
            need = rule.get(d.provenance, 1)
            have = state.best_level(d.id, d.version)
            if d.is_released and have < need:
                errs.append(
                    f"{d.id} v{d.version} ({d.provenance}) needs assurance level {need} to be released "
                    f"(governance/platform.yml release_requires_level); it has {have}"
                )

    for auth_id in sorted(unestablished):
        warnings.append(
            f"{auth_id}: not established yet (governance/authorities.yml); its approvals are placeholders"
        )
    return state


# --------------------------------------------------------------------------- writing a record
class _IndentedDumper(yaml.SafeDumper):
    """Indents list items under their key, as the repository's yamllint configuration expects."""

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def record_approval(
    root: Path,
    *,
    authority: str,
    phenotype_id: str,
    level: int,
    use: str,
    decided_on: str,
    decision_ref: str,
    recorded_by: str,
    version: int | None = None,
    evidence: str | None = None,
    conditions: str | None = None,
    replicated_in: list[str] | None = None,
    recommendation_ref: str | None = None,
) -> Path:
    """Append an approval to the authority's file for the phenotype, with the hash of its logic now.
    The rules are checked by `dpengine validate`, not here: this records what was decided."""
    authorities, errs = load_authorities(root)
    if errs:
        raise ValueError("; ".join(errs))
    if authority not in authorities:
        raise ValueError(f"unknown authority '{authority}' (governance/authorities.yml)")
    defs, _ = load_definitions(root)
    d = pick_version(defs, phenotype_id, version)
    rec: dict = {
        "version": d.version,
        "level": level,
        "use": use,
        "content_hash": _hasher(root)(d),
        "decided_on": str(decided_on),
        "decision_ref": decision_ref,
        "recorded_by": recorded_by,
    }
    for key, value in (
        ("evidence", evidence),
        ("conditions", conditions),
        ("replicated_in", replicated_in),
        ("recommendation_ref", recommendation_ref),
    ):
        if value:
            rec[key] = value
    path = root / ASSURANCE_DIR / authority / f"{phenotype_id}.yml"
    doc = {"phenotype": phenotype_id, "approvals": []}
    if path.exists():
        doc = _normalise(yaml.safe_load(path.read_text())) or doc
    doc["approvals"].append(rec)
    path.parent.mkdir(parents=True, exist_ok=True)
    head = (
        f"# Approvals by {authority} (governance/authorities.yml) of {phenotype_id}.\n"
        "# Written by `dpengine approve`; content_hash ties each to the logic approved.\n"
    )
    path.write_text(head + yaml.dump(doc, Dumper=_IndentedDumper, sort_keys=False, allow_unicode=True))
    return path

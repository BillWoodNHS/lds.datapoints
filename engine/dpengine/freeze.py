"""Frozen versions (OLAF alignment, stage E; docs/design/olaf-alignment.md).

Once a phenotype version is approved or released, what it computes cannot change: its SQL (comments
and spacing aside), its settings, the codes of the value set versions it pins, the status group
version it pins and the versions of the inputs it reads. A change is a new version
(`dpengine new-version`), which starts unapproved.

`check_frozen` compares each version that was frozen on the base branch with the working tree, part
by part, as `dpengine scope --base` runs in every pull request. The one way to change a frozen
version in place is an amendment in governance/amendments.yml: LDS records it, with every authority
that approved the version (R42), and it is merged before the change it allows.
"""

from __future__ import annotations

import io
import subprocess
import tarfile
import tempfile
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .assurance import PART_NAMES, load_approvals, part_digests
from .registry import SHARED_OWNER, Definition, ender_pins, input_pins, load_definitions
from .status_groups import load_status_groups
from .value_sets import load_value_sets

AMENDMENTS_FILE = "governance/amendments.yml"
_HASH = {"type": "string", "pattern": "^[0-9a-f]{16}$"}
_AMENDMENTS = Draft202012Validator(
    {
        "type": "object",
        "required": ["amendments"],
        "additionalProperties": False,
        "properties": {
            "amendments": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "phenotype",
                        "version",
                        "from_hash",
                        "to_hash",
                        "reason",
                        "decided_on",
                        "decided_by",
                        "agreed_by",
                        "decision_ref",
                    ],
                    "additionalProperties": False,
                    "properties": {
                        "phenotype": {"type": "string"},
                        "version": {"type": "integer", "minimum": 1},
                        "from_hash": _HASH,
                        "to_hash": _HASH,
                        "reason": {"type": "string", "minLength": 1},
                        "decided_on": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
                        "decided_by": {"const": SHARED_OWNER},
                        "agreed_by": {"type": "array", "items": {"type": "string"}},
                        "decision_ref": {"type": "string", "minLength": 1},
                    },
                },
            }
        },
    }
)


def load_amendments(root: Path) -> tuple[list[dict], list[str]]:
    """governance/amendments.yml: each allows one frozen version to change from one hash to another."""
    path = root / AMENDMENTS_FILE
    if not path.exists():
        return [], []
    doc = yaml.safe_load(path.read_text()) or {}
    for key in ("decided_on",):  # YAML reads an unquoted date as a date
        for a in doc.get("amendments") or [] if isinstance(doc, dict) else []:
            if isinstance(a, dict) and key in a and not isinstance(a[key], str):
                a[key] = str(a[key])
    errs = [
        f"{AMENDMENTS_FILE}: {'.'.join(str(p) for p in e.path) or 'file'}: {e.message}"
        for e in _AMENDMENTS.iter_errors(doc)
    ]
    return ([] if errs else list(doc["amendments"])), errs


def check_amendments(amendments: list[dict], defs: list[Definition], approvals: list) -> list[str]:
    """An amendment names an existing version, and every authority that approved it agreed (R42)."""
    errs = []
    for i, m in enumerate(amendments):
        where = f"{AMENDMENTS_FILE}: amendments[{i}] ({m['phenotype']} v{m['version']})"
        versions = [d for d in defs if d.id == m["phenotype"]]
        if not versions:
            errs.append(f"{where}: phenotype '{m['phenotype']}' does not exist")
            continue
        if not any(d.version == m["version"] for d in versions):
            errs.append(f"{where}: '{m['phenotype']}' has no version {m['version']}")
            continue
        approvers = sorted(
            {a.authority for a in approvals if (a.phenotype, a.version) == (m["phenotype"], m["version"])}
        )
        missing = [a for a in approvers if a not in m["agreed_by"]]
        if missing:
            errs.append(
                f"{where}: agreed_by must include {', '.join(missing)}: every authority that approved the "
                "version agrees to an amendment (R42)"
            )
    return errs


# --------------------------------------------------------------------------- the freeze
def _read_tree(root: Path, base: str, into: Path) -> str | None:
    """Extract the base ref into a folder; the reason if it cannot be read."""
    out = subprocess.run(["git", "archive", "--format=tar", base], cwd=root, capture_output=True)
    if out.returncode != 0:
        return out.stderr.decode().strip() or f"git archive {base} failed"
    with tarfile.open(fileobj=io.BytesIO(out.stdout)) as tar:
        try:
            tar.extractall(into, filter="data")
        except TypeError:  # pragma: no cover - Python before 3.12
            tar.extractall(into)  # noqa: S202 - our own repository's tree
    return None


def _digests(root: Path) -> tuple[list[Definition], dict, list[str]]:
    """Definitions, their part digests by (id, version), and any reason they cannot be computed."""
    defs, errs = load_definitions(root)
    groups, group_errs = load_status_groups(root)
    value_sets, vs_errs = load_value_sets(root)
    problems = errs + group_errs + vs_errs
    if problems:
        return defs, {}, problems
    by_vs = {s.id: s for s in value_sets}
    return defs, {(d.id, d.version): part_digests(d, by_vs, groups, defs) for d in defs}, []


def _readers(defs: list[Definition], id_: str, version: int) -> list[str]:
    out = []
    for d in defs:
        pins = {**input_pins(d, defs), **ender_pins(d)}
        if pins.get(id_) == version:
            out.append(f"{d.id} v{d.version}")
    return sorted(out)


def _detail(part: str, d: Definition) -> str:
    if part == "status_group":
        return f"{PART_NAMES[part]} (status group {d.status_group} v{d.status_group_version})"
    return PART_NAMES[part]


def check_frozen(root: Path, base: str) -> tuple[list[str], list[str]]:
    """(errors, warnings): every version frozen at `base` (released, or with any approval: R41) must
    compute the same now, unless an amendment allows its new hash. A base this engine cannot read is
    a warning, never a silent pass."""
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        reason = _read_tree(root, base, tree)
        if reason is not None:
            return [], [f"frozen versions not checked: cannot read {base} ({reason})"]
        base_defs, before, problems = _digests(tree)
        approvals, approval_errs = load_approvals(tree)
        if problems or approval_errs:
            return [], [
                f"frozen versions not checked: this engine cannot read {base} (a change to the definition "
                f"format?): review changes to released and approved versions by hand. First problem: "
                f"{(problems + approval_errs)[0]}"
            ]
    approved = {(a.phenotype, a.version) for a in approvals}
    frozen = {(d.id, d.version): d for d in base_defs if d.is_released or (d.id, d.version) in approved}

    defs, after, problems = _digests(root)
    if problems:
        return [], [f"frozen versions not checked: the working tree has errors ({problems[0]})"]
    amendments, amendment_errs = load_amendments(root)
    from .assurance import _hasher  # the full hash, as approvals and amendments record it

    hash_of = _hasher(root, defs)
    now = {(d.id, d.version): d for d in defs}
    errors: list[str] = list(amendment_errs)
    for key, was in sorted(frozen.items()):
        id_, version = key
        why = "released" if was.is_released else "approved"
        d = now.get(key)
        if d is None:
            errors.append(
                f"{id_} v{version} is {why} at {base}, so it is frozen, and it has been deleted: retire it "
                "(lifecycle: retired) instead, once nothing built reads it"
            )
            continue
        changed = [p for p in PART_NAMES if before[key][p] != after[key][p]]
        if not changed:
            continue
        new_hash = hash_of(d)
        if any((m["phenotype"], m["version"], m["to_hash"]) == (id_, version, new_hash) for m in amendments):
            continue
        latest = max(x.version for x in defs if x.id == id_)
        readers = _readers(defs, id_, version)
        errors.append(
            f"{d.yml_path.relative_to(root)}: {id_} v{version} is {why} at {base}, so it is frozen, and "
            f"{'; '.join(_detail(p, d) for p in changed)} changed: add version {latest + 1} "
            f"(`dpengine new-version --id {id_}`) rather than change this one"
            + (f"; it is read by {', '.join(readers)}, which will need new versions too" if readers else "")
            + f". To correct a real error in place, record an amendment in {AMENDMENTS_FILE} (new hash "
            f"{new_hash})"
        )
    return errors, []

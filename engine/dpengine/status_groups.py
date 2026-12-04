"""Status groups (docs/design/status-endings.md, section 3.2).

A status group is declared once, in its own file, and every assertion-mode definition in the group
refers to it:

    status_groups/certified/<group id>.yml        owned by lds
    status_groups/local/<icb>/<group id>.yml      id starts with '<icb>.'

The group holds the values, whether they are ordered, the terminal values, the implausible-evidence
rules and the default end-reason precedence. Groups are plain YAML read only by dpengine, which
writes their rules into the generated resolution SQL.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .guards import check_yaml_text

STATUS_GROUPS_DIR = "status_groups"

# Every canonical end reason. departure_of_entity is presentation-only and never appears here.
END_REASONS = (
    "entity_terminated",
    "terminating_clinical_event",
    "terminating_non_clinical_event",
    "progression",
    "regression",
    "contested_or_countermanded",
    "expiry",
)
DEFAULT_PRECEDENCE = list(END_REASONS)
# Reasons an ended_by point may give: the others are applied by the engine itself.
ENDED_BY_REASONS = ("terminating_clinical_event", "terminating_non_clinical_event")

_ID = "^[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_]*)+$"
_VALUE = "^[a-z][a-z0-9_]*$"
GROUP_SCHEMA = {
    "type": "object",
    "required": ["id", "class", "owner", "values"],
    "additionalProperties": False,
    "properties": {
        "id": {"type": "string", "pattern": _ID},
        "class": {"enum": ["certified", "local"]},
        "owner": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"},
        "description": {"type": "string"},
        "values": {
            "type": "array",
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": "string", "pattern": _VALUE},
        },
        "ordered": {"type": "boolean"},
        "terminal": {"type": "boolean"},
        "terminal_values": {
            "type": "array",
            "uniqueItems": True,
            "items": {"type": "string", "pattern": _VALUE},
        },
        "transitions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["from", "to", "action"],
                "additionalProperties": False,
                "properties": {
                    "from": {
                        "oneOf": [
                            {"type": "string", "pattern": _VALUE},
                            {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": _VALUE}},
                        ]
                    },
                    "to": {"type": "string", "pattern": _VALUE},
                    "action": {"enum": ["accept", "remap", "ignore"]},
                    "as": {"type": "string", "pattern": _VALUE},
                },
            },
        },
        "unlisted": {"enum": ["accept", "ignore"]},
        "max_regression": {
            "type": "object",
            "required": ["steps", "within_days"],
            "additionalProperties": False,
            "properties": {
                "steps": {"type": "integer", "minimum": 1},
                "within_days": {"type": "integer", "minimum": 0},
            },
        },
        "end_precedence": {"type": "array", "uniqueItems": True, "items": {"enum": list(END_REASONS)}},
    },
}
_VALIDATOR = Draft202012Validator(GROUP_SCHEMA)


@dataclass
class StatusGroup:
    id: str
    klass: str
    owner: str
    values: list[str]
    ordered: bool
    terminal: bool
    terminal_values: list[str]
    transitions: list[dict]
    unlisted: str
    max_regression: dict | None
    end_precedence: list[str]
    path: Path

    @property
    def has_rules(self) -> bool:
        return bool(self.transitions) or self.max_regression is not None


def load_status_groups(root: Path) -> tuple[dict[str, StatusGroup], list[str]]:
    base = root / STATUS_GROUPS_DIR
    groups: dict[str, StatusGroup] = {}
    errs: list[str] = []
    if not base.exists():
        return groups, errs
    for path in sorted(p for p in base.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if path.name == "README.md":
            continue
        if path.suffix != ".yml":
            errs.append(f"{rel}: only .yml status group files are allowed in {STATUS_GROUPS_DIR}/")
            continue
        text = path.read_text()
        errs += check_yaml_text(rel, text)
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as exc:  # pragma: no cover - message path
            errs.append(f"{rel}: invalid YAML: {exc}")
            continue
        problems = [
            f"{rel}: {'.'.join(str(p) for p in e.path) or 'group'}: {e.message}"
            for e in sorted(_VALIDATOR.iter_errors(doc), key=lambda e: list(e.path))
        ]
        if problems:
            errs += problems
            continue
        g = StatusGroup(
            id=doc["id"],
            klass=doc["class"],
            owner=doc["owner"],
            values=list(doc["values"]),
            ordered=bool(doc.get("ordered", False)),
            terminal=bool(doc.get("terminal", False)),
            terminal_values=list(doc.get("terminal_values") or []),
            transitions=list(doc.get("transitions") or []),
            unlisted=doc.get("unlisted", "accept"),
            max_regression=doc.get("max_regression"),
            end_precedence=list(doc.get("end_precedence") or DEFAULT_PRECEDENCE),
            path=path,
        )
        errs += _check_group(rel, g, path.relative_to(base).parts)
        if g.id in groups:
            errs.append(f"{rel}: status group '{g.id}' is already defined")
        groups[g.id] = g
    return groups, errs


def _check_group(rel: str, g: StatusGroup, parts: tuple[str, ...]) -> list[str]:
    errs = []
    if g.klass == "certified":
        if g.owner != "lds":
            errs.append(f"{rel}: certified status groups are owned by 'lds'")
        if parts != ("certified", f"{g.id}.yml"):
            errs.append(
                f"{rel}: certified status group '{g.id}' must be {STATUS_GROUPS_DIR}/certified/{g.id}.yml"
            )
    elif not g.id.startswith(g.owner + "."):
        errs.append(f"{rel}: local status group id '{g.id}' must start with '{g.owner}.'")
    elif parts != ("local", g.owner, f"{g.id}.yml"):
        errs.append(
            f"{rel}: local status group '{g.id}' must be {STATUS_GROUPS_DIR}/local/{g.owner}/{g.id}.yml"
        )
    overlap = set(g.values) & set(g.terminal_values)
    if overlap:
        errs.append(f"{rel}: {sorted(overlap)} cannot be both a value and a terminal value")
    if g.terminal and (len(g.values) != 1 or g.terminal_values):
        errs.append(
            f"{rel}: a terminal group (once started, never ends) has one value and no terminal values"
        )
    if g.max_regression and not g.ordered:
        errs.append(f"{rel}: max_regression needs an ordered group")
    known = set(g.values)
    for i, t in enumerate(g.transitions):
        froms = t["from"] if isinstance(t["from"], list) else [t["from"]]
        bad = [v for v in froms + [t["to"]] if v not in known]
        if bad:
            errs.append(f"{rel}: transitions[{i}] names values not in the group: {bad}")
        if t["action"] == "remap" and t.get("as") not in known:
            errs.append(f"{rel}: transitions[{i}] remap needs 'as', one of the group's values")
        if t["action"] != "remap" and "as" in t:
            errs.append(f"{rel}: transitions[{i}] 'as' is only for remap")
        if t["to"] in froms:
            errs.append(f"{rel}: transitions[{i}] from and to are the same value")
    return errs


def group_literal(g: StatusGroup) -> str:
    """The group's settings as a Jinja literal, for generated SQL."""
    transitions = [
        {
            "from": t["from"] if isinstance(t["from"], list) else [t["from"]],
            "to": t["to"],
            "action": t["action"],
            "as": t.get("as"),
        }
        for t in g.transitions
    ]
    data = {
        "id": g.id,
        "values": g.values,
        "ordered": g.ordered,
        "terminal_values": g.terminal_values,
        "transitions": transitions,
        "unlisted": g.unlisted if g.has_rules else "accept",
        "has_rules": g.has_rules,
        "max_regression": g.max_regression,
    }
    return jinja_literal(data)


def jinja_literal(obj) -> str:
    """A Python value as a Jinja literal (dicts, lists, strings, numbers, booleans, None)."""
    if obj is None:
        return "none"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, (int, float)):
        return str(obj)
    if isinstance(obj, str):
        return json.dumps(obj)
    if isinstance(obj, (list, tuple)):
        return "[" + ", ".join(jinja_literal(x) for x in obj) + "]"
    if isinstance(obj, dict):
        return (
            "{" + ", ".join(f"{json.dumps(str(k))}: {jinja_literal(v)}" for k, v in sorted(obj.items())) + "}"
        )
    raise TypeError(f"no Jinja literal for {type(obj).__name__}")

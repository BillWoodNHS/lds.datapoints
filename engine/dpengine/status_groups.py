"""Status groups (docs/design/status-endings.md, section 3.2).

A status group is a rule book for one kind of status. Each version is its own file, and every
assertion-mode definition (and pooled convergence) pins the version it follows (stage E: a version
pinned by an approved or released phenotype never changes; a change is a new version):

    status_groups/lds/<group id>/v<N>.yml        owned by lds
    status_groups/<org>/<group id>/v<N>.yml      id starts with '<org>.'

Folders follow the owner (R28). A status group is engine configuration, not an OLAF asset, so it
carries no provenance.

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
from .registry import SHARED_OWNER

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
    "required": ["id", "version", "owner", "values"],
    "additionalProperties": False,
    "properties": {
        "id": {"type": "string", "pattern": _ID},
        "version": {"type": "integer", "minimum": 1},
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
    version: int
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
    description: str = ""

    @property
    def label(self) -> str:
        return f"{self.id} v{self.version}"

    @property
    def has_rules(self) -> bool:
        return bool(self.transitions) or self.max_regression is not None


def load_status_groups(root: Path) -> tuple[dict[tuple[str, int], StatusGroup], list[str]]:
    """Every version of every status group, by (id, version)."""
    base = root / STATUS_GROUPS_DIR
    groups: dict[tuple[str, int], StatusGroup] = {}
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
            version=doc["version"],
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
            description=doc.get("description", ""),
        )
        errs += _check_group(rel, g, path.relative_to(base).parts)
        if (g.id, g.version) in groups:
            errs.append(f"{rel}: status group '{g.label}' is already defined")
        groups[g.id, g.version] = g
    return groups, errs


def _check_group(rel: str, g: StatusGroup, parts: tuple[str, ...]) -> list[str]:
    errs = []
    if g.owner != SHARED_OWNER and not g.id.startswith(g.owner + "."):
        errs.append(f"{rel}: status group id '{g.id}' (owner {g.owner}) must start with '{g.owner}.'")
    elif len(parts) == 2:
        errs.append(
            f"{rel}: each version of a status group is its own file, "
            f"{STATUS_GROUPS_DIR}/<owner>/<group id>/v<N>.yml: move it to "
            f"{STATUS_GROUPS_DIR}/{g.owner}/{g.id}/v{g.version}.yml"
        )
    elif parts != (g.owner, g.id, f"v{g.version}.yml"):
        errs.append(
            f"{rel}: status group '{g.label}' must be {STATUS_GROUPS_DIR}/{g.owner}/{g.id}/v{g.version}.yml"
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
    if errs:
        return errs
    # the group as a state machine: one rule per (from, to), and a remap may only produce a value the
    # group would accept had it been recorded directly
    seen: dict[tuple[str, str], int] = {}
    for i, t in enumerate(g.transitions):
        for f in _froms(t):
            if (f, t["to"]) in seen:
                errs.append(
                    f"{rel}: transitions[{i}] {f}->{t['to']} is already set by transitions[{seen[f, t['to']]}];"
                    " only the first rule would ever apply"
                )
            else:
                seen[f, t["to"]] = i
    table = transition_table(g)
    for i, t in enumerate(g.transitions):
        if t["action"] != "remap":
            continue
        for f in _froms(t):
            if f != t["as"] and table[f, t["as"]][0] == "ignore":
                errs.append(
                    f"{rel}: transitions[{i}] remaps {f}->{t['to']} as '{t['as']}', but {f}->{t['as']}"
                    " recorded directly is ignored"
                )
    return errs


def _froms(t: dict) -> list[str]:
    return t["from"] if isinstance(t["from"], list) else [t["from"]]


def transition_table(g: StatusGroup) -> dict[tuple[str, str], tuple[str, str | None, str]]:
    """What the group does with value `to` asserted after value `from`, for every pair of different
    values: (action, the value applied or None, why). max_regression is left out: it depends on
    dates, not only on the two values."""
    unlisted = g.unlisted if g.has_rules else "accept"
    out = {}
    for f in g.values:
        for to in g.values:
            if f == to:
                continue
            rule = next((t for t in g.transitions if f in _froms(t) and t["to"] == to), None)
            if rule is None:
                out[f, to] = (unlisted, to if unlisted == "accept" else None, f"unlisted: {unlisted}")
            elif rule["action"] == "remap":
                out[f, to] = ("remap", rule["as"], "rule")
            else:
                out[f, to] = (rule["action"], to if rule["action"] == "accept" else None, "rule")
    return out


def group_warnings(groups: dict[tuple[str, int], StatusGroup]) -> list[str]:
    """Things a reviewer should see: a value that, once current, no later assertion can change."""
    out = []
    for g in groups.values():
        if len(g.values) < 2:
            continue
        table = transition_table(g)
        for v in g.values:
            exits = [to for (f, to), (_, applied, _) in table.items() if f == v and applied not in (None, v)]
            if not exits:
                out.append(
                    f"status group {g.label}: once '{v}' is current, no other value can follow it"
                    " (only an end event, expiry or death ends it); is that intended?"
                )
    return out


def render_group_doc(groups: dict[tuple[str, int], StatusGroup]) -> str:
    """docs/status-groups.md: each group as a state diagram, with its rules."""
    lines = [
        "<!-- GENERATED by dpengine. Do not edit: change status_groups/ and re-run `dpengine generate`. -->",
        "# Status groups",
        "",
        "Each status group is a small state machine (docs/design/status-endings.md, section 8). A state",
        "is the current value; an arrow is a later assertion that changes it, labelled with the value",
        "asserted. `[*]` is no open period: every value can start one, and terminal values, `ended_by`",
        "points, expiry and death end it. An assertion of the current value continues the period.",
        "Where unlisted transitions are accepted, only the group's rules are drawn and any other change",
        "is accepted; where they are ignored, the arrows are every change the group allows.",
        "`max_regression` is listed but not drawn, because it depends on dates.",
        "",
    ]
    for g in sorted(groups.values(), key=lambda g: (g.id, g.version)):
        table = transition_table(g)
        lines += [f"## {g.id}, version {g.version}", ""] + ([g.description, ""] if g.description else [])
        facts = [f"owner {g.owner}", "ordered" if g.ordered else "unordered"]
        if g.terminal:
            facts.append("terminal: once started, never ends")
        if g.terminal_values:
            facts.append("terminal values " + ", ".join(f"`{v}`" for v in g.terminal_values))
        if g.has_rules:
            facts.append(f"unlisted transitions: {g.unlisted}")
        if len(g.values) > 1 and (not g.has_rules or g.unlisted == "accept"):
            facts.append("any change of value not drawn is accepted")
        if g.max_regression:
            m = g.max_regression
            facts.append(
                f"max_regression: a fall of {m['steps']} or more steps within {m['within_days']} days"
                " of the last evidence is ignored"
            )
        lines += ["- " + f for f in facts] + ["", "```mermaid", "stateDiagram-v2"]
        for v in g.values:
            lines.append(f"    [*] --> {v}")
        for (f, to), (action, applied, why) in table.items():
            if applied is None or applied == f or (why != "rule" and g.unlisted != "ignore"):
                continue
            label = to if action == "accept" else f"{to} (remap)"
            lines.append(f"    {f} --> {applied}: {label}")
        for v in g.values:
            if g.terminal_values:
                lines.append(f"    {v} --> [*]: " + ", ".join(g.terminal_values))
        lines += ["```", ""]
        if g.transitions:
            lines += ["| After | Asserted | Action | Applied as |", "| --- | --- | --- | --- |"]
            for t in g.transitions:
                lines.append(
                    f"| {', '.join(_froms(t))} | {t['to']} | {t['action']} | "
                    f"{t.get('as') or (t['to'] if t['action'] == 'accept' else '')} |"
                )
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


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

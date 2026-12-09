"""Partner organisations and subscribers (docs/design/olaf-alignment.md, stage C2; R33 to R40).

    governance/organisations.yml   who may own phenotypes and hold approving authorities
    governance/subscribers.yml     which organisations receive data, which cut and which key set

An organisation's short `id` is the key for folders, phenotype ids, scopes and dbt groups; its
external codes (ODS, ONS or local, OQ47) can change without moving anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .registry import SHARED_OWNER, load_platform, load_subscribers

ORGANISATIONS_FILE = "governance/organisations.yml"
SUBSCRIBERS_FILE = "governance/subscribers.yml"
LONDON = "london"  # the London-wide authority scope: not an organisation id
ICB = "icb"
CODE_SYSTEMS = ("ods", "ons", "local")

_SLUG = "^[a-z][a-z0-9_]*$"
_ORG_SCHEMA = Draft202012Validator(
    {
        "type": "object",
        "required": ["kinds", "organisations"],
        "additionalProperties": False,
        "properties": {
            "kinds": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": _SLUG}},
            "organisations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id", "name", "kind", "codes"],
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "string", "pattern": _SLUG},
                        "name": {"type": "string"},
                        "kind": {"type": "string"},
                        "parent": {"type": "string"},
                        "codes": {
                            "type": "array",
                            "minItems": 1,
                            "items": {
                                "type": "object",
                                "required": ["system", "code"],
                                "additionalProperties": False,
                                "properties": {
                                    "system": {"enum": list(CODE_SYSTEMS)},
                                    "code": {"type": "string", "minLength": 1},
                                },
                            },
                        },
                        "github_team": {"type": "string"},
                    },
                },
            },
        },
    }
)
_SUBSCRIBER_SCHEMA = Draft202012Validator(
    {
        "type": "object",
        "required": ["id", "key_set", "commissioner_id", "accounts"],
        "additionalProperties": False,
        "properties": {
            "id": {"type": "string", "pattern": _SLUG},
            "key_set": {"type": "string", "pattern": _SLUG},
            "commissioner_id": {"type": "string", "minLength": 1},
            "accounts": {"type": "array", "items": {"type": "string"}},
            "uses": {"type": "array", "uniqueItems": True, "items": {"type": "string", "pattern": _SLUG}},
        },
    }
)


@dataclass
class Organisation:
    id: str
    name: str
    kind: str
    codes: list[dict] = field(default_factory=list)
    parent: str | None = None
    github_team: str | None = None

    @property
    def is_icb(self) -> bool:
        return self.kind == ICB


def _schema_errors(where: str, validator: Draft202012Validator, doc) -> list[str]:
    return [
        f"{where}: {'.'.join(str(p) for p in e.path) or 'file'}: {e.message}"
        for e in sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
    ]


def load_organisations(root: Path) -> tuple[dict[str, Organisation], list[str]]:
    path = root / ORGANISATIONS_FILE
    if not path.exists():
        return {}, [f"{ORGANISATIONS_FILE} is missing"]
    doc = yaml.safe_load(path.read_text()) or {}
    errs = _schema_errors(ORGANISATIONS_FILE, _ORG_SCHEMA, doc)
    if errs:
        return {}, errs
    kinds = set(doc["kinds"])
    out: dict[str, Organisation] = {}
    for o in doc["organisations"]:
        if o["id"] in out:
            errs.append(f"{ORGANISATIONS_FILE}: organisation '{o['id']}' is listed twice")
        out[o["id"]] = Organisation(**o)
    for o in out.values():
        where = f"{ORGANISATIONS_FILE}: {o.id}"
        if o.id == LONDON:
            errs.append(f"{where}: '{LONDON}' names the London-wide scope and cannot be an organisation id")
        if o.kind not in kinds:
            errs.append(f"{where}: kind '{o.kind}' is not one of kinds {sorted(kinds)}")
        if o.parent is not None:
            parent = out.get(o.parent)
            if parent is None or not parent.is_icb:
                errs.append(f"{where}: parent '{o.parent}' must be an ICB in this file")
    return out, errs


def definition_level(platform: dict, kind: str) -> str:
    """The provenance an organisation of this kind implies as a definition authority
    (governance/platform.yml `definition_levels`)."""
    levels = platform.get("definition_levels") or {}
    return levels.get(kind, levels.get("default", "local"))


def authority_errors(
    platform: dict, orgs: dict[str, Organisation], provenance: str, authority: str
) -> list[str]:
    """Why `authority` cannot be the body responsible for a definition of this `provenance`: it is not an
    organisation, or its kind implies another level. Used for phenotypes and value sets alike."""
    if not orgs:
        return []
    org = orgs.get(authority)
    if org is None:
        return [f"definition_authority '{authority}' is not an organisation (governance/organisations.yml)"]
    if not platform.get("definition_levels"):
        return []  # no levels configured: no restriction
    implied = definition_level(platform, org.kind)
    if implied != provenance:
        return [
            f"provenance '{provenance}' does not match its definition authority '{authority}' "
            f"({org.kind}, so {implied}): name the body responsible for the definition in "
            "definition_authority (governance/platform.yml definition_levels)"
        ]
    return []


def organisation_ids(root: Path) -> set[str]:
    return set(load_organisations(root)[0])


def partner_ids(root: Path) -> set[str]:
    """Organisations other than lds: those that may hold local provenance."""
    return organisation_ids(root) - {SHARED_OWNER}


def icb_ids(root: Path) -> set[str]:
    return {o.id for o in load_organisations(root)[0].values() if o.is_icb}


def check_subscribers(root: Path, orgs: dict[str, Organisation]) -> list[str]:
    """Every subscriber is an organisation, listed once, with a cut, accounts and a key set."""
    errs: list[str] = []
    seen: set[str] = set()
    uses = load_platform(root).get("approved_uses") or {}
    for s in load_subscribers(root):
        where = f"{SUBSCRIBERS_FILE}: {s.get('id', '?')}"
        problems = _schema_errors(where, _SUBSCRIBER_SCHEMA, s)
        if problems:
            errs += problems
            continue
        if s["id"] in seen:
            errs.append(f"{where}: listed twice")
        seen.add(s["id"])
        if orgs and s["id"] not in orgs:
            errs.append(f"{where}: '{s['id']}' is not an organisation ({ORGANISATIONS_FILE})")
        for use in s.get("uses") or []:
            if use not in uses:
                errs.append(f"{where}: use '{use}' is not in governance/platform.yml approved_uses")
    return errs

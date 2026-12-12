"""Access to the column contracts."""

from __future__ import annotations

from pathlib import Path

import yaml

_PATH = Path(__file__).with_name("contracts.yml")
_DOC = yaml.safe_load(_PATH.read_text())


def envelope() -> list[dict]:
    return list(_DOC["envelope"])


def payload(type_: str) -> list[dict]:
    return list(_DOC["types"][type_])


def contract_columns(type_: str) -> list[dict]:
    """Full column list for a base type (envelope first, then payload)."""
    return envelope() + payload(type_)


def definition_columns(type_: str) -> list[dict]:
    """What a definition model of a type emits: its contract, except accounting, whose definitions
    emit events (stage F4)."""
    if type_ in _DOC.get("definition_types", {}):
        return envelope() + list(_DOC["definition_types"][type_])
    return contract_columns(type_)


def latest_columns() -> list[dict]:
    """dp_canonical_latest and dp_latest (stage F5): one shape for every type, then `attributes`."""
    return list(_DOC["latest"]) + [{"name": "attributes", "data_type": "variant"}]


def canonical_metadata() -> list[dict]:
    return list(_DOC["canonical_metadata"])


def visibility_bound(type_: str) -> str:
    return _DOC["visibility_bound"][type_]

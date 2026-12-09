"""Shared test helper: give a phenotype the minimum record an approval at `level` needs."""

import json
from pathlib import Path

from dpengine.record import required_fields
from dpengine.registry import load_definitions, load_platform

_VALUES = {"effective_from": "'2026-12-01'", "review_by": "'2030-12-01'"}


def fill_record(project: Path, phenotype: str, level: int) -> None:
    """Add placeholder values for any field the minimum record at `level` needs and lacks."""
    platform = load_platform(project)
    defs, _ = load_definitions(project)
    for d in (d for d in defs if d.id == phenotype):
        missing = [f for _, f in required_fields(platform, level) if not d.dp.get(f)]
        if not missing:
            continue
        lines = d.yml_path.read_text().splitlines()
        at = next(i for i, x in enumerate(lines) if x.strip() == f"id: {phenotype}")
        indent = lines[at][: len(lines[at]) - len(lines[at].lstrip())]
        new = [f"{indent}{f}: {_VALUES.get(f, json.dumps('Test value for ' + f + '.'))}" for f in missing]
        d.yml_path.write_text("\n".join(lines[: at + 1] + new + lines[at + 1 :]) + "\n")

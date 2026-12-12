"""`dpengine new-definition`: write a contract-conformant skeleton."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from . import contracts
from .registry import ALL_TYPES, SHARED_OWNER, ender_pins, input_pins, load_definitions

_SQL_HINTS = {
    "status": "-- One row per evidencing record (an assertion): presumed_start = the clinical date, status_value\n-- one of the group's values, presumed_end and end_reason null, has_quality_flags false. The engine\n-- builds the periods and applies every ending (docs/design/status-endings.md).\n",
    "measurement": "-- One row per measurement. Keep the original value/unit and add the UCUM/SI standardised value/unit.\n",
    "relational": "-- One row per relationship: entity_key is the source entity, target_entity_key the target.\n",
    "accounting": "-- One row per event to count: event_at (a timestamp; midnight for a date) and, for tally: sum,\n-- event_amount. Declare meta.dp.accounting (measure, window, tally, tally_unit): the engine builds\n-- the periods over which the answer holds (docs/design/accounting-periods.md).\n",
    "constellation": "-- Combine other data points with ref(). List every definition you ref() in meta.dp.inputs.\n",
}


def _columns_yaml(type_: str) -> str:
    cols = contracts.definition_columns(type_)
    return "\n".join(f"      - name: {c['name']}\n        data_type: {c['data_type']}" for c in cols)


def new_definition(
    root: Path,
    *,
    type_: str,
    owner: str,
    id_: str,
    provenance: str | None = None,
    domain: str | None = None,
    version: int = 1,
) -> list[Path]:
    """A draft phenotype in its owner's folder. Provenance defaults to london for lds and local for
    a partner organisation; `validate` checks it against its definition authority."""
    if type_ not in ALL_TYPES:
        raise ValueError(f"unknown type '{type_}'")
    shared = owner == SHARED_OWNER
    provenance = provenance or ("london" if shared else "local")
    name = id_.replace(".", "_") + (f"_v{version}" if version > 1 else "")
    parts = id_.split(".")
    if shared:
        if domain and domain != parts[0]:
            raise ValueError(f"an LDS id starts with its domain: '{domain}.<name>', not '{id_}'")
        folder = root / "models/definitions" / owner / parts[0] / id_.replace(".", "_")
    else:
        if len(parts) < 3 or parts[0] != owner:
            raise ValueError(
                f"a partner organisation's id is <owner>.<domain>.<name>, e.g. '{owner}.renal.ckd_register', not '{id_}'"
            )
        folder = root / "models/definitions" / owner / parts[1] / id_.replace(".", "_")
    folder.mkdir(parents=True, exist_ok=True)

    out_type = "status" if type_ == "convergence" else type_
    group = "" if shared else f"      group: org_{owner}\n"
    authority = (
        "          definition_authority: change_me   # the national body responsible, e.g. nhs_england\n"
        if provenance == "national"
        else ""
    )
    extra = ""
    if type_ == "status":
        extra = (
            "          status:\n"
            "            group: change.me           # a status group in status_groups/\n"
            "            group_version: 1           # the version of the group it follows\n"
            "            mode: assertions           # one row per evidencing record; the engine builds periods\n"
            "            # ended_by: [{id: change.me.ender, version: 1, reason: terminating_clinical_event}]\n"
            "            # expiry: {days: 365, from: last_evidence}   # or from: start\n"
        )
    if type_ == "convergence":
        extra = (
            "          converges: status\n"
            "          converge:\n"
            "            components:           # each at the version it reads\n"
            "              - {id: change.me.component_a, version: 1}\n"
            "              - {id: change.me.component_b, version: 1}\n"
            "            rule: any_of          # any_of | all_of | min_n (add n: for min_n)\n"
            "            output: {status_group: change_me, status_value: present}\n"
        )
    if type_ == "constellation":
        extra = "          inputs: [change.me.input_definition]\n"
    if type_ == "relational":
        extra = (
            "          relationship:\n"
            "            # On any one date: one_to_one | many_to_one (patient to practice) | one_to_many | many_to_many.\n"
            "            # many_to_many promises nothing: narrow it where a patient has one target at a time.\n"
            "            cardinality: many_to_many\n"
        )
    if type_ == "accounting":
        extra = (
            "          accounting:\n"
            "            measure: change_me\n"
            "            window: {length: 12, unit: month}   # unit: minute | hour | day | week | month | year\n"
            "            tally: count                        # count | sum (of event_amount)\n"
            "            tally_unit: change_me\n"
        )
    sources = "" if type_ in ("convergence", "constellation") else "          sources: [change_me.table]\n"

    yml = (
        "version: 2\n\nmodels:\n"
        f"  - name: {name}\n"
        "    config:\n"
        "      contract: {enforced: true}\n"
        f"{group}"
        "      meta:\n"
        "        dp:\n"
        f"          id: {id_}\n"
        f"          type: {type_}\n"
        f"          provenance: {provenance}   # OLAF: national | london | local (level of the body responsible for the definition)\n"
        f"          owner: {owner}\n"
        f"{authority}"
        '          name: "change_me: a short human name"\n'
        '          purpose: "change_me: what it identifies, and why"\n'
        f"          version: {version}\n"
        "          lifecycle: draft      # draft | uat | released | retired: move on with a reviewed PR\n"
        "          role: standalone      # component | standalone\n"
        "          visibility: visible   # visible | hidden (hidden: building block only)\n"
        f"{sources}"
        f"{extra}"
        "    columns:\n"
        f"{_columns_yaml(out_type)}\n"
    )
    written = []
    yml_path = folder / f"{name}.yml"
    yml_path.write_text(yml)
    written.append(yml_path)
    if type_ != "convergence":
        sql = (
            f"-- {id_} ({type_}, v{version}), owner: {owner}\n"
            + _SQL_HINTS[type_]
            + "-- Replace the placeholder below with your logic. Contributing datasets use source(); other\n"
            + "-- data point definitions use ref(). Helpers: dp_key(), dp_lineage_json(), dp_empty().\n\n"
            + f"{{{{ dp_empty('{out_type}') }}}}\n"
        )
        sql_path = folder / f"{name}.sql"
        sql_path.write_text(sql)
        written.append(sql_path)
    return written


def new_version(root: Path, id_: str) -> tuple[list[Path], list[str]]:
    """Copy a phenotype's latest version to a draft of the next version, beside it (stage E: a
    released or approved version is frozen; a change is a new version). Returns the files written and
    the phenotypes that read the version copied: each needs its own new version, pinning this one,
    before this one can be released."""
    defs, _ = load_definitions(root)
    versions = sorted((d for d in defs if d.id == id_), key=lambda d: d.version)
    if not versions:
        raise ValueError(f"phenotype '{id_}' does not exist")
    last = versions[-1]
    n = last.version + 1
    name = id_.replace(".", "_") + f"_v{n}"
    folder = last.yml_path.parent
    written = [folder / f"{name}.yml"]
    written[0].write_text(_next_version_yaml(last.yml_path.read_text(), last.name, name, last.version, n))
    if last.sql_path.exists():
        written.append(folder / f"{name}.sql")
        written[1].write_text(_next_version_sql(last.sql_path.read_text(), last.version, n))
    model = ((yaml.safe_load(written[0].read_text()) or {}).get("models") or [{}])[0]
    dp = ((model.get("config") or {}).get("meta") or {}).get("dp") or {}
    if (model.get("name"), dp.get("version"), dp.get("lifecycle")) != (name, n, "draft"):
        for path in written:
            path.unlink()
        raise ValueError(
            f"could not set name, version and lifecycle in a copy of {last.yml_path.name}: copy it to "
            f"{name}.yml by hand and set name: {name}, version: {n}, lifecycle: draft"
        )
    readers = sorted(
        f"{d.id} v{d.version}"
        for d in defs
        if {**input_pins(d, defs), **ender_pins(d)}.get(id_) == last.version
    )
    return written, readers


def _next_version_yaml(text: str, old_name: str, name: str, old: int, n: int) -> str:
    """The copy's model name, meta.dp version and lifecycle, set on the keys directly under `dp:`
    (a citation may have its own `version:`); trailing comments kept."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        m = re.match(rf"^(\s*- name: ){re.escape(old_name)}(\s*(#.*)?)$", line)
        if m:
            lines[i] = f"{m.group(1)}{name}{m.group(2)}"
            break
    dp = next((i for i, line in enumerate(lines) if re.match(r"^\s+dp:\s*(#.*)?$", line)), None)
    if dp is None:
        return "\n".join(lines)
    indent = len(lines[dp]) - len(lines[dp].lstrip()) + 2
    for i in range(dp + 1, len(lines)):
        line = lines[i]
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break  # the end of the dp block
        if len(line) - len(line.lstrip()) != indent:
            continue
        m = re.match(rf"^(\s+version:\s*){old}(\s*(#.*)?)$", line)
        if m:
            lines[i] = f"{m.group(1)}{n}{m.group(2)}"
        m = re.match(r"^(\s+lifecycle:\s*)\w+(\s*(#.*)?)$", line)
        if m:
            lines[i] = f"{m.group(1)}draft{m.group(2)}"
    return "\n".join(lines)


def _next_version_sql(sql: str, old: int, n: int) -> str:
    """`definition_version` set to n on the line that selects it, whatever the expression's form."""
    out = []
    for line in sql.split("\n"):
        if re.search(r"\bas\s+definition_version\b", line):
            line = re.sub(rf"(?<![\w.]){old}(?![\w.])", str(n), line)
        out.append(line)
    return "\n".join(out)

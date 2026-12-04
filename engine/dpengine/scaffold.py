"""`dpengine new-definition`: write a contract-conformant skeleton."""

from __future__ import annotations

from pathlib import Path

from . import contracts
from .registry import ALL_TYPES

_SQL_HINTS = {
    "status": "-- One row per entity per period the status is presumed true.\n-- Set presumed_end to null while the status is open; use a valid end_reason when it ends.\n",
    "measurement": "-- One row per measurement. Keep the original value/unit and add the UCUM/SI standardised value/unit.\n",
    "relational": "-- One row per relationship: entity_key is the source entity, target_entity_key the target.\n",
    "accounting": "-- One row per entity per window. Anchor rolling windows on var('dp_as_of_date').\n",
    "constellation": "-- Combine other data points with ref(). List every definition you ref() in meta.dp.inputs.\n",
}


def _columns_yaml(type_: str) -> str:
    cols = contracts.contract_columns(type_)
    return "\n".join(f"      - name: {c['name']}\n        data_type: {c['data_type']}" for c in cols)


def new_definition(
    root: Path,
    *,
    type_: str,
    klass: str,
    owner: str,
    id_: str,
    domain: str | None = None,
    version: int = 1,
) -> list[Path]:
    if type_ not in ALL_TYPES:
        raise ValueError(f"unknown type '{type_}'")
    name = id_.replace(".", "_") + (f"_v{version}" if version > 1 else "")
    parts = id_.split(".")
    if klass == "certified":
        if domain and domain != parts[0]:
            raise ValueError(f"a certified id starts with its domain: '{domain}.<name>', not '{id_}'")
        folder = root / "models/definitions/certified" / parts[0] / id_.replace(".", "_")
    else:
        if len(parts) < 3 or parts[0] != owner:
            raise ValueError(
                f"a local id is <owner>.<domain>.<name>, e.g. '{owner}.renal.ckd_register', not '{id_}'"
            )
        folder = root / "models/definitions/local" / owner / parts[1] / id_.replace(".", "_")
    folder.mkdir(parents=True, exist_ok=True)

    out_type = "status" if type_ == "convergence" else type_
    group = f"      group: icb_{owner}\n" if klass == "local" else ""
    extra = ""
    if type_ == "status":
        extra = "          status:\n            group: change_me\n            contesting_groups: [change_me]\n            expiry_days: null\n"
    if type_ == "convergence":
        extra = (
            "          converges: status\n"
            "          converge:\n"
            "            components: [change.me.component_a, change.me.component_b]\n"
            "            rule: any_of          # any_of | all_of | min_n (add n: for min_n)\n"
            "            output: {status_group: change_me, status_value: present}\n"
        )
    if type_ == "constellation":
        extra = "          inputs: [change.me.input_definition]\n"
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
        f"          class: {klass}\n"
        f"          owner: {owner}\n"
        f"          version: {version}\n"
        "          stage: uat            # promote with a reviewed PR\n"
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

"""OLAF minimum record (docs/design/olaf-alignment.md, section 7; OLAF 1, section 9).

Every phenotype version carries the fields `governance/platform.yml` `minimum_record` requires at its
assurance level (its best recorded approval; 1 without one). `definition_authority` names the
organisation responsible for the definition, defaulting to the owner; the provenance its kind
implies (`definition_levels`) must match the phenotype's. `citations` record published sources.

Outputs: a catalogue page per phenotype (docs/phenotypes/<id>.md) and `dpengine export-record`.
"""

from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path

from . import assurance
from .organisations import authority_errors, load_organisations
from .registry import Definition, load_platform, olaf_layer

PAGES_DIR = "docs/phenotypes"


def _where(root: Path, d: Definition) -> str:
    return f"{d.yml_path.relative_to(root)} [{d.name}] {d.id} v{d.version}"


def required_fields(platform: dict, level: int) -> list[tuple[int, str]]:
    """(level that requires it, field) for every field required at `level`, cumulatively."""
    rules = platform.get("minimum_record") or {}
    out: list[tuple[int, str]] = []
    for at in sorted(int(k) for k in rules):
        if at <= level:
            out += [(at, f) for f in rules.get(at, rules.get(str(at))) or []]
    return out


def check(
    root: Path,
    defs: list[Definition],
    state: assurance.AssuranceState,
    today: dt.date | None = None,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) for every phenotype version's minimum record."""
    platform = load_platform(root)
    orgs, _ = load_organisations(root)
    cites = platform.get("citations") or {}
    publishers = set(cites.get("publishers") or [])
    fidelities = set(cites.get("fidelity") or [])
    no_mods = set(cites.get("needs_no_modifications") or [])
    national_ok = set(cites.get("national_evidence") or [])
    ids = {d.id for d in defs}
    today = today or dt.date.today()
    errs: list[str] = []
    warns: list[str] = []

    for d in defs:
        where = _where(root, d)
        level = state.best_level(d.id, d.version)
        for at, field in required_fields(platform, level):
            if not d.dp.get(field):
                errs.append(
                    f"{where}: at assurance level {level}; the minimum record at "
                    f"level {at} needs {field} (governance/platform.yml minimum_record)"
                )
        if "@" in str(d.dp.get("contact_role") or ""):
            errs.append(f"{where}: contact_role must be a team or role, never an email (public repository)")
        variant = d.dp.get("variant_of")
        if variant and (variant not in ids or variant == d.id):
            errs.append(f"{where}: variant_of '{variant}' must name another phenotype")

        for i, c in enumerate(d.dp.get("citations") or []):
            at = f"{where}: citations[{i}]"
            if publishers and c.get("publisher") not in publishers:
                errs.append(f"{at}: publisher '{c.get('publisher')}' is not one of {sorted(publishers)}")
            if fidelities and c.get("fidelity") not in fidelities:
                errs.append(f"{at}: fidelity '{c.get('fidelity')}' is not one of {sorted(fidelities)}")
            elif c.get("fidelity") not in no_mods and not c.get("modifications"):
                errs.append(f"{at}: fidelity '{c.get('fidelity')}' needs modifications: what was changed")

        auth = d.definition_authority
        auth_errs = authority_errors(platform, orgs, d.provenance, auth)
        errs += [f"{where}: {e}" for e in auth_errs]
        if not auth_errs and auth in orgs and d.provenance == "national" and national_ok:
            cited = [c.get("fidelity") for c in d.dp.get("citations") or [] if c.get("publisher") == auth]
            if not national_ok & set(cited):
                warns.append(
                    f"{d.id} v{d.version}: national provenance, but no citation of {auth} at "
                    f"{' or '.join(sorted(national_ok))}"
                    + (f" (its citations of {auth} are: {', '.join(cited)})" if cited else "")
                    + ": is it still nationally prescribed, or its owner's definition? (OQ42, OQ43)"
                )

        review = d.dp.get("review_by")
        if review and d.lifecycle != "retired" and str(review) < today.isoformat():
            warns.append(f"{d.id} v{d.version}: review_by {review} has passed: review it and set a new date")
    return errs, warns


# --------------------------------------------------------------------------- the record
_RECORD_FIELDS = (
    "name",
    "purpose",
    "intended_users",
    "coverage",
    "contact_role",
    "limitations",
    "variant_of",
    "effective_from",
    "review_by",
)


def _commit(root: Path) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):  # pragma: no cover - outside a checkout
        return None
    return out.stdout.strip() or None


def _assurance(state: assurance.AssuranceState, d: Definition) -> list[dict]:
    rows = [
        {
            "level": a.level,
            "use": a.use,
            "scope": a.scope,
            "authority": a.authority,
            "decided_on": a.decided_on,
            "is_as_approved": a.is_as_approved,
            "is_amended": a.amendment is not None,
            "is_established": state.authorities[a.authority].established,
        }
        for a in state.approvals
        if (a.phenotype, a.version) == (d.id, d.version) and a.authority in state.authorities
    ]
    return sorted(rows, key=lambda r: (-r["level"], r["use"], r["scope"], r["authority"]))


def export_record(root: Path, defs: list[Definition], d: Definition, state=None, commit: bool = True) -> dict:
    """The phenotype version's minimum record, for a OneLondon phenotype library."""
    state = state or assurance.check(root, defs)
    platform = load_platform(root)
    orgs, _ = load_organisations(root)
    org = orgs.get(d.definition_authority)
    record: dict = {"id": d.id, "version": d.version, "type": d.type, "model": d.name}
    record["olaf"] = {
        "layer": olaf_layer(d.type),
        "provenance": d.olaf_provenance,
        "assurance": _assurance(state, d),
    }
    record["owner"] = d.owner
    record["definition_authority"] = {
        "id": d.definition_authority,
        "name": org.name if org else None,
        "kind": org.kind if org else None,
        "codes": list(org.codes) if org else [],
    }
    for key in ("lifecycle", "role", "visibility"):
        record[key] = getattr(d, key, None) if key != "visibility" else d.dp.get("visibility", "visible")
    for key in _RECORD_FIELDS:
        record[key] = d.dp.get(key)
    record["licence"] = d.dp.get("licence") or platform.get("default_licence")
    record["citations"] = list(d.dp.get("citations") or [])
    record["terminology"] = list(d.dp.get("terminology") or [])
    record["sources"] = list(d.dp.get("sources") or [])
    record["attributes"] = d.attributes
    record["inputs"] = sorted(set(d.dp.get("inputs") or []) | set(d.component_ids))
    record["supersedes"] = list(d.dp.get("supersedes") or [])
    record["repository"] = platform.get("repository")
    record["commit"] = _commit(root) if commit else None
    return record


# --------------------------------------------------------------------------- catalogue page
def _cell(value) -> str:
    if value in (None, "", []):
        return "not recorded"
    return str(value).replace("|", "\\|").replace("\n", " ")


def page_path(d: Definition) -> str:
    """One page per phenotype id; versions share it."""
    return f"{PAGES_DIR}/{d.id}.md"


def _as_approved(a: dict) -> str:
    if a["is_as_approved"]:
        return "yes"
    return "no: amended since, to review" if a.get("is_amended") else "no: differs, to review"


def _provenance(d: Definition) -> str:
    """OLAF's provenance reads 'draft' for a draft version (R24); say so, with the level of the body
    responsible for the definition, which the version keeps once it moves on."""
    if d.olaf_provenance == d.provenance:
        return f"{d.provenance}: the level of the body responsible for the definition"
    return f"draft, while the version is a draft (R24); the body responsible is at level {d.provenance}"


def render_page(root: Path, defs: list[Definition], d: Definition, state=None) -> str:
    """docs/phenotypes/<id>.md: the minimum record of every version of a phenotype."""
    state = state or assurance.check(root, defs)
    versions = sorted((v for v in defs if v.id == d.id), key=lambda v: v.version, reverse=True)
    lines = [
        "<!-- GENERATED by dpengine. Do not edit: change the definition and run `dpengine generate`. -->",
        f"# `{d.id}`",
        "",
        "The minimum record (OLAF 1, section 9) of each version, newest first. "
        "[Catalogue of phenotypes](../catalogue.md).",
    ]
    for v in versions:
        rec = export_record(root, defs, v, state, commit=False)
        auth = rec["definition_authority"]
        pins = ", ".join(f"`{t.get('value_set')}` v{t.get('version')}" for t in rec["terminology"])
        lines += [
            "",
            f"## Version {v.version}: {_cell(rec['name'])}",
            "",
            "| Field | Value |",
            "| --- | --- |",
            f"| Type (OLAF layer) | {v.type} ({rec['olaf']['layer']}) |",
            f"| Provenance (OLAF) | {_provenance(v)} |",
            f"| Definition authority | `{auth['id']}` ({_cell(auth['name'])}) |",
            f"| Owner (maintains the code) | `{v.owner}` |",
            f"| Lifecycle, role, visibility | {v.lifecycle}, {v.role}, {rec['visibility']} |",
            f"| Purpose | {_cell(rec['purpose'])} |",
            f"| Intended users | {_cell(rec['intended_users'])} |",
            f"| Coverage | {_cell(rec['coverage'])} |",
            f"| Limitations | {_cell(rec['limitations'])} |",
            f"| Contact | {_cell(rec['contact_role'])} |",
            f"| Variant of | {_cell(rec['variant_of'])} |",
            f"| Effective from, review by | {_cell(rec['effective_from'])}, {_cell(rec['review_by'])} |",
            f"| Licence | {_cell(rec['licence'])} |",
            f"| Inputs | {_cell(', '.join(f'`{i}`' for i in rec['inputs']))} |",
            f"| Sources | {_cell(', '.join(f'`{s}`' for s in rec['sources']))} |",
            f"| Value sets | {_cell(pins)} |",
            f"| Model | `{v.name}` |",
            "",
            "**Citations**",
            "",
        ]
        if rec["citations"]:
            lines += [
                "| Publisher | Citation | Version | Fidelity | Modifications |",
                "| --- | --- | --- | --- | --- |",
            ]
            lines += [
                f"| {_cell(c.get('publisher'))} | {_cell(c.get('citation'))} | {_cell(c.get('version'))} | "
                f"{_cell(c.get('fidelity'))} | {_cell(c.get('modifications'))} |"
                for c in rec["citations"]
            ]
        else:
            lines.append("None: original work of its definition authority.")
        if rec["attributes"]:
            take = any("take" in a for a in rec["attributes"])  # status: start or end (stage F3)
            lines += [
                "",
                "**Attributes** (columns after the type's contract, packed in canonical `attributes`; "
                "read one with `dp_attr()`)",
                "",
                "| Attribute | Type | Take | Meaning | Values |"
                if take
                else "| Attribute | Type | Meaning | Values |",
                "| --- | --- | --- | --- | --- |" if take else "| --- | --- | --- | --- |",
            ]
            lines += [
                f"| `{a['name']}` | {a['data_type']} | "
                + (f"{a.get('take', '')} | " if take else "")
                + f"{_cell(a['description'])} | "
                + (_cell("; ".join(f"`{k}`: {m}" for k, m in a["values"].items())) if a.get("values") else "")
                + " |"
                for a in rec["attributes"]
            ]
        level = state.best_level(v.id, v.version)
        lines += ["", f"**Assurance:** level {level} (its best approval; level 1 without one)", ""]
        if rec["olaf"]["assurance"]:
            lines += [
                "| Level | Use | Scope | Authority | Decided on | As approved | Authority established |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
            lines += [
                f"| {a['level']} | {a['use']} | {a['scope']} | `{a['authority']}` | {a['decided_on']} | "
                f"{_as_approved(a)} | {'yes' if a['is_established'] else 'no'} |"
                for a in rec["olaf"]["assurance"]
            ]
        else:
            lines.append("No approvals.")
    return "\n".join(lines) + "\n"

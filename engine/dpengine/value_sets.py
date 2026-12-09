"""Interim value sets (docs/design/structure-and-value-sets.md, section 4).

A value set is a pair of files under `seeds/value_sets/`:

    seeds/value_sets/lds/<domain>/vs_<id_underscored>.csv        value_set_version,code
    seeds/value_sets/lds/<domain>/vs_<id_underscored>.yml        dbt seed properties, meta.value_set
    seeds/value_sets/<org>/<domain>/vs_<id_underscored>.{csv,yml}

Folders follow the owner (R28). A value set is an OLAF cluster and carries an OLAF provenance.

dbt loads the CSVs as seeds; `dpengine generate` unions them into `dp_value_sets`, the shape agreed
with the ontology project (value_set_id, value_set_version, code_system, code). Definitions pin a
version in `meta.dp.terminology` and read codes with `{{ dp_value_set('<id>') }}`, so the switch to
the ontology source changes one generated model and nothing else.

The YAML is a dbt properties file in a partner-writable folder, so its shape is checked strictly:
nothing but the metadata block may appear in it.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import yaml

from .guards import check_yaml_text
from .registry import SHARED_OWNER, Definition, load_platform

VALUE_SETS_DIR = "seeds/value_sets"
CODE_SYSTEMS = ("snomed", "icd10", "opcs4", "dmd", "local")
PROVENANCES = ("national", "london", "local")
CSV_HEADER = ["value_set_version", "code"]
_ID_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_CALL_RE = re.compile(r"\bdp_value_set\s*\(([^)]*)\)")
_LITERAL_RE = re.compile(r"^\s*'([^']+)'\s*$")


@dataclass
class ValueSet:
    id: str
    provenance: str
    owner: str
    code_system: str
    versions: list[str]
    yml_path: Path
    rows: list[tuple[str, str]] = field(default_factory=list)
    authority: str | None = None  # the body responsible for the list; default: the owner

    @property
    def definition_authority(self) -> str:
        return self.authority or self.owner

    @property
    def seed_name(self) -> str:
        return seed_name(self.id)

    @property
    def csv_path(self) -> Path:
        return self.yml_path.with_suffix(".csv")


def seed_name(value_set_id: str) -> str:
    return "vs_" + value_set_id.replace(".", "_")


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _read_rows(text: str) -> tuple[list[str], list[tuple[str, str]]]:
    reader = csv.reader(io.StringIO(text))
    rows = [r for r in reader if r]
    if not rows:
        return [], []
    return rows[0], [tuple(r) for r in rows[1:]]  # type: ignore[misc]


def _check_shape(where: str, doc) -> tuple[dict | None, str | None, list[str]]:
    """Return (meta.value_set, seed name, errors). Anything beyond the metadata is rejected."""
    if not isinstance(doc, dict) or set(doc) - {"version", "seeds"} or "seeds" not in doc:
        return None, None, [f"{where}: a value set YAML holds only 'version' and 'seeds'"]
    seeds = doc["seeds"]
    if not isinstance(seeds, list) or len(seeds) != 1 or not isinstance(seeds[0], dict):
        return None, None, [f"{where}: a value set YAML describes exactly one seed"]
    seed = seeds[0]
    errs = []
    extra = set(seed) - {"name", "description", "config"}
    if extra:
        errs.append(f"{where}: seed keys not allowed: {sorted(extra)} (allowed: name, description, config)")
    config = seed.get("config") or {}
    if not isinstance(config, dict) or set(config) != {"meta"}:
        errs.append(f"{where}: seed config may hold only 'meta' (column types are set in dbt_project.yml)")
        return None, seed.get("name"), errs
    meta = config["meta"]
    if not isinstance(meta, dict) or set(meta) != {"value_set"} or not isinstance(meta["value_set"], dict):
        errs.append(f"{where}: config.meta holds only a 'value_set' block")
        return None, seed.get("name"), errs
    return meta["value_set"], seed.get("name"), errs


def load_value_sets(root: Path) -> tuple[list[ValueSet], list[str]]:
    base = root / VALUE_SETS_DIR
    if not base.exists():
        return [], []
    sets: list[ValueSet] = []
    errs: list[str] = []
    platform = load_platform(root)
    from .organisations import authority_errors, load_organisations

    orgs, _ = load_organisations(root)

    for path in sorted(p for p in base.rglob("*") if p.is_file()):
        rel = _rel(root, path)
        if path.name == "README.md":
            continue
        if path.suffix not in (".csv", ".yml"):
            errs.append(f"{rel}: only .csv and .yml value set files are allowed in {VALUE_SETS_DIR}/")
        elif not path.with_suffix(".yml" if path.suffix == ".csv" else ".csv").exists():
            errs.append(f"{rel}: a value set needs both a .csv and a .yml with the same name")

    for yml in sorted(base.rglob("*.yml")):
        rel = _rel(root, yml)
        try:
            doc = yaml.safe_load(yml.read_text())
        except yaml.YAMLError as exc:  # pragma: no cover - message path
            errs.append(f"{rel}: invalid YAML: {exc}")
            continue
        errs += check_yaml_text(rel, yml.read_text())
        vs, name, shape_errs = _check_shape(rel, doc)
        errs += shape_errs
        if vs is None:
            continue
        missing = {"id", "provenance", "owner", "code_system", "versions"} - set(vs)
        extra = set(vs) - {
            "id",
            "provenance",
            "owner",
            "definition_authority",
            "code_system",
            "versions",
            "description",
        }
        if missing or extra:
            errs.append(
                f"{rel}: value_set needs id, provenance, owner, code_system, versions (missing "
                f"{sorted(missing)}, not allowed {sorted(extra)})"
            )
            continue
        vid = str(vs["id"])
        if not _ID_RE.match(vid):
            errs.append(f"{rel}: value set id '{vid}' must be dotted snake_case")
            continue
        if vs["code_system"] not in CODE_SYSTEMS:
            errs.append(f"{rel}: code_system must be one of {', '.join(CODE_SYSTEMS)}")
        versions = []
        for v in vs["versions"] or []:
            ver = str(v.get("version", "")) if isinstance(v, dict) else ""
            if not _VERSION_RE.match(ver) or not isinstance(v, dict) or not v.get("source"):
                errs.append(f"{rel}: each version needs a 'version' (letters, digits, . _ -) and a 'source'")
                continue
            versions.append(ver)
        if not versions or len(versions) != len(set(versions)):
            errs.append(f"{rel}: versions must be listed once each, at least one")
        if name != seed_name(vid) or yml.stem != seed_name(vid):
            errs.append(f"{rel}: seed and file must be named '{seed_name(vid)}' for id '{vid}'")
        prov, owner = str(vs["provenance"]), str(vs["owner"])
        errs += _check_folder(rel, vid, owner, yml.relative_to(base).parts)
        if prov not in PROVENANCES:
            errs.append(f"{rel}: provenance must be one of {', '.join(PROVENANCES)}")
        elif orgs and owner not in orgs:
            errs.append(f"{rel}: owner '{owner}' is not an organisation (governance/organisations.yml)")
        else:
            authority = str(vs.get("definition_authority") or owner)
            errs += [f"{rel}: {e}" for e in authority_errors(platform, orgs, prov, authority)]

        item = ValueSet(
            vid, prov, owner, str(vs["code_system"]), versions, yml, authority=vs.get("definition_authority")
        )
        if item.csv_path.exists():
            header, rows = _read_rows(item.csv_path.read_text())
            crel = _rel(root, item.csv_path)
            if header != CSV_HEADER:
                errs.append(f"{crel}: header must be exactly {','.join(CSV_HEADER)}")
            else:
                item.rows = rows
                if any(len(r) != 2 or not r[1].strip() for r in rows):
                    errs.append(f"{crel}: every row needs a version and a code")
                if len(rows) != len(set(rows)):
                    errs.append(f"{crel}: duplicate rows")
                in_csv = {r[0] for r in rows}
                if in_csv != set(versions):
                    errs.append(
                        f"{crel}: versions in the CSV {sorted(in_csv)} != versions declared {sorted(versions)}"
                    )
        sets.append(item)

    seen: dict[str, ValueSet] = {}
    for s in sets:
        if s.id in seen:
            errs.append(f"{_rel(root, s.yml_path)}: value set id '{s.id}' is already defined")
        seen[s.id] = s
    return sets, errs


def _check_folder(rel: str, vid: str, owner: str, parts: tuple[str, ...]) -> list[str]:
    """Folders follow the owner: lds/<domain>/ with id <domain>.<...>; <org>/<domain>/ with id
    <org>.<domain>.<...>."""
    parts = parts[:-1]
    segs = vid.split(".")
    if owner == SHARED_OWNER:
        if len(parts) != 2 or parts[0] != owner or not vid.startswith(parts[1] + "."):
            return [
                f"{rel}: value set '{vid}' (owner {owner}) must sit in {VALUE_SETS_DIR}/{owner}/{segs[0]}/"
            ]
        return []
    if len(segs) < 3 or segs[0] != owner:
        return [f"{rel}: value set id '{vid}' must start with '{owner}.<domain>.'"]
    if parts != (owner, segs[1]):
        return [f"{rel}: value set '{vid}' (owner {owner}) must sit in {VALUE_SETS_DIR}/{owner}/{segs[1]}/"]
    return []


def value_set_calls(sql: str) -> tuple[set[str], list[str]]:
    """Value set ids read by a definition's SQL, and calls whose argument is not a literal."""
    ids, bad = set(), []
    for m in _CALL_RE.finditer(sql):
        lit = _LITERAL_RE.match(m.group(1))
        if lit:
            ids.add(lit.group(1))
        else:
            bad.append(m.group(0))
    return ids, bad


def check_definitions(root: Path, defs: list[Definition], sets: list[ValueSet]) -> list[str]:
    """terminology pins exist, match the SQL, and respect ownership."""
    by_id = {s.id: s for s in sets}
    errs: list[str] = []
    for d in defs:
        where = f"{_rel(root, d.yml_path)} [{d.name}]"
        pins = d.dp.get("terminology", []) or []
        declared = [t.get("value_set") for t in pins]
        if len(declared) != len(set(declared)):
            errs.append(f"{where}: a value set is pinned more than once in terminology")
        for t in pins:
            vs = by_id.get(t.get("value_set"))
            if vs is None:
                errs.append(
                    f"{where}: terminology names value set '{t.get('value_set')}', which does not exist"
                )
                continue
            if str(t.get("version")) not in vs.versions:
                errs.append(
                    f"{where}: value set '{vs.id}' has no version '{t.get('version')}' "
                    f"(versions: {', '.join(vs.versions)})"
                )
            if d.is_shared and vs.owner != SHARED_OWNER:
                errs.append(
                    f"{where}: an LDS-owned phenotype may use only LDS-owned value sets, not '{vs.id}'"
                )
            elif not d.is_shared and vs.owner not in (SHARED_OWNER, d.owner):
                errs.append(
                    f"{where}: value set '{vs.id}' belongs to {vs.owner}; use an LDS-owned one or your own"
                )
        if d.type == "convergence" or not d.sql_path.exists():
            continue
        used, bad = value_set_calls(d.sql_path.read_text())
        for b in bad:
            errs.append(f"{where}: {b}: name the value set as a quoted literal")
        if used != set(declared):
            errs.append(
                f"{where}: terminology declares {sorted(declared)} but the SQL reads {sorted(used)} "
                "with dp_value_set()"
            )
    return errs


# --------------------------------------------------------------------------- immutability vs a base ref
def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)


def _base_pins(root: Path, base: str) -> set[tuple[str, str]]:
    """(value set id, version) pinned by a released phenotype at the base ref."""
    out = _git(root, "ls-tree", "-r", "--name-only", base, "models/definitions").stdout.split()
    pins = set()
    for path in out:
        if not path.endswith(".yml"):
            continue
        try:
            doc = yaml.safe_load(_git(root, "show", f"{base}:{path}").stdout) or {}
        except yaml.YAMLError:  # pragma: no cover - a broken base file pins nothing
            continue
        for model in (doc.get("models") or []) if isinstance(doc, dict) else []:
            dp = ((model.get("config") or {}).get("meta") or {}).get("dp") or {}
            if dp.get("lifecycle") == "released":
                for t in dp.get("terminology") or []:
                    pins.add((str(t.get("value_set")), str(t.get("version"))))
    return pins


def check_pinned_unchanged(root: Path, base: str) -> list[str]:
    """A version pinned by a released phenotype at the base may not change: add a new version. The
    current rows are found by value set id, so moving a value set's files is not a change."""
    pins = _base_pins(root, base)
    if not pins:
        return []
    errs = []
    current = {s.id: s for s in load_value_sets(root)[0]}
    paths = _git(root, "ls-tree", "-r", "--name-only", base, VALUE_SETS_DIR).stdout.split()
    for path in (p for p in paths if p.endswith(".yml")):
        try:
            doc = yaml.safe_load(_git(root, "show", f"{base}:{path}").stdout)
            vid = str(doc["seeds"][0]["config"]["meta"]["value_set"]["id"])
        except (yaml.YAMLError, KeyError, IndexError, TypeError):
            continue
        csv_path = str(PurePosixPath(path).with_suffix(".csv"))
        _, before = _read_rows(_git(root, "show", f"{base}:{csv_path}").stdout)
        now = current.get(vid)
        after = now.rows if now else []
        where = _rel(root, now.csv_path) if now else csv_path
        for _, ver in sorted(p for p in pins if p[0] == vid):
            if {r for r in before if r[0] == ver} != {r for r in after if r[0] == ver}:
                errs.append(
                    f"{where}: version '{ver}' of '{vid}' is pinned by a released phenotype and may not "
                    "change: add a new version and move the pin"
                )
    return errs

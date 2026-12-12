"""Load definitions, subscribers and subscriptions from the repository."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

LIFECYCLES = ("draft", "uat", "released", "retired")
# What each lifecycle state may read: a phenotype reads only inputs built where it is built.
MAY_READ = {
    "draft": ("draft", "uat", "released"),
    "uat": ("uat", "released"),
    "released": ("released",),
    "retired": LIFECYCLES,
}
SHARED_OWNER = "lds"  # phenotypes, value sets and status groups every subscriber relies on
BASE_TYPES = ("status", "measurement", "relational", "accounting", "constellation")
ALL_TYPES = BASE_TYPES + ("convergence",)
COMPOSITE_TYPES = ("constellation", "convergence")
DATE_KEYS = ("effective_from", "review_by")


def olaf_layer(type_: str) -> str:
    """The OLAF layer of a type (docs/olaf-crosswalk.md): a rule over other phenotypes is a
    composite phenotype; anything else is a phenotype."""
    return "composite_phenotype" if type_ in COMPOSITE_TYPES else "phenotype"


CONVERGENCE_DIR = "models/generated/convergence"
STATUS_DIR = "models/generated/status"
ACCOUNTING_DIR = "models/generated/accounting"


@dataclass
class Definition:
    name: str  # dbt model name
    yml_path: Path
    dp: dict  # the meta.dp block
    columns: list  # [{name, data_type}, ...] as declared in the YAML
    contract_enforced: bool
    group: str | None

    @property
    def id(self) -> str:
        return self.dp.get("id", "")

    @property
    def version(self) -> int:
        return self.dp.get("version", 0)

    @property
    def type(self) -> str:
        return self.dp.get("type", "")

    @property
    def lifecycle(self) -> str:
        return self.dp.get("lifecycle", "")

    @property
    def provenance(self) -> str:
        """OLAF provenance: the level of the body responsible for the definition."""
        return self.dp.get("provenance", "")

    @property
    def olaf_provenance(self) -> str:
        """OLAF's provenance label, which reads 'draft' while the version is a draft (R24)."""
        return "draft" if self.lifecycle == "draft" else self.provenance

    @property
    def owner(self) -> str:
        return self.dp.get("owner", "")

    @property
    def is_shared(self) -> bool:
        """Owned by LDS for every subscriber (the old 'certified' class)."""
        return self.owner == SHARED_OWNER

    @property
    def output_type(self) -> str:
        """The type whose table this definition lands in."""
        return self.dp.get("converges") if self.type == "convergence" else self.type

    @property
    def role(self) -> str:
        return self.dp.get("role", "standalone")

    @property
    def visibility(self) -> str:
        return self.dp.get("visibility", "visible")

    @property
    def own_view(self) -> bool:
        """`present.own_view`: a view of its own in dp_phenotypes even without attributes (stage F2)."""
        present = self.dp.get("present")
        return isinstance(present, dict) and present.get("own_view") is True

    @property
    def has_view(self) -> bool:
        """A view of its own in dp_phenotypes (stage F2): visible, and declares attributes or opts in."""
        return self.visibility == "visible" and bool(self.attributes or self.own_view)

    @property
    def view_name(self) -> str:
        """The view's name in the production stream; the UAT stream adds `_uat`. No version (R48)."""
        return "dp_" + self.id.replace(".", "_")

    @property
    def converge(self) -> dict:
        return self.dp.get("converge") or {}

    @property
    def components(self) -> list[dict]:
        """Convergence components in rank order, as {id, version, can_reopen} (version as pinned)."""
        out = []
        for c in self.converge.get("components", []):
            spec = {"id": c} if isinstance(c, str) else dict(c)
            spec.setdefault("can_reopen", True)
            spec.setdefault("version", None)
            out.append(spec)
        return out

    @property
    def definition_authority(self) -> str:
        """The organisation responsible for the definition; the owner unless named."""
        return self.dp.get("definition_authority") or self.owner

    @property
    def component_ids(self) -> list[str]:
        return [c["id"] for c in self.components]

    @property
    def is_assertions(self) -> bool:
        """A status definition whose rows are evidence; the engine builds its periods."""
        return self.type == "status" and (self.dp.get("status") or {}).get("mode") == "assertions"

    @property
    def is_pooled(self) -> bool:
        return self.type == "convergence" and self.converge.get("rule") == "pooled"

    @property
    def resolves(self) -> bool:
        """Periods are built by the engine's status resolution (status-endings.md)."""
        return self.is_assertions or self.is_pooled

    @property
    def status_group(self) -> str | None:
        if self.type == "status":
            return (self.dp.get("status") or {}).get("group")
        return self.converge.get("group") or (self.converge.get("output") or {}).get("status_group")

    @property
    def status_group_version(self) -> int | None:
        """The status group version a resolved point pins (stage E)."""
        block = self.dp.get("status") if self.type == "status" else self.converge
        return (block or {}).get("group_version")

    @property
    def endings(self) -> dict:
        """ended_by, end_precedence and expiry of a resolved point."""
        block = self.dp.get("status") if self.type == "status" else self.converge
        block = block or {}
        return {k: block.get(k) for k in ("ended_by", "end_precedence", "expiry")}

    @property
    def attributes(self) -> list[dict]:
        """Declared attributes, in order: the columns after the contract (stage F1). Only well-formed
        entries: a malformed block is a schema error, reported by validate, never a crash here."""
        return well_formed_attributes(self.dp.get("attributes"))

    @property
    def cardinality(self) -> str | None:
        """`relationship.cardinality` of a relational phenotype: one_to_one, many_to_one, one_to_many
        or many_to_many (sources to targets, on any one date)."""
        rel = self.dp.get("relationship")
        return rel.get("cardinality") if isinstance(rel, dict) else None

    @property
    def has_one_target(self) -> bool:
        """At most one target per source entity on any date: one_to_one or many_to_one."""
        return self.cardinality in ("one_to_one", "many_to_one")

    @property
    def has_one_source(self) -> bool:
        """At most one source entity per target on any date: one_to_one or one_to_many."""
        return self.cardinality in ("one_to_one", "one_to_many")

    @property
    def pmi_promote(self) -> bool:
        """`pmi.promote`: a column (or several) in the PMI (stage F5, R51)."""
        pmi = self.dp.get("pmi")
        return isinstance(pmi, dict) and pmi.get("promote") is True

    @property
    def pmi_columns(self) -> list[str]:
        """`pmi.columns`, by default the value the type gives (a number for measurement and accounting,
        text for the rest) and when it started to hold."""
        pmi = self.dp.get("pmi") if isinstance(self.dp.get("pmi"), dict) else {}
        cols = pmi.get("columns")
        if isinstance(cols, list) and cols:
            return [c for c in cols if isinstance(c, str)]
        number = self.output_type in ("measurement", "accounting")
        return ["value_number" if number else "value", "valid_from"]

    @property
    def compute(self) -> str | None:
        """The warehouse size class it runs on (xs to 2xl), or None for the platform's default."""
        return self.dp.get("compute")

    @property
    def incremental(self) -> bool:
        """An accounting phenotype that reads only rows loaded since the last build (dp_since())."""
        return self.type == "accounting" and self.accounting.get("incremental") is True

    @property
    def events_store_model(self) -> str | None:
        """The engine's store of every event of an incremental accounting phenotype."""
        return self.name + "__events" if self.incremental else None

    @property
    def periods_build_model(self) -> str | None:
        """The table an incremental accounting phenotype's periods are rebuilt in, with a marker row
        per rebuilt patient; `output_model` is a view of it without the markers."""
        return self.name + "__periods_build" if self.incremental else None

    @property
    def accounting(self) -> dict:
        """An accounting phenotype's measure, window and tally (stage F4)."""
        return self.dp.get("accounting") or {}

    @property
    def builds_periods(self) -> bool:
        """The engine builds this definition's periods from its rows: status assertions, accounting
        events."""
        return self.is_assertions or self.type == "accounting"

    @property
    def output_model(self) -> str:
        """The model holding this definition's periods or rows (what canonical tables read)."""
        return self.name + "__periods" if self.builds_periods else self.name

    @property
    def steps_model(self) -> str:
        return self.name + "__steps"

    @property
    def is_released(self) -> bool:
        return self.lifecycle == "released"

    @property
    def sql_path(self) -> Path:
        """The model SQL beside the YAML (hand-written definitions)."""
        return self.yml_path.with_name(self.name + ".sql")

    def generated_sql_path(self, root: Path) -> Path:
        """Where dpengine writes a convergence definition's SQL."""
        return root / CONVERGENCE_DIR / (self.name + ".sql")


def well_formed_attributes(value) -> list[dict]:
    """The entries of an `attributes` block that have a text name and data_type."""
    if not isinstance(value, list):
        return []
    return [
        a
        for a in value
        if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("data_type"), str)
    ]


def load_platform(root: Path) -> dict:
    """governance/platform.yml: platform-wide settings (death_point, definition_levels, ...)."""
    path = root / "governance" / "platform.yml"
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text()) or {}
    return doc if isinstance(doc, dict) else {}


def load_definitions(root: Path) -> tuple[list[Definition], list[str]]:
    errors: list[str] = []
    defs: list[Definition] = []
    base = root / "models" / "definitions"
    for yml in sorted(list(base.rglob("*.yml")) + list(base.rglob("*.yaml"))):
        try:
            doc = yaml.safe_load(yml.read_text()) or {}
        except yaml.YAMLError as exc:  # pragma: no cover - message path
            errors.append(f"{yml}: invalid YAML: {exc}")
            continue
        if not isinstance(doc, dict):
            errors.append(f"{yml}: expected a YAML mapping with 'models:'")
            continue
        for model in doc.get("models", []) or []:
            config = model.get("config", {}) or {}
            dp = (config.get("meta", {}) or {}).get("dp")
            if dp is None:
                errors.append(f"{yml}: model '{model.get('name')}' has no config.meta.dp block")
                continue
            for key in DATE_KEYS:  # YAML reads an unquoted date as a date: the record holds text
                if isinstance(dp.get(key), dt.date):
                    dp[key] = dp[key].isoformat()
            defs.append(
                Definition(
                    name=model["name"],
                    yml_path=yml,
                    dp=dp,
                    columns=[
                        {"name": c.get("name"), "data_type": c.get("data_type")}
                        for c in (model.get("columns") or [])
                    ],
                    contract_enforced=bool((config.get("contract") or {}).get("enforced")),
                    group=config.get("group"),
                )
            )
    return defs, errors


def load_subscribers(root: Path) -> list[dict]:
    """governance/subscribers.yml: organisations that receive data (checked in organisations.py)."""
    path = root / "governance" / "subscribers.yml"
    if not path.exists():
        return []
    return (yaml.safe_load(path.read_text()) or {}).get("subscribers", []) or []


def load_subscriptions(root: Path) -> dict[str, list[str]]:
    """subscriber id -> list of data point ids opted out of."""
    out: dict[str, list[str]] = {}
    base = root / "governance" / "subscriptions"
    if not base.exists():
        return out
    for yml in sorted(base.glob("*.yml")):
        doc, problem = read_subscription(yml)
        if problem:  # validate reports it
            continue
        out[doc.get("subscriber", yml.stem)] = list(doc.get("exclude") or [])
    return out


def read_subscription(yml: Path) -> tuple[dict, str | None]:
    """A subscription file and what is wrong with its shape, if anything (validate reports it)."""
    try:
        doc = yaml.safe_load(yml.read_text()) or {}
    except yaml.YAMLError as e:
        return {}, f"not valid YAML ({str(e).splitlines()[0]})"
    if not isinstance(doc, dict):
        return {}, "must be a mapping with `subscriber` and `exclude`"
    if not isinstance(doc.get("exclude") or [], list):
        return doc, "`exclude` must be a list of phenotype ids"
    return doc, None


def pick_version(defs: list[Definition], phenotype_id: str, version: int | None = None) -> Definition:
    """The version a command means: `version` if given, else the released one, else the latest.
    One rule for `dpengine approve` and `dpengine export-record`."""
    versions = sorted((d for d in defs if d.id == phenotype_id), key=lambda d: d.version)
    if not versions:
        raise ValueError(f"phenotype '{phenotype_id}' does not exist")
    if version is not None:
        for d in versions:
            if d.version == version:
                return d
        raise ValueError(f"'{phenotype_id}' has no version {version}")
    released = [d for d in versions if d.is_released]
    return (released or versions)[-1]


_REF_RE = re.compile(r"\bref\(\s*['\"]([A-Za-z0-9_]+)['\"]\s*\)")


def ref_names(d: Definition) -> list[str]:
    """The model names a hand-written definition's SQL reads with ref()."""
    if not d.sql_path.exists():
        return []
    return _REF_RE.findall(d.sql_path.read_text())


def input_pins(d: Definition, defs: list[Definition]) -> dict[str, int | None]:
    """The version of each input a phenotype version is built from (stage E): a convergence's
    components as pinned; a constellation's inputs from the models its SQL refs (the model name
    carries the version). None where a component pins no version."""
    if d.type == "convergence":
        return {c["id"]: c["version"] for c in d.components}
    if d.type != "constellation":
        return {}
    by_name = {x.name: x for x in defs} | {x.output_model: x for x in defs}  # rows or the engine's periods
    out: dict[str, int | None] = {}
    for name in ref_names(d):
        x = by_name.get(name)
        if x is not None:
            out[x.id] = x.version
    return out


def ender_pins(d: Definition) -> dict[str, int | None]:
    """The version of each point a resolved status point is ended by (stage E)."""
    return {e["id"]: e.get("version") for e in d.endings["ended_by"] or []}


def find(defs: list[Definition], id_: str, version: int | None) -> Definition | None:
    return next((x for x in defs if x.id == id_ and x.version == version), None)

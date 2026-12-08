"""Load definitions, subscribers and subscriptions from the repository."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ACTIVE_STAGES = ("local", "certified")
BASE_TYPES = ("status", "measurement", "relational", "accounting", "constellation")
ALL_TYPES = BASE_TYPES + ("convergence",)
COMPOSITE_TYPES = ("constellation", "convergence")


def olaf_layer(type_: str) -> str:
    """The OLAF layer of a type (docs/olaf-crosswalk.md): a rule over other phenotypes is a
    composite phenotype; anything else is a phenotype."""
    return "composite phenotype" if type_ in COMPOSITE_TYPES else "phenotype"


CONVERGENCE_DIR = "models/generated/convergence"
STATUS_DIR = "models/generated/status"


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
    def stage(self) -> str:
        return self.dp.get("stage", "")

    @property
    def klass(self) -> str:
        return self.dp.get("class", "")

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
    def converge(self) -> dict:
        return self.dp.get("converge") or {}

    @property
    def components(self) -> list[dict]:
        """Convergence components in rank order, as {id, can_reopen}."""
        out = []
        for c in self.converge.get("components", []):
            spec = {"id": c} if isinstance(c, str) else dict(c)
            spec.setdefault("can_reopen", True)
            out.append(spec)
        return out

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
    def endings(self) -> dict:
        """ended_by, end_precedence and expiry of a resolved point."""
        block = self.dp.get("status") if self.type == "status" else self.converge
        block = block or {}
        return {k: block.get(k) for k in ("ended_by", "end_precedence", "expiry")}

    @property
    def output_model(self) -> str:
        """The model holding this definition's periods or rows (what canonical tables read)."""
        return self.name + "__periods" if self.is_assertions else self.name

    @property
    def steps_model(self) -> str:
        return self.name + "__steps"

    @property
    def is_active(self) -> bool:
        return self.stage in ACTIVE_STAGES

    @property
    def sql_path(self) -> Path:
        """The model SQL beside the YAML (hand-written definitions)."""
        return self.yml_path.with_name(self.name + ".sql")

    def generated_sql_path(self, root: Path) -> Path:
        """Where dpengine writes a convergence definition's SQL."""
        return root / CONVERGENCE_DIR / (self.name + ".sql")


def load_platform(root: Path) -> dict:
    """governance/platform.yml: platform-wide settings (death_point)."""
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
        doc = yaml.safe_load(yml.read_text()) or {}
        out[doc.get("subscriber", yml.stem)] = list(doc.get("exclude", []) or [])
    return out


def active_versions(defs: list[Definition]) -> dict[str, Definition]:
    return {d.id: d for d in defs if d.is_active}

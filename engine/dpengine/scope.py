"""`dpengine scope`: which owners' files a change touches, and whether it mixes them.

One pull request changes one owner's files. That keeps review routing (CODEOWNERS, and later the
partner-quorum check) unambiguous and stops a partner change from carrying platform changes with it.

Scopes:
  local:<icb>         models/definitions/local/<icb>/**, seeds/value_sets/local/<icb>/**,
                      status_groups/local/<icb>/**
  subscription:<icb>  governance/subscriptions/<icb>.yml
  certified           models/definitions/certified/**, seeds/value_sets/certified/**,
                      status_groups/certified/**
  generated           dpengine output (checked by `dpengine generate --check`, not owned)
  changelog           CHANGELOG.md
  platform            everything else (engine, macros, foundation, presented, CI, governance, docs)
"""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

_GENERATED_PREFIXES = ("models/canonical/", "models/generated/", "macros/generated/", "tests/generated/")
_HAND_WRITTEN = {"models/canonical/schema.yml"}  # tests on the generated tables
_GENERATED_FILES = {"docs/catalogue.md", "docs/status-groups.md"}
_NEUTRAL = {"generated", "changelog"}
_LOCAL = ("models", "definitions", "local")
_CERTIFIED = ("models", "definitions", "certified")
_VS_LOCAL = ("seeds", "value_sets", "local")
_VS_CERTIFIED = ("seeds", "value_sets", "certified")


def classify(path: str) -> str:
    p = PurePosixPath(path)
    s = p.as_posix()
    if (s.startswith(_GENERATED_PREFIXES) and s not in _HAND_WRITTEN) or s in _GENERATED_FILES:
        return "generated"
    if s == "CHANGELOG.md":
        return "changelog"
    parts = p.parts
    if parts[:3] in (_LOCAL, _VS_LOCAL) and len(parts) > 4:
        return f"local:{parts[3]}"
    if parts[:3] in (_CERTIFIED, _VS_CERTIFIED):
        return "certified"
    if parts[:2] == ("status_groups", "local") and len(parts) > 3:
        return f"local:{parts[2]}"
    if parts[:2] == ("status_groups", "certified"):
        return "certified"
    if parts[:2] == ("governance", "subscriptions") and len(parts) == 3 and p.suffix == ".yml":
        return f"subscription:{p.stem}"
    return "platform"


def check_scope(paths: list[str], require_changelog: bool = False) -> tuple[list[str], list[str]]:
    """Return (owned scopes touched, errors)."""
    all_scopes = {classify(p) for p in paths}
    scopes = sorted(all_scopes - _NEUTRAL)
    errors: list[str] = []

    icbs = sorted({s.split(":", 1)[1] for s in scopes if s.startswith(("local:", "subscription:"))})
    if len(icbs) > 1:
        errors.append(
            f"changes files of more than one ICB ({', '.join(icbs)}): split into one pull request per ICB"
        )
    partner = [s for s in scopes if s.startswith(("local:", "subscription:"))]
    if partner and "platform" in scopes:
        errors.append(
            f"mixes partner files ({', '.join(partner)}) with platform files: raise the platform change separately"
        )
    subscriptions = [s for s in scopes if s.startswith("subscription:")]
    if subscriptions and ("certified" in scopes or "platform" in scopes):
        errors.append("a subscription (opt-out) change may only travel with the same ICB's local definitions")
    if require_changelog and scopes and "changelog" not in all_scopes:
        errors.append("no CHANGELOG.md entry: add one line describing the change")
    return scopes, errors


def changed_files(root: Path, base: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line.strip()]


def _domain_dir(path: str) -> str | None:
    """The domain folder a definition path sits in, or None."""
    parts = PurePosixPath(path).parts
    if parts[:3] in (_CERTIFIED, _VS_CERTIFIED) and len(parts) > 4:
        return "/".join(parts[:4])
    if parts[:3] in (_LOCAL, _VS_LOCAL) and len(parts) > 5:
        return "/".join(parts[:5])
    return None


def new_domains(root: Path, base: str, paths: list[str]) -> list[str]:
    """Domain folders that the change creates (absent at the base). Reported for the reviewer to check
    that no existing domain fits; domains are not a fixed list."""
    out = []
    for folder in sorted({d for d in (_domain_dir(p) for p in paths) if d}):
        exists = (
            subprocess.run(
                ["git", "cat-file", "-e", f"{base}:{folder}"], cwd=root, capture_output=True
            ).returncode
            == 0
        )
        if not exists:
            out.append(folder)
    return out

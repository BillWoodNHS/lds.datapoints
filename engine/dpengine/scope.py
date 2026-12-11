"""`dpengine scope`: which owners' files a change touches, and whether it mixes them.

One pull request changes one owner's files. That keeps review routing (CODEOWNERS, and later the
partner-quorum check) unambiguous and stops a partner change from carrying platform changes with it.

Scopes (folders follow the owner, R28):
  owner:<org>         models/definitions/<org>/**, seeds/value_sets/<org>/**, status_groups/<org>/**
                      (a partner organisation in governance/organisations.yml)
  owner:lds           the same folders for lds: phenotypes shared by every subscriber
  subscription:<sub>  governance/subscriptions/<subscriber>.yml
  approval:<authority> governance/assurance/<authority>/** (an approving authority's records, R31)
  generated           dpengine output (checked by `dpengine generate --check`, not owned)
  changelog           CHANGELOG.md
  platform            everything else (engine, macros, foundation, presented, CI, governance, docs)
"""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

_GENERATED_PREFIXES = (
    "models/canonical/",
    "models/generated/",
    "models/phenotypes/",
    "macros/generated/",
    "tests/generated/",
)
_HAND_WRITTEN = {"models/canonical/schema.yml"}  # tests on the generated tables
_GENERATED_FILES = {"docs/catalogue.md", "docs/status-groups.md"}
_NEUTRAL = {"generated", "changelog"}
_SHARED = "owner:lds"
# (folder parts, length of the owned prefix): models/definitions/<owner>/<domain>/..., etc.
_OWNED = (
    (("models", "definitions"), 4),
    (("seeds", "value_sets"), 4),
    (("status_groups",), 3),
)


def _owner(parts: tuple[str, ...]) -> str | None:
    for prefix, depth in _OWNED:
        if parts[: len(prefix)] == prefix and len(parts) >= depth:
            return parts[len(prefix)]
    return None


def classify(path: str) -> str:
    p = PurePosixPath(path)
    s = p.as_posix()
    if (s.startswith(_GENERATED_PREFIXES) and s not in _HAND_WRITTEN) or s in _GENERATED_FILES:
        return "generated"
    if s.startswith("docs/phenotypes/"):  # catalogue pages (dpengine generate)
        return "generated"
    if s == "CHANGELOG.md":
        return "changelog"
    parts = p.parts
    owner = _owner(parts)
    if owner:
        return f"owner:{owner}"
    if parts[:2] == ("governance", "subscriptions") and len(parts) == 3 and p.suffix == ".yml":
        return f"subscription:{p.stem}"
    if parts[:2] == ("governance", "assurance") and len(parts) >= 4:
        return f"approval:{parts[2]}"
    return "platform"


def check_scope(paths: list[str], require_changelog: bool = False) -> tuple[list[str], list[str]]:
    """Return (owned scopes touched, errors)."""
    all_scopes = {classify(p) for p in paths}
    scopes = sorted(all_scopes - _NEUTRAL)
    errors: list[str] = []

    partner = [s for s in scopes if s.startswith(("owner:", "subscription:")) and s != _SHARED]
    orgs = sorted({s.split(":", 1)[1] for s in partner})
    if len(orgs) > 1:
        errors.append(
            f"changes files of more than one partner organisation ({', '.join(orgs)}): "
            "split into one pull request per organisation"
        )
    if partner and "platform" in scopes:
        errors.append(
            f"mixes partner files ({', '.join(partner)}) with platform files: raise the platform change separately"
        )
    subscriptions = [s for s in scopes if s.startswith("subscription:")]
    if subscriptions and (_SHARED in scopes or "platform" in scopes):
        errors.append(
            "a subscription (opt-out) change may only travel with the same organisation's phenotypes"
        )
    approvals = [s for s in scopes if s.startswith("approval:")]
    if approvals and len(scopes) > 1:
        errors.append(
            f"an approval ({', '.join(approvals)}) is its own change: one authority's records, "
            "never with the phenotypes it approves or other files"
        )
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
    if parts[:2] in (("models", "definitions"), ("seeds", "value_sets")) and len(parts) > 4:
        return "/".join(parts[:4])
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

"""dpengine command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .assurance import record_approval
from .freeze import check_frozen
from .generate import check_all, write_all
from .record import export_record
from .registry import ALL_TYPES, load_definitions, pick_version
from .scaffold import new_definition, new_version
from .scope import changed_files, check_scope, new_domains
from .validate import check_project


def _root(arg: str | None) -> Path:
    return Path(arg or ".").resolve()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dpengine", description="lds.datapoints engine (v0)")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="validate phenotype definitions and governance files")
    v.add_argument("--project-dir", default=".")
    v.add_argument("--manifest", help="path to dbt target/manifest.json to compare declared sources/inputs")

    g = sub.add_parser("generate", help="write generated models, macros and registries")
    g.add_argument("--project-dir", default=".")
    g.add_argument("--check", action="store_true", help="fail if committed output is stale")

    n = sub.add_parser("new-definition", help="scaffold a phenotype definition")
    n.add_argument("--project-dir", default=".")
    n.add_argument("--type", required=True, choices=ALL_TYPES)
    n.add_argument(
        "--owner", required=True, help="owner id, e.g. nel, or lds for phenotypes shared by everyone"
    )
    n.add_argument(
        "--provenance",
        choices=["national", "london", "local"],
        help="OLAF provenance, the level of the body responsible for the definition (default: london for lds, local otherwise)",
    )
    n.add_argument(
        "--id",
        required=True,
        help="lds: <domain>.<name>, e.g. qof.diabetes.register; a partner organisation: <owner>.<domain>.<name>",
    )
    n.add_argument("--domain", help="optional check: the domain the id must start with (lds)")
    n.add_argument("--version", type=int, default=1)

    nv = sub.add_parser(
        "new-version",
        help="copy a phenotype's latest version to a draft of the next one (a released or approved version is frozen)",
    )
    nv.add_argument("--project-dir", default=".")
    nv.add_argument("--id", required=True)

    sc = sub.add_parser("scope", help="which owners' files a change touches; fail if it mixes them")
    sc.add_argument("--project-dir", default=".")
    src = sc.add_mutually_exclusive_group(required=True)
    src.add_argument("--base", help="git ref to diff against, e.g. origin/main")
    src.add_argument("--files", nargs="+", help="changed paths, relative to the project")
    sc.add_argument("--require-changelog", action="store_true", help="fail without a CHANGELOG.md change")

    ap = sub.add_parser(
        "approve",
        help="record an approving authority's decision on a phenotype version (governance/assurance/)",
    )
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--authority", required=True, help="an id from governance/authorities.yml")
    ap.add_argument("--id", required=True, help="the phenotype id")
    ap.add_argument("--version", type=int, help="default: the released version, else the latest")
    ap.add_argument("--level", type=int, required=True, choices=[2, 3, 4])
    ap.add_argument("--use", required=True, help="an approved use from governance/platform.yml")
    ap.add_argument("--decided-on", required=True, help="the date of the decision, YYYY-MM-DD")
    ap.add_argument("--decision-ref", required=True, help="where the decision is minuted (not the evidence)")
    ap.add_argument("--recorded-by", required=True, help="who entered it: the approver or their delegate")
    ap.add_argument("--evidence", help="a link to the evidence pack, held outside this public repository")
    ap.add_argument("--conditions", help="conditions the authority attached")
    ap.add_argument("--replicated-in", nargs="+", help="level 4: ICBs where it was replicated")
    ap.add_argument("--recommendation-ref", help="level 4: the recommending authority's decision")

    ex = sub.add_parser("export-record", help="print a phenotype version's OLAF minimum record as JSON")
    ex.add_argument("--project-dir", default=".")
    ex.add_argument("--id", required=True, help="the phenotype id")
    ex.add_argument("--version", type=int, help="default: the released version, else the latest")
    ex.add_argument("--format", choices=["json"], default="json")

    ls = sub.add_parser("list", help="list phenotype definitions")
    ls.add_argument("--project-dir", default=".")

    args = p.parse_args(argv)
    root = _root(args.project_dir)

    if args.cmd == "validate":
        errors, warnings = check_project(root, Path(args.manifest) if args.manifest else None)
        for e in errors:
            print(f"ERROR {e}")
        for w in warnings:
            print(f"WARN {w}")
        print(f"{len(errors)} error(s)")
        return 1 if errors else 0

    if args.cmd == "generate":
        try:
            if args.check:
                stale = check_all(root)
                for s in stale:
                    print(f"STALE {s.relative_to(root)}")
                if stale:
                    print("Generated files are out of date. Run `dpengine generate` and commit the result.")
                return 1 if stale else 0
            changed = write_all(root)
        except ValueError as exc:
            print(f"ERROR {exc}")
            return 1
        for c in changed:
            print(f"wrote {c.relative_to(root)}")
        print(f"{len(changed)} file(s) changed")
        return 0

    if args.cmd == "new-definition":
        try:
            written = new_definition(
                root,
                type_=args.type,
                owner=args.owner,
                provenance=args.provenance,
                id_=args.id,
                domain=args.domain,
                version=args.version,
            )
        except ValueError as exc:
            print(f"ERROR {exc}")
            return 1
        for w in written:
            print(f"created {w.relative_to(root)}")
        if args.type == "convergence":
            print("Edit the YAML, then run `dpengine generate` to create the model SQL.")
        return 0

    if args.cmd == "new-version":
        try:
            written, readers = new_version(root, args.id)
        except ValueError as exc:
            print(f"ERROR {exc}")
            return 1
        for w in written:
            print(f"created {w.relative_to(root)} (lifecycle: draft)")
        if readers:
            print(
                "These read the version copied and pin it: to move them on, give each a new version that "
                "pins the new one (`dpengine new-version --id <id>`), approved before release:"
            )
            for r in readers:
                print(f"  {r}")
        return 0

    if args.cmd == "scope":
        paths = args.files if args.files else changed_files(root, args.base)
        scopes, errors = check_scope(paths, require_changelog=args.require_changelog)
        print(f"scope: {', '.join(scopes) or 'none'}")
        if args.base:
            for folder in new_domains(root, args.base, paths):
                name = folder.rsplit("/", 1)[1]
                print(
                    f"NOTE new domain '{name}' ({folder}): check that no existing domain fits (docs/catalogue.md)"
                )
            frozen_errors, frozen_warnings = check_frozen(root, args.base)
            errors += frozen_errors
            for w in frozen_warnings:
                print(f"WARN {w}")
        for e in errors:
            print(f"ERROR {e}")
        return 1 if errors else 0

    if args.cmd == "approve":
        try:
            path = record_approval(
                root,
                authority=args.authority,
                phenotype_id=args.id,
                version=args.version,
                level=args.level,
                use=args.use,
                decided_on=args.decided_on,
                decision_ref=args.decision_ref,
                recorded_by=args.recorded_by,
                evidence=args.evidence,
                conditions=args.conditions,
                replicated_in=args.replicated_in,
                recommendation_ref=args.recommendation_ref,
            )
        except ValueError as exc:
            print(f"ERROR {exc}")
            return 1
        print(f"recorded {path.relative_to(root)}")
        print("Run `dpengine validate` and `dpengine generate`, then raise it as its own pull request.")
        return 0

    if args.cmd == "export-record":
        defs, errs = load_definitions(root)
        try:
            d = pick_version(defs, args.id, args.version)
        except ValueError as exc:
            print(f"ERROR {exc}")
            return 1
        print(json.dumps(export_record(root, defs, d), indent=2, default=str))
        return 0

    if args.cmd == "list":
        defs, errs = load_definitions(root)
        for e in errs:
            print(f"ERROR {e}")
        for d in sorted(defs, key=lambda d: (d.id, d.version)):
            print(
                f"{d.id:40} v{d.version:<2} {d.type:13} {d.provenance:9} {d.owner:5} {d.lifecycle:9} "
                f"{d.role}/{d.visibility}"
            )
        return 0
    return 2  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

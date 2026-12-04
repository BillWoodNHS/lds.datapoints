"""dpengine command line."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .generate import check_all, write_all
from .registry import ALL_TYPES, load_definitions
from .scaffold import new_definition
from .validate import validate_project


def _root(arg: str | None) -> Path:
    return Path(arg or ".").resolve()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dpengine", description="lds.datapoints engine (v0)")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="validate definitions and governance files")
    v.add_argument("--project-dir", default=".")
    v.add_argument("--manifest", help="path to dbt target/manifest.json to compare declared sources/inputs")

    g = sub.add_parser("generate", help="write generated models, macros and registries")
    g.add_argument("--project-dir", default=".")
    g.add_argument("--check", action="store_true", help="fail if committed output is stale")

    n = sub.add_parser("new-definition", help="scaffold a definition")
    n.add_argument("--project-dir", default=".")
    n.add_argument("--type", required=True, choices=ALL_TYPES)
    n.add_argument("--class", dest="klass", required=True, choices=["local", "certified"])
    n.add_argument("--owner", required=True, help="owner id, e.g. nel, or lds for London-level work")
    n.add_argument("--id", required=True, help="definition id, e.g. qof.diabetes.register")
    n.add_argument("--domain", help="certified folder domain (defaults to first id segment)")
    n.add_argument("--version", type=int, default=1)

    ls = sub.add_parser("list", help="list definitions")
    ls.add_argument("--project-dir", default=".")

    args = p.parse_args(argv)
    root = _root(args.project_dir)

    if args.cmd == "validate":
        errors = validate_project(root, Path(args.manifest) if args.manifest else None)
        for e in errors:
            print(f"ERROR {e}")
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
        written = new_definition(
            root, type_=args.type, klass=args.klass, owner=args.owner, id_=args.id,
            domain=args.domain, version=args.version,
        )
        for w in written:
            print(f"created {w.relative_to(root)}")
        if args.type == "convergence":
            print("Edit the YAML, then run `dpengine generate` to create the model SQL.")
        return 0

    if args.cmd == "list":
        defs, errs = load_definitions(root)
        for e in errs:
            print(f"ERROR {e}")
        for d in sorted(defs, key=lambda d: (d.id, d.version)):
            print(f"{d.id:40} v{d.version:<2} {d.type:13} {d.klass:9} {d.stage:10} {d.role}/{d.visibility}")
        return 0
    return 2  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

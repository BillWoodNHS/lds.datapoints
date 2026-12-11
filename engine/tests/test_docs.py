"""The documentation keeps up with the engine.

- Every setting the engine accepts, and every fixed value it allows, is on its reference page in
  docs/reference/ (the schemas are read from the engine, so a new setting fails here until it is
  documented).
- Every relative link in the docs resolves, anchors included.
- Every Mermaid block names a known diagram type.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from dpengine import assurance, contracts, freeze, organisations, status_groups, value_sets

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "docs" / "reference"
DOCS = sorted([*(ROOT / "docs").rglob("*.md"), ROOT / "README.md", ROOT / "CONTRIBUTING.md"])


# --------------------------------------------------------------------------- reading a page
def _headings(md: str) -> list[tuple[int, str, int]]:
    """(level, text, position) of every heading outside code blocks."""
    out, fenced, pos = [], False, 0
    for line in md.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced:
            m = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
            if m:
                out.append((len(m.group(1)), m.group(2), pos))
        pos += len(line) + 1
    return out


def sections(md: str) -> dict[str, str]:
    """Each setting a heading names (`a.b`, or several separated by commas) -> the text under it, up to
    the next heading."""
    hs = _headings(md)
    out: dict[str, str] = {}
    for i, (_, text, pos) in enumerate(hs):
        end = hs[i + 1][2] if i + 1 < len(hs) else len(md)
        for name in re.findall(r"`([^`]+)`", text):
            out[name] = md[pos:end]
    return out


def _covered(page: Path, path: str, values: list = ()) -> list[str]:
    """Problems if `path` (dotted) has no section, or its leaf or fixed values are not in it."""
    secs = sections(page.read_text())
    parts = path.split(".")
    for n in range(len(parts), 0, -1):
        key = ".".join(parts[:n])
        if key in secs:
            text = secs[key]
            break
    else:
        return [f"{page.name}: no section for `{path}`"]
    problems = []
    prose = re.sub(r"```.*?```", "", text, flags=re.S)  # an example block explains nothing
    if n < len(parts) and not re.search(rf"`(?:[\w.]*\.)?{re.escape(parts[-1])}`", prose):
        problems.append(f"{page.name}: `{path}` is not described under `{key}`")
    for v in values:
        names = {f"`{v}`", f"`{str(v).lower()}`"}
        if not any(re.search(rf"^\|\s*{re.escape(x)}\s*\|", prose, flags=re.M) for x in names):
            problems.append(f"{page.name}: the value `{v}` of `{path}` has no row in a table under `{key}`")
    return problems


# --------------------------------------------------------------------------- walking a schema
def schema_paths(schema: dict, prefix: str = "") -> list[tuple[str, list]]:
    """(dotted path, fixed values) of every property in a JSON Schema, lists flattened."""
    out: list[tuple[str, list]] = []

    def resolve(ref: str) -> dict:
        node = schema
        for part in ref.removeprefix("#/").split("/"):
            node = node[part]
        return node

    def walk(s, path, seen=frozenset()):
        if not isinstance(s, dict):
            return
        if "$ref" in s and s["$ref"] not in seen:  # a recursive ref is walked once
            seen = seen | {s["$ref"]}
            walk(resolve(s["$ref"]), path, seen)
        values = list(s.get("enum") or []) + ([s["const"]] if "const" in s else [])
        if values and path:
            out.append((path, values))
        for k, v in (s.get("properties") or {}).items():
            p = f"{path}.{k}" if path else k
            out.append((p, []))
            walk(v, p, seen)
        for v in (s.get("patternProperties") or {}).values():
            walk(v, path, seen)
        for k in ("items", "additionalProperties", "then", "else"):
            if isinstance(s.get(k), dict):
                walk(s[k], path, seen)
        for k in ("oneOf", "anyOf", "allOf"):
            for x in s.get(k, []):
                walk(x, path, seen)

    walk(schema, prefix)
    merged: dict[str, list] = {}
    for p, vals in out:
        merged.setdefault(p, [])
        merged[p] += [v for v in vals if v not in merged[p]]
    return sorted(merged.items())


def test_schema_paths_follow_refs():
    schema = {
        "$defs": {"expiry": {"oneOf": [{"type": "null"}, {"properties": {"from": {"enum": ["start"]}}}]}},
        "properties": {"status": {"properties": {"expiry": {"$ref": "#/$defs/expiry"}}}},
    }
    assert dict(schema_paths(schema))["status.expiry.from"] == ["start"]


def test_schema_paths_stop_at_a_recursive_ref():
    schema = {
        "$defs": {
            "cond": {"properties": {"op": {"enum": ["and"]}, "all": {"items": {"$ref": "#/$defs/cond"}}}}
        },
        "properties": {"when": {"$ref": "#/$defs/cond"}},
    }
    paths = dict(schema_paths(schema))
    assert paths["when.op"] == ["and"] and "when.all" in paths


def _schema_cases():
    dp = json.loads((ROOT / "engine/dpengine/dp_meta.schema.json").read_text())
    pages = [
        ("definition.md", dp, ""),
        ("status-group.md", status_groups.GROUP_SCHEMA, ""),
        ("governance.md", organisations._ORG_SCHEMA.schema, ""),
        ("governance.md", organisations._SUBSCRIBER_SCHEMA.schema, "subscribers"),
        ("governance.md", assurance._AUTHORITY_SCHEMA.schema, ""),
        ("governance.md", assurance._RECORD_SCHEMA.schema, ""),
        ("governance.md", freeze._AMENDMENTS.schema, ""),
    ]
    for page, schema, prefix in pages:
        for path, values in schema_paths(schema, prefix):
            yield pytest.param(page, path, values, id=f"{page}:{path}")


@pytest.mark.parametrize("page, path, values", list(_schema_cases()))
def test_every_setting_is_documented(page, path, values):
    assert _covered(REF / page, path, values) == []


def test_value_set_settings_are_documented():
    page = REF / "value-set.md"
    problems = []
    for key in ("id", "owner", "definition_authority", "description", "versions"):
        problems += _covered(page, key)
    problems += _covered(page, "provenance", list(value_sets.PROVENANCES))
    problems += _covered(page, "code_system", list(value_sets.CODE_SYSTEMS))
    assert problems == []


def _keys(doc: dict, prefix: str = "") -> list[str]:
    out = []
    for k, v in doc.items():
        p = f"{prefix}.{k}" if prefix else str(k)
        out.append(p)
        if isinstance(v, dict):
            out += _keys(v, p)
    return out


@pytest.mark.parametrize("name", ["platform.yml", "quorum.yml"])
def test_platform_settings_are_documented(name):
    """The settings files are read by name in the engine: every key in the file is documented."""
    doc = yaml.safe_load((ROOT / "governance" / name).read_text())
    problems = [p for k in _keys(doc) for p in _covered(REF / "governance.md", k)]
    assert problems == []


def test_subscription_settings_are_documented():
    doc = yaml.safe_load((ROOT / "governance/subscriptions/sel.yml").read_text())
    assert [p for k in doc for p in _covered(REF / "governance.md", k)] == []


def test_every_column_is_documented():
    page = REF / "columns.md"
    text = page.read_text()
    types = ("status", "measurement", "relational", "accounting", "constellation")
    cols = (
        contracts.envelope()
        + contracts.canonical_metadata()
        + [c for t in types for c in contracts.payload(t)]
        + contracts.definition_columns("accounting")  # the events an accounting definition emits
    )
    names = sorted({col["name"] for col in cols})
    missing = [n for n in names if f"`{n}`" not in text]
    assert missing == []
    problems = _covered(page, "derivation", ["observed", "inferred", "induced", "converged"])
    problems += _covered(page, "end_reason", list(status_groups.END_REASONS))
    problems += _covered(page, "result_kind", ["flag", "segment", "score"])
    assert problems == []


# --------------------------------------------------------------------------- links and diagrams
def slug(heading: str) -> str:
    """GitHub's anchor for a heading."""
    parts = re.split(r"(`[^`]*`)", heading.strip().lower())
    for i, part in enumerate(parts):
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            parts[i] = part[1:-1]  # code: kept as written, underscores included
        else:  # emphasis markers go; underscores inside a word stay
            parts[i] = re.sub(r"\*+|(?<!\w)_+|_+(?!\w)", "", part)
    text = re.sub(r"[^\w\- ]", "", "".join(parts))
    return text.replace(" ", "-")


def anchors(md: str) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    for _, text, _ in _headings(md):
        s = slug(text)
        n = seen.get(s, 0)
        out.add(s if n == 0 else f"{s}-{n}")
        seen[s] = n + 1
    return out


_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")


def _links(md: str) -> list[str]:
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    md = re.sub(r"`[^`\n]*`", "", md)  # within a line: a stray backtick hides nothing
    return [m.group(1) for m in _LINK.finditer(md)]


def link_problems(page: Path) -> list[str]:
    problems = []
    for link in _links(page.read_text()):
        if re.match(r"^[a-z]+:", link):
            continue  # http:, https:, mailto:
        target, _, anchor = link.partition("#")
        path = (page.parent / target).resolve() if target else page
        if not path.exists():
            problems.append(f"{link}: no such file")
        elif anchor and path.suffix == ".md" and anchor not in anchors(path.read_text()):
            problems.append(f"{link}: no heading for #{anchor}")
    return problems


@pytest.mark.parametrize("page", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(page):
    assert link_problems(page) == []


def test_a_stray_backtick_does_not_hide_the_links_after_it():
    md = "A stray ` backtick.\n\nSee [x](missing.md).\n\nThen `code`.\n"
    assert _links(md) == ["missing.md"]


def test_a_broken_link_or_anchor_is_found(tmp_path):
    (tmp_path / "b.md").write_text("# Title\n\n## `status.mode`\n")
    page = tmp_path / "a.md"
    page.write_text(
        "[ok](b.md#statusmode) [bad anchor](b.md#status-mode) [missing](c.md) [web](https://x.org)\n"
        "`[in code](c.md)`\n```\n[in a block](c.md)\n```\n"
    )
    assert link_problems(page) == ["b.md#status-mode: no heading for #status-mode", "c.md: no such file"]


def test_a_setting_missing_from_its_section_is_found(tmp_path):
    page = tmp_path / "p.md"
    page.write_text(
        "## `mode`\n\n| `assertions` | ... |\n\nThe `periods` value is in prose, not a table row.\n\n"
        "```yaml\nmode: assertions  # `batch`\n```\n\n"
        "## `status`\n\nIts version is described in a word, not named.\n"
    )
    assert _covered(page, "mode", ["assertions", "periods", "batch"]) == [
        "p.md: the value `periods` of `mode` has no row in a table under `mode`",
        "p.md: the value `batch` of `mode` has no row in a table under `mode`",
    ]
    assert _covered(page, "status.version") == ["p.md: `status.version` is not described under `status`"]
    assert _covered(page, "absent") == ["p.md: no section for `absent`"]


_DIAGRAMS = ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "gantt", "timeline", "classDiagram")


def mermaid_problems(md: str) -> list[str]:
    """What GitHub's Mermaid would refuse, as far as a lexical check can tell: a block that names no
    diagram type, or a `;` (Mermaid ends a statement there, so label text after it fails to parse)."""
    problems = []
    for b in re.findall(r"```mermaid\n(.*?)```", md, flags=re.S):
        first = b.lstrip().split("\n", 1)[0]
        if not first.startswith(_DIAGRAMS):
            problems.append(f"no diagram type: {first}")
        problems += [f"';' ends a Mermaid statement: {line.strip()}" for line in b.split("\n") if ";" in line]
    return problems


@pytest.mark.parametrize("page", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_mermaid_blocks_parse(page):
    assert mermaid_problems(page.read_text()) == []


def test_a_semicolon_in_a_diagram_is_found():
    md = "```mermaid\nsequenceDiagram\n  L->>PR: draft the fix; scope --base prints the hashes\n```\n"
    assert mermaid_problems(md) == [
        "';' ends a Mermaid statement: L->>PR: draft the fix; scope --base prints the hashes"
    ]
    assert mermaid_problems("```mermaid\npie\n```\n") == ["no diagram type: pie"]


_ADMONITIONS = ("NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION")


def admonition_problems(md: str) -> list[str]:
    """GitHub renders `> [!KIND]` as an alert only when KIND is one of its five, the marker is alone on
    the first line of a blockquote that starts a block, and the blockquote has text after it."""
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    lines = md.split("\n")
    problems = []
    for i, line in enumerate(lines):
        m = re.match(r"^>\s*\[!(\w+)\](.*)$", line)
        if not m:
            continue
        if m.group(1) not in _ADMONITIONS:
            problems.append(f"unknown alert [!{m.group(1)}]")
        if m.group(2).strip():
            problems.append(f"text after [!{m.group(1)}] on its line")
        if i and lines[i - 1].strip():
            problems.append(f"[!{m.group(1)}] does not start a block: {lines[i - 1].strip()}")
        if i + 1 >= len(lines) or not re.match(r"^>\s*\S", lines[i + 1]):
            problems.append(f"[!{m.group(1)}] has no text")
    return problems


@pytest.mark.parametrize("page", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_admonitions_render(page):
    assert admonition_problems(page.read_text()) == []


def test_a_malformed_admonition_is_found():
    md = "- a list\n> [!WARNING]\n> text\n\n> [!INFO]\n> text\n\n> [!NOTE] inline\n\n> [!TIP]\n"
    assert admonition_problems(md) == [
        "[!WARNING] does not start a block: - a list",
        "unknown alert [!INFO]",
        "text after [!NOTE] on its line",
        "[!NOTE] has no text",
        "[!TIP] has no text",
    ]


def test_slug_matches_github():
    assert slug("`status.end_precedence`") == "statusend_precedence"
    assert slug("The minimum record (OLAF 1, section 9)") == "the-minimum-record-olaf-1-section-9"
    assert slug("🧪 Worked example: patient p2") == "-worked-example-patient-p2"
    assert slug("`__lds_is_open`") == "__lds_is_open"
    assert slug("**Bold** and _emphasis_ with snake_case") == "bold-and-emphasis-with-snake_case"

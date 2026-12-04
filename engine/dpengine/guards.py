"""Guards on partner-authored files under models/definitions/ (and on data/).

Partner SQL runs in LDS's Snowflake account, so a definition may contain only what a definition
needs: one select, reading sources with source() and data points with ref(), with a small set of
Jinja. These checks are defence in depth: the real boundary is the least-privilege build role,
which can read only declared source schemas (docs/checks.md). The SQL checks are lexical, not a
full parser, so they err on the side of rejecting.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

DEFINITIONS = Path("models") / "definitions"

# ----------------------------------------------------------------------------------------------- files
_ALWAYS_ALLOWED_SUFFIXES = {".sql", ".yml", ".md"}
_FIXTURE_SUFFIXES = {".csv"}  # only inside a fixtures/ folder of a definition


def check_file_allowlist(root: Path, model_names: set[str]) -> list[str]:
    """Only models, properties YAML, notes and unit-test fixtures in definition folders; synthetic
    CSVs only in data/. Every .sql in a definition folder must be a registered definition."""
    errs: list[str] = []
    base = root / DEFINITIONS
    for path in sorted(p for p in base.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        inner = path.relative_to(base).parts
        if path.suffix in _ALWAYS_ALLOWED_SUFFIXES:
            if path.suffix == ".sql" and path.stem not in model_names:
                errs.append(
                    f"{rel}: model file with no meta.dp definition (every model here must be registered)"
                )
            continue
        if path.suffix in _FIXTURE_SUFFIXES and "fixtures" in inner[:-1]:
            continue
        errs.append(
            f"{rel}: file type not allowed in definition folders "
            "(allowed: .sql, .yml, .md, and .csv inside a fixtures/ folder)"
        )

    data = root / "data"
    if data.exists():
        for path in sorted(p for p in data.rglob("*") if p.is_file()):
            rel = path.relative_to(root).as_posix()
            if path.name == "README.md":
                continue
            if path.relative_to(data).parts[0] != "synthetic" or path.suffix != ".csv":
                errs.append(f"{rel}: data/ may hold only synthetic CSVs under data/synthetic/")
    return errs


# ----------------------------------------------------------------------------------------------- jinja
ALLOWED_VARS = {"dp_as_of_date"}
_ALLOWED_TAGS = {"set", "endset", "if", "elif", "else", "endif", "for", "endfor"}
_FORBIDDEN_NAMES = (
    "run_query",
    "statement",
    "adapter",
    "env_var",
    "config",
    "execute",
    "api",
    "target",
    "graph",
    "load_result",
    "load_relation",
    "builtins",
    "context",
    "modules",
    "flags",
    "return",
)
_FORBIDDEN_RE = re.compile(r"\b(" + "|".join(_FORBIDDEN_NAMES) + r")\b")
_JINJA_RE = re.compile(r"\{\{(?P<expr>.*?)\}\}|\{%-?(?P<stmt>.*?)-?%\}|\{#.*?#\}", re.DOTALL)
_JINJA_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')
_VAR_CALL_RE = re.compile(r"\bvar\s*\(")
_VAR_LITERAL_RE = re.compile(r"\bvar\s*\(\s*(['\"])(\w+)\1")


def _check_jinja(where: str, text: str) -> list[str]:
    errs: list[str] = []
    for m in _JINJA_RE.finditer(text):
        content = m.group("expr") if m.group("expr") is not None else m.group("stmt")
        if content is None:  # a {# comment #}
            continue
        if m.group("stmt") is not None:
            tag = (content.strip().split() or [""])[0]
            if tag not in _ALLOWED_TAGS:
                errs.append(f"{where}: Jinja tag '{{% {tag} %}}' is not allowed in a definition")
        literal_vars = {mm.start(): mm.group(2) for mm in _VAR_LITERAL_RE.finditer(content)}
        for call in _VAR_CALL_RE.finditer(content):
            name = literal_vars.get(call.start())
            if name is None:
                errs.append(f"{where}: var() must name a variable as a literal string")
            elif name not in ALLOWED_VARS:
                errs.append(f"{where}: var('{name}') is not allowed (allowed: {sorted(ALLOWED_VARS)})")
        code = _JINJA_STRING_RE.sub("''", content)
        for bad in sorted(set(_FORBIDDEN_RE.findall(code))):
            errs.append(f"{where}: '{bad}' is not allowed in a definition")
        if "__" in code:
            errs.append(f"{where}: Jinja attribute access with '__' is not allowed")
    return errs


# ----------------------------------------------------------------------------------------------- SQL
_STATEMENT_WORDS = {
    "create",
    "alter",
    "drop",
    "grant",
    "revoke",
    "insert",
    "update",
    "delete",
    "merge",
    "truncate",
    "copy",
    "call",
    "execute",
    "undrop",
}
# Words after which "(" opens a group (subquery, list, window) rather than a function's arguments.
_NON_FUNCTION_WORDS = {
    "as", "in", "exists", "from", "join", "on", "and", "or", "not", "select", "where", "union", "all",
    "any", "some", "lateral", "then", "else", "when", "by", "with", "recursive", "over", "using",
    "having", "qualify", "between", "is", "case", "distinct", "intersect", "except", "values",
}  # fmt: skip
_CLAUSE_WORDS = {
    "where", "group", "order", "having", "qualify", "limit", "union", "intersect", "except",
    "window", "on", "using", "select",
}  # fmt: skip
_TABLE_FUNCTIONS = {"unnest", "flatten", "generate_series", "range"}
_SQL_STRIP_RE = re.compile(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/", re.DOTALL)
_IDENT = r'(?:"(?:[^"]|"")*"|[a-z_][\w$]*)'
_TOKEN_RE = re.compile(rf"__jinja__|__str__|{_IDENT}(?:\.{_IDENT})*|\d+(?:\.\d+)?|[(),;\[\]]|\S")
_WORD_RE = re.compile(r"[a-z_][\w$]*")


def _sql_tokens(text: str) -> list[str]:
    def jinja(m: re.Match) -> str:
        return " __jinja__ " if m.group("expr") is not None else " "

    sql = _JINJA_RE.sub(jinja, text)
    sql = _SQL_STRIP_RE.sub(lambda m: " __str__ " if m.group(0).startswith("'") else " ", sql)
    return _TOKEN_RE.findall(sql.lower())


def _cte_names(tokens: list[str]) -> set[str]:
    names = set()
    for i in range(1, len(tokens) - 2):
        if tokens[i - 1] in ("with", "recursive", ",") and tokens[i + 1] == "as" and tokens[i + 2] == "(":
            names.add(tokens[i])
    return names


def _check_sql(where: str, text: str) -> list[str]:
    errs: list[str] = []
    tokens = _sql_tokens(text)
    if not tokens:
        return [f"{where}: empty model"]
    if tokens[0] not in ("with", "select", "(", "__jinja__"):
        errs.append(f"{where}: a definition must be a single select (starts with '{tokens[0]}')")
    if ";" in tokens:
        errs.append(f"{where}: ';' is not allowed: a definition is a single select statement")
    for bad in sorted(_STATEMENT_WORDS.intersection(tokens)):
        errs.append(f"{where}: '{bad}' statements are not allowed in a definition")
    if any(t == "identifier" and nxt == "(" for t, nxt in zip(tokens, tokens[1:], strict=False)):
        errs.append(f"{where}: identifier() is not allowed: read sources with source()")

    ctes = _cte_names(tokens)
    stack: list[str] = ["top"]  # paren kinds: top, group, func
    in_from: list[bool] = [False]
    for i, tok in enumerate(tokens):
        prev = tokens[i - 1] if i else ""
        if tok == "(":
            is_func = bool(_WORD_RE.fullmatch(prev)) and prev not in _NON_FUNCTION_WORDS
            stack.append("func" if is_func else "group")
            in_from.append(False)
        elif tok == ")":
            if len(stack) > 1:
                stack.pop()
                in_from.pop()
        elif stack[-1] == "func":
            continue  # extract(year from d), trim(both ' ' from x), substring(x from 2): not reads
        elif tok in ("from", "join"):
            if tok == "from" and prev == "distinct":
                continue  # is [not] distinct from
            j = i + 1
            if j < len(tokens) and tokens[j] == "lateral":
                j += 1
            target = tokens[j] if j < len(tokens) else ""
            nxt = tokens[j + 1] if j + 1 < len(tokens) else ""
            ok = target in ("__jinja__", "(") or target in ctes or (target in _TABLE_FUNCTIONS and nxt == "(")
            if not ok:
                errs.append(
                    f"{where}: reads '{target}' directly: read sources with source(), data points with "
                    "ref(), or a CTE defined in the model"
                )
            in_from[-1] = True
        elif tok in _CLAUSE_WORDS:
            in_from[-1] = False
        elif tok == "," and in_from[-1]:
            errs.append(f"{where}: comma joins are not allowed: use explicit joins (inner join, cross join)")
            in_from[-1] = False
    return errs


def check_sql_text(where: str, text: str) -> list[str]:
    return _check_jinja(where, text) + _check_sql(where, text)


# ----------------------------------------------------------------------------------------------- YAML
_TOP_KEYS = {"version", "models", "unit_tests"}
_MODEL_KEYS = {"name", "description", "config", "columns", "data_tests", "tests", "constraints", "docs"}
_CONFIG_KEYS = {"contract", "group", "meta", "tags", "docs"}
_COLUMN_KEYS = {
    "name",
    "data_type",
    "description",
    "constraints",
    "data_tests",
    "tests",
    "meta",
    "quote",
    "tags",
}


_YAML_JINJA_RE = re.compile(r"\{\{|\{%|\{#")


def check_yaml_text(where: str, text: str) -> list[str]:
    """dbt renders Jinja in properties files (descriptions, test arguments), with env_var and var in
    scope, so partner YAML may not contain any."""
    if _YAML_JINJA_RE.search(text):
        return [f"{where}: Jinja ('{{{{', '{{%' or '{{#') is not allowed in a properties file"]
    return []


def check_yaml_doc(where: str, doc: dict) -> list[str]:
    """Definition properties files hold models and unit tests only, with a fixed set of keys."""
    errs: list[str] = []
    if not isinstance(doc, dict):
        return [f"{where}: expected a mapping"]
    for key in doc:
        if key not in _TOP_KEYS:
            errs.append(
                f"{where}: top-level '{key}' is not allowed in a definition file ({sorted(_TOP_KEYS)})"
            )
    for model in doc.get("models") or []:
        name = model.get("name", "?")
        for key in model:
            if key not in _MODEL_KEYS:
                errs.append(f"{where} [{name}]: model key '{key}' is not allowed")
        for key in model.get("config") or {}:
            if key not in _CONFIG_KEYS:
                errs.append(
                    f"{where} [{name}]: config '{key}' is not allowed in a definition "
                    f"(allowed: {sorted(_CONFIG_KEYS)}; materialisation and schemas are set by the platform)"
                )
        for col in model.get("columns") or []:
            for key in col:
                if key not in _COLUMN_KEYS:
                    errs.append(f"{where} [{name}]: column key '{key}' is not allowed")
    for test in doc.get("unit_tests") or []:
        parts = list(test.get("given") or []) + [test.get("expect") or {}]
        if any(isinstance(p, dict) and p.get("format") == "sql" for p in parts):
            errs.append(
                f"{where} [{test.get('name', '?')}]: unit test fixtures with 'format: sql' are not allowed"
            )
    return errs


# ----------------------------------------------------------------------------------------------- all
def check_definition_files(root: Path, model_names: set[str]) -> list[str]:
    errs = check_file_allowlist(root, model_names)
    base = root / DEFINITIONS
    for path in sorted(base.rglob("*.sql")):
        errs += check_sql_text(path.relative_to(root).as_posix(), path.read_text())
    for path in sorted(base.rglob("*.yml")):
        try:
            doc = yaml.safe_load(path.read_text()) or {}
        except yaml.YAMLError:
            continue  # reported by the registry
        errs += check_yaml_doc(path.relative_to(root).as_posix(), doc)
        errs += check_yaml_text(path.relative_to(root).as_posix(), path.read_text())
    return errs

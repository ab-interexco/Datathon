"""FR-DATA-06 – sealing of the error register (decision D-008).

Static scan: no source file under aegis/ (except aegis/evaluation/) nor under app/
may reference the sealed folder or the error register, and no file under
aegis/pipeline/ or aegis/detection/ may import aegis.evaluation.

What counts as a violation (in code and string literals; comments and docstrings
are ignored so that "this module never reads data/sealed" stays allowed):
  - a path like data/sealed or data\\sealed (regex ``data[/\\\\]+sealed``);
  - a quoted path part "sealed" / 'sealed' (also "sealed/..." or ".../sealed");
  - the token error_register (any case);
  - (pipeline/detection only) any import of aegis.evaluation, absolute or relative,
    or the string "aegis.evaluation" (importlib).
Plain UI words such as "Register sealed" are allowed, and so is a guard that only
compares against "sealed" (e.g. ``if "sealed" in Path(p).parts: raise ...``).

This test never opens anything under data/sealed/.
"""
from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path

PATH_RE = re.compile(r"data[/\\]+sealed", re.IGNORECASE)
QUOTED_PART_RE = re.compile(
    r"""^[rRbBuUfF]{0,2}(['"]{1,3})(?:sealed|sealed[/\\].*|.*[/\\]sealed[/\\]?)\1$""",
    re.DOTALL,
)
REGISTER_RE = re.compile(r"error_register", re.IGNORECASE)
EVAL_STRING_RE = re.compile(r"aegis\.evaluation")


def _docstring_positions(tree: ast.AST) -> set[tuple[int, int]]:
    """Start (line, col) of every module/class/function docstring."""
    pos: set[tuple[int, int]] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                pos.add((body[0].value.lineno, body[0].value.col_offset))
    return pos


def _guard_positions(tree: ast.AST) -> set[tuple[int, int]]:
    """Start (line, col) of string constants used inside a comparison (``"sealed" in parts``,
    ``x == "sealed"``). Such guards check a path; they do not build one, so they are allowed."""
    pos: set[tuple[int, int]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for operand in [node.left, *node.comparators]:
                if isinstance(operand, ast.Constant) and isinstance(operand.value, str):
                    pos.add((operand.lineno, operand.col_offset))
    return pos


def _imports_evaluation(tree: ast.AST, rel_parts: tuple[str, ...]) -> list[str]:
    """Return import statements that reach aegis.evaluation (absolute or relative)."""
    hits: list[str] = []
    # package of the scanned module, e.g. ("aegis", "pipeline")
    pkg = list(rel_parts[:-1])
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "aegis.evaluation" or alias.name.startswith("aegis.evaluation."):
                    hits.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = node.module or ""
            else:
                anchor = pkg[: len(pkg) - (node.level - 1)] if node.level - 1 <= len(pkg) else []
                base = ".".join(anchor + ([node.module] if node.module else []))
            targets = [base] + [f"{base}.{a.name}" if base else a.name for a in node.names]
            for t in targets:
                if t == "aegis.evaluation" or t.startswith("aegis.evaluation."):
                    hits.append(f"from {'.' * node.level}{node.module or ''} import ...")
                    break
    return hits


def scan_file(path: Path, rel_parts: tuple[str, ...], check_imports: bool) -> list[str]:
    """Return a list of human-readable violations for one .py file."""
    src = path.read_text(encoding="utf-8", errors="replace")
    violations: list[str] = []
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:  # unparsable file: fall back to a raw text scan
        tree = None
        for m in (PATH_RE.search(src), REGISTER_RE.search(src)):
            if m:
                violations.append(f"{path}: '{m.group(0)}' (file does not parse: {exc.msg})")
    doc_pos = _docstring_positions(tree) if tree is not None else set()
    guard_pos = _guard_positions(tree) if tree is not None else set()

    if tree is not None:
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(src).readline))
        except (tokenize.TokenError, SyntaxError):
            tokens = []
        for tok in tokens:
            if tok.type in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
                continue
            if tok.type == tokenize.STRING and tok.start in doc_pos:
                continue
            text = tok.string
            line = tok.start[0]
            if PATH_RE.search(text):
                violations.append(f"{path}:{line}: sealed path {text!r}")
            elif tok.type == tokenize.STRING and QUOTED_PART_RE.match(text) and tok.start not in guard_pos:
                violations.append(f"{path}:{line}: quoted 'sealed' path part {text!r}")
            elif getattr(tokenize, "FSTRING_MIDDLE", None) == tok.type and text.strip("/\\") == "sealed":
                violations.append(f"{path}:{line}: quoted 'sealed' path part in f-string")
            if REGISTER_RE.search(text):
                violations.append(f"{path}:{line}: reference to error_register {text!r}")
            if check_imports and tok.type == tokenize.STRING and EVAL_STRING_RE.search(text):
                violations.append(f"{path}:{line}: string reference to aegis.evaluation {text!r}")

        if check_imports:
            for hit in _imports_evaluation(tree, rel_parts):
                violations.append(f"{path}: forbidden import of aegis.evaluation ({hit})")
    return violations


def scan_tree(root: Path) -> list[str]:
    """Scan aegis/ (except aegis/evaluation/) and app/ under ``root``."""
    violations: list[str] = []
    for top in ("aegis", "app"):
        base = root / top
        if not base.is_dir():
            continue
        for py in sorted(base.rglob("*.py")):
            rel = py.relative_to(root)
            parts = rel.parts
            if parts[:2] == ("aegis", "evaluation"):
                continue
            if any(p in (".venv", "__pycache__") for p in parts):
                continue
            module_parts = parts[:-1] + (py.stem,)
            check_imports = parts[:2] in (("aegis", "pipeline"), ("aegis", "detection"))
            violations.extend(scan_file(py, module_parts, check_imports))
    return violations


# ---------------------------------------------------------------- real tree

def test_FR_DATA_06_no_sealed_access_outside_evaluation(project_root: Path) -> None:
    violations = scan_tree(project_root)
    assert not violations, "Sealed register referenced outside aegis/evaluation/:\n" + "\n".join(violations)


# ---------------------------------------------------------------- self-tests

def _plant(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def test_FR_DATA_06_scanner_catches_planted_violations(tmp_path: Path) -> None:
    _plant(tmp_path, "aegis/pipeline/bad_path.py", 'p = open("data/sealed/x.json")\n')
    _plant(tmp_path, "aegis/detection/bad_winpath.py", 'p = "data\\\\sealed\\\\x.json"\n')
    _plant(tmp_path, "aegis/pipeline/bad_part.py",
           'from pathlib import Path\np = Path("data") / "sealed"\n')
    _plant(tmp_path, "app/pages/bad_register.py", 'name = "error_register_v1.json"\n')
    _plant(tmp_path, "aegis/detection/bad_import.py", "from aegis.evaluation import evaluate\n")
    _plant(tmp_path, "aegis/detection/bad_import2.py", "import aegis.evaluation.freeze as fz\n")
    _plant(tmp_path, "aegis/pipeline/bad_rel.py", "from ..evaluation import evaluate\n")
    _plant(tmp_path, "aegis/pipeline/bad_rel2.py", "from .. import evaluation\n")

    v = "\n".join(scan_tree(tmp_path))
    for name in ("bad_path.py", "bad_winpath.py", "bad_part.py", "bad_register.py",
                 "bad_import.py", "bad_import2.py", "bad_rel.py", "bad_rel2.py"):
        assert name in v, f"scanner missed the planted violation in {name}\n{v}"


def test_FR_DATA_06_scanner_allows_plain_words_and_evaluation(tmp_path: Path) -> None:
    _plant(tmp_path, "app/pages/ok_ui.py",
           'import streamlit as st\nst.caption("Register sealed")\nst.write("The register is sealed until freeze.")\n')
    _plant(tmp_path, "aegis/detection/ok_doc.py",
           '"""This module never reads data/sealed/ (FR-DATA-06)."""\n'
           "# comment: data/sealed is forbidden here\n"
           "def f():\n    '''No error_register access.'''\n    return 1\n")
    _plant(tmp_path, "aegis/evaluation/evaluate.py",
           'from pathlib import Path\nREG = Path("data") / "sealed" / "error_register_v1.json"\n')
    _plant(tmp_path, "aegis/ok_guard.py",
           'from pathlib import Path\nif "sealed" in {x.lower() for x in Path("a/b").parts}:\n    raise ValueError("no")\n')
    _plant(tmp_path, "aegis/pipeline/ok_import.py", "from aegis.evidence import pack\nfrom . import load\n")

    assert scan_tree(tmp_path) == []

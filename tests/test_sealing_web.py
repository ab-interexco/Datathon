"""FR-DATA-06 / D-008 / D-059 – the sealed error register is not referenced by the web layer.

Path-only static scan (this test NEVER opens, lists or reads anything under data/sealed/):
- api/**/*.py: same rules as tests/test_sealing.py (data/sealed path, quoted 'sealed' path part,
  error_register token; comments and docstrings ignored) + the register and hash file NAMES;
- web/src/** and web/index.html (TypeScript/JS/CSS/HTML source) and the built bundle web/dist/**
  (text files): raw text scan, comments included, for data/sealed (any slash), error_register and
  the register / hash file names.
The file names come from config/matching_rule_v1.0.yaml (register.path / register.hash_file): only
their last path part is used, the files themselves are never touched.
"""
from __future__ import annotations

import io
import re
import tokenize
from pathlib import Path

import yaml

from test_sealing import PATH_RE, REGISTER_RE, _docstring_positions, scan_file

import ast

TEXT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".html", ".json", ".svg", ".md", ".map"}


def register_names(project_root: Path) -> list[str]:
    """Base names of the register and its hash file, from the matching rule (config only)."""
    doc = yaml.safe_load((project_root / "config" / "matching_rule_v1.0.yaml").read_text(encoding="utf-8"))
    reg = doc.get("register") or {}
    names = [Path(str(reg[k]).replace("\\", "/")).name for k in ("path", "hash_file") if reg.get(k)]
    assert names, "matching rule has no register.path"
    return names


def _names_re(names: list[str]) -> re.Pattern:
    return re.compile("|".join(re.escape(n) for n in names), re.IGNORECASE)


def scan_api(root: Path, names: list[str]) -> list[str]:
    out: list[str] = []
    base = root / "api"
    if not base.is_dir():
        return out
    nre = _names_re(names)
    for py in sorted(base.rglob("*.py")):
        if "__pycache__" in py.parts:
            continue
        rel = py.relative_to(root)
        out += scan_file(py, rel.parts[:-1] + (py.stem,), check_imports=False)
        src = py.read_text(encoding="utf-8", errors="replace")
        try:
            doc_pos = _docstring_positions(ast.parse(src))
            toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
        except (SyntaxError, tokenize.TokenError):
            if nre.search(src):
                out.append(f"{py}: register file name (file does not parse)")
            continue
        for t in toks:
            if t.type == tokenize.COMMENT or (t.type == tokenize.STRING and t.start in doc_pos):
                continue
            if nre.search(t.string):
                out.append(f"{py}:{t.start[0]}: register file name {t.string!r}")
    return out


def scan_web(root: Path, names: list[str]) -> list[str]:
    out: list[str] = []
    nre = _names_re(names)
    files: list[Path] = []
    for sub in ("web/src", "web/dist", "web/public"):
        d = root / sub
        if d.is_dir():
            files += [p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES]
    if (root / "web" / "index.html").is_file():
        files.append(root / "web" / "index.html")
    for f in sorted(files):
        if "node_modules" in f.parts:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for rx, what in ((PATH_RE, "sealed path"), (REGISTER_RE, "error_register"), (nre, "register file name")):
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                out.append(f"{f}:{line}: {what} {m.group(0)!r}")
    return out


# ---------------------------------------------------------------- real tree
def test_FR_DATA_06_D059_api_has_no_sealed_reference(project_root: Path) -> None:
    v = scan_api(project_root, register_names(project_root))
    assert not v, "Sealed register referenced in api/:\n" + "\n".join(v)


def test_FR_DATA_06_D059_web_has_no_sealed_reference(project_root: Path) -> None:
    v = scan_web(project_root, register_names(project_root))
    assert not v, "Sealed register referenced in web/:\n" + "\n".join(v)


# ---------------------------------------------------------------- self-tests
def _plant(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


NAMES = ["error_register_v1.json", "REGISTER_HASH.txt"]


def test_D059_scanner_catches_planted_violations(tmp_path: Path) -> None:
    _plant(tmp_path, "api/bad_path.py", 'P = "data/sealed/x.json"\n')
    _plant(tmp_path, "api/bad_part.py", 'from pathlib import Path\nP = Path("data") / "sealed"\n')
    _plant(tmp_path, "api/bad_name.py", 'N = "Register_Hash.TXT"\n')
    _plant(tmp_path, "api/sub/bad_token.py", 'x = {"error_register": 1}\n')
    _plant(tmp_path, "web/src/badPath.ts", 'const p = "data\\\\sealed\\\\x";\n')
    _plant(tmp_path, "web/src/pages/BadName.tsx", "// fetch error_register_v1.json\nexport const a = 1;\n")
    _plant(tmp_path, "web/dist/assets/index-x.js", 'var u="/api/files/data/sealed/a";\n')
    _plant(tmp_path, "web/index.html", "<!-- REGISTER_HASH.txt -->\n")
    v = "\n".join(scan_api(tmp_path, NAMES) + scan_web(tmp_path, NAMES))
    for name in ("bad_path.py", "bad_part.py", "bad_name.py", "bad_token.py", "badPath.ts", "BadName.tsx",
                 "index-x.js", "index.html"):
        assert name in v, f"scanner missed {name}\n{v}"


def test_D059_scanner_allows_plain_words(tmp_path: Path) -> None:
    _plant(tmp_path, "api/ok.py",
           '"""This module never opens data/sealed (D-008)."""\n# never error_register_v1.json\n'
           'MSG = "The answer card stays sealed until the alerts are locked."\n'
           'def f(p):\n    return "sealed" in p.parts\n')
    _plant(tmp_path, "web/src/ok.tsx", 'export const t = "AEGIS opens the sealed list of hidden mistakes";\n')
    assert scan_api(tmp_path, NAMES) == [] and scan_web(tmp_path, NAMES) == []


def test_D059_register_names_read_from_config_only(project_root: Path) -> None:
    names = register_names(project_root)
    assert all("/" not in n and "\\" not in n for n in names) and len(names) == 2

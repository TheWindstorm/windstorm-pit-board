"""P78 (G21.14): every row number a text of this tree names is a row in this tree's PROMISES.json (the family's rule 34).

The texts: every file of the tree that can be read as text, which holds the README, the CHANGELOG with its older
entries, the plan, the rows' own words, and the comments and messages in code, scripts and tests. A number is written
P75, p75, or _P75_ inside a test's name. Row numbers only: an issue number and a codon have their own forms."""
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUMBER = re.compile(r"(?<![A-Za-z0-9])[Pp]([0-9]+)(?![A-Za-z0-9])")        # P75, p75, _P75_ (the underscores are no bound)
NOT_OURS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv", "node_modules"}


def texts(root):
    """Every text file of the tree: (its name under root, by forward slashes on every system, its text). A file that is
    not text is not one of them."""
    for at, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in NOT_OURS)
        for name in sorted(files):
            path = os.path.join(at, name)
            if os.path.islink(path):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    yield os.path.relpath(path, root).replace(os.sep, "/"), f.read()
            except UnicodeDecodeError:
                continue


def unknown_numbers(root):
    with open(os.path.join(root, "PROMISES.json"), encoding="utf-8") as f:
        ids = {str(r["id"]).upper() for r in json.load(f)["rows"]}
    out = []
    for name, text in texts(root):
        for n in sorted({int(m) for m in NUMBER.findall(text)}):
            if f"P{n}" not in ids:
                out.append(f"P{n} is named in {name} and is no row of this tree's PROMISES.json")
    return out


def test_G21_14_P78_every_row_number_a_text_names_is_a_row_of_this_tree():
    assert unknown_numbers(ROOT) == []
    with open(os.path.join(ROOT, "PROMISES.json"), encoding="utf-8") as f:
        text = f.read()
    read = dict(texts(ROOT))
    for name in ("README.md", "CHANGELOG.md", "DNA-STRAND-MASTER-PLAN.md", "PROMISES.json", "pitboard/cli.py",
                 "tests/test_g21_promises.py", "bin/pitboard", "hooks/hooks.json"):
        assert name in read, f"{name} is not read"
    assert text and any(NUMBER.search(t) for t in read.values())


@pytest.mark.parametrize("form", ["a comment", "a test's name", "lower case in a file name's text", "a message"])
def test_G21_14_P78_a_number_that_is_no_row_is_named_with_its_file(tmp_path, form):
    (tmp_path / "PROMISES.json").write_text(json.dumps({"rows": [{"id": "P1"}, {"id": "P2"}]}))
    (tmp_path / "README.md").write_text("P1 and p2 are rows; G20.6 and #999 are a codon and an issue; xP7 and P7x are no number.\n")
    assert unknown_numbers(str(tmp_path)) == []
    body = {"a comment": "# see P7\n", "a test's name": "def test_G1_1_P7_x():\n    pass\n",
            "lower case in a file name's text": "tests/test_p7_x.py\n", "a message": "print('P7 was seen')\n"}[form]
    (tmp_path / "some.py").write_text(body)
    assert unknown_numbers(str(tmp_path)) == ["P7 is named in some.py and is no row of this tree's PROMISES.json"]

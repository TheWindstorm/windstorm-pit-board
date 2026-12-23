"""P69 (G18.1): the list of every phrase Pit Board matches in another program's words lives in the repo
(docs/MATCHED-PHRASES.md): program, phrase, version seen, and "translated", "not translated, seen on <system>" or
"believed not translated"; this test holds it against the code.

Seen 2026-11-24, read in the code of 0.1.3: the one place Pit Board matches words another program prints for a
person is the error text of a failed `claude plugin` command: the mark that starts Claude Code's error line, its two
clone progress lines, and two of ssh's lines. That command runs with the person's own language settings, and until
this row nothing said which phrases those are, in which version each was seen, or whether a computer set to another
language prints them the same.

What is held:
- the phrases in the page are the phrases in the code, both ways, and the function that reads the error compares it
  with no text of its own beside them;
- every place in pitboard/*.py that runs another program is in the page's second table, with how its answer is read,
  so a new one cannot come in unlisted;
- the last column is one of the three values, and from 0.1.5 on none is "believed" any more (the read on a computer
  set to German comes before that version); the read was made on 2026-11-26, so the page as it stands holds none;
- the `claude plugin` call runs with the person's own environment while no phrase is listed as translated.
"""
import ast
import glob
import json
import os
import re

from pitboard import folder, leave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join("docs", "MATCHED-PHRASES.md")
PHRASES_HEAD = ["Program", "Phrase", "Version seen", "In another language", "What it decides"]
PLACES_HEAD = ["Where", "Program", "How its answer is read"]
SEEN = "| not translated, seen on Ubuntu 24.04 set to German |"       # what the read of 2026-11-26 left in a row
LANGUAGE = re.compile(r"translated|not translated, seen on \S.*\S|believed not translated")
RUNS = {"run", "Popen", "check_output", "call", "check_call", "getoutput", "getstatusoutput"}
OS_RUNS = ("system", "popen", "exec", "spawn", "posix_spawn", "fork", "startfile")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def tables(text):
    """The page's tables: each a (head, rows) pair, a row a list of cells with the code marks taken off."""
    found, block = [], []
    for ln in text.splitlines() + [""]:
        if ln.startswith("|"):
            block.append([c.strip().strip("`") for c in ln.strip().strip("|").split(" | ")])
        elif block:
            found.append((block[0], [r for r in block[2:]]))
            block = []
    return found


def places_in_code(root=ROOT):
    """Every place in pitboard/*.py that runs another program: "pitboard/x.py: function" (the outermost function;
    "(module)" outside any), found in the code's own tree: a use of subprocess or of os's ways to start a program,
    called or handed on, and a text that is itself a program doing so."""
    found = set()

    def walk(node, path, fn):
        for ch in ast.iter_child_nodes(node):
            inner = fn
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn == "(module)":
                inner = ch.name
            if isinstance(ch, ast.Attribute) and isinstance(ch.value, ast.Name):
                if (ch.value.id == "subprocess" and ch.attr in RUNS) or (
                        ch.value.id == "os" and ch.attr.startswith(OS_RUNS)):
                    found.add(f"{path}: {fn}")
            if isinstance(ch, ast.Constant) and isinstance(ch.value, str) and re.search(
                    r"subprocess\.(%s)\(|os\.(system|(posix_)?spawn\w*|exec\w*)\(" % "|".join(sorted(RUNS)), ch.value):
                found.add(f"{path}: {fn}")
            if isinstance(ch, ast.ImportFrom) and ch.module == "subprocess":
                found.add(f"{path}: {fn} (from subprocess import ...: write subprocess.NAME so it can be found)")
            walk(ch, path, inner)

    for p in sorted(glob.glob(os.path.join(root, "pitboard", "*.py"))):
        with open(p, encoding="utf-8") as f:
            walk(ast.parse(f.read()), "pitboard/" + os.path.basename(p), "(module)")
    return found


def phrases_in_code():
    mark, retried = getattr(leave, "ERROR_MARK", None), getattr(leave, "RETRIED", None)
    return {mark, retried, leave.PROGRESS[0], *leave.NO_KEY} - {None}


def own_texts_compared(source, name="error_text"):
    """The texts written inside the function that reads the error and compared with it there: the argument of a
    startswith/endswith/find/count/index/split/partition, either side of `in`, `==`, `!=`. Empty and white-space
    texts are no phrase."""
    fn = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == name)
    texts = []
    for n in ast.walk(fn):
        cands = []
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in (
                "startswith", "endswith", "find", "count", "index", "split", "partition", "search", "match"):
            cands = list(n.args)
        if isinstance(n, ast.Compare):
            cands = [n.left] + list(n.comparators)
        for c in cands:
            for k in ast.walk(c):
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.strip():
                    texts.append(k.value)
    return texts


def faults_of(page, version, code_phrases, code_places, own_texts, call_env):
    """Everything wrong between the page and the code. `call_env`: the environment the `claude plugin` calls were
    started with, one per call; None = the person's own."""
    faults = []
    if page is None:
        return [f"{PAGE} is not there: the list of matched phrases does not live in the repo"]
    found = {tuple(head): rows for head, rows in tables(page)}
    phrases, places = found.get(tuple(PHRASES_HEAD)), found.get(tuple(PLACES_HEAD))
    if phrases is None or places is None:
        return [f"{PAGE} has not both tables, with the heads {PHRASES_HEAD} and {PLACES_HEAD}: {list(found)}"]
    for row in phrases + places:
        if len(row) != len(PHRASES_HEAD if row in phrases else PLACES_HEAD) or not all(row):
            faults.append(f"a row with an empty or a missing cell: {row}")
    phrases = [r for r in phrases if len(r) == len(PHRASES_HEAD)]
    listed = [r[1] for r in phrases]
    for p in sorted(code_phrases - set(listed)):
        faults.append(f"the code matches {p!r} and the page does not list it")
    for p in sorted(set(listed) - code_phrases):
        faults.append(f"the page lists {p!r} and the code does not match it")
    if len(listed) != len(set(listed)):
        faults.append(f"a phrase is listed twice: {listed}")
    for t in sorted(set(own_texts)):
        faults.append(f"error_text compares the error with a text of its own, {t!r}: a phrase goes into the names "
                      f"the page is held against (ERROR_MARK, PROGRESS, RETRIED, NO_KEY)")
    for r in phrases:
        if not LANGUAGE.fullmatch(r[3]):
            faults.append(f"{r[1]!r}: the language column says {r[3]!r}; it takes \"translated\", \"not translated, "
                          f"seen on <system>\" or \"believed not translated\"")
        elif r[3].startswith("believed") and version >= (0, 1, 5):
            faults.append(f"{r[1]!r}: still \"believed not translated\" in {'.'.join(map(str, version))}: the read on "
                          f"a computer set to German comes before 0.1.5")
    where = {r[0] for r in places if len(r) == len(PLACES_HEAD)}
    for w in sorted(code_places - where):
        faults.append(f"{w} runs another program and the page does not say how its answer is read")
    for w in sorted(where - code_places):
        faults.append(f"the page names {w} and no program is run there")
    moved = [e for e in call_env if e is not None]
    if any(r[3] == "translated" for r in phrases):
        if len(moved) != len(call_env) or any(e.get("LC_ALL") != "C.UTF-8" or "LANGUAGE" in e for e in moved):
            faults.append("a phrase is listed as translated and the `claude plugin` call is not moved to the C "
                          "language (LC_ALL=C.UTF-8, LANGUAGE removed; never plain C)")
    elif moved:
        faults.append("no phrase is listed as translated and the `claude plugin` call does not run with the "
                      "person's own environment")
    return faults


class Failed:
    returncode, stdout, stderr = 1, "", "x"


def envs_of_the_calls(tmp_path):
    """Run both `claude plugin` callers with a stand-in for subprocess.run; the env each handed it (None = none)."""
    got = []

    def run(argv, **kw):
        name = os.path.basename(argv[0])                             # P56: by the full path it found
        assert name.lower() == "claude.cmd" if os.name == "nt" else name == "claude", argv    # and there by its ending
        got.append(kw.get("env"))
        return Failed()

    leave.claude(["plugin", "uninstall", "x@y", "--scope", "user"], str(tmp_path), run=run)
    folder._claude(["plugin", "install", "x@y", "--scope", "local"], str(tmp_path), run=run)
    assert len(got) == 2
    return got


def test_G18_1_P69_the_page_of_matched_phrases_is_held_against_the_code(tmp_path):
    page = read(PAGE) if os.path.exists(os.path.join(ROOT, PAGE)) else None
    version = tuple(int(x) for x in json.loads(read(".claude-plugin", "plugin.json"))["version"].replace("-dev", "").split("."))
    args = dict(code_phrases=phrases_in_code(), code_places=places_in_code(),
                own_texts=own_texts_compared(read("pitboard", "leave.py")), call_env=envs_of_the_calls(tmp_path))
    faults = faults_of(page, version, **args)
    if not {"ERROR_MARK", "RETRIED"} <= set(dir(leave)):
        faults.append("leave.py has no ERROR_MARK or no RETRIED: the mark of Claude Code's error line and the words "
                      "of its retry are texts inside error_text, where no list can be held against them")
    elif leave.PROGRESS[1] != leave.RETRIED + ":":
        faults.append("PROGRESS's second line is not RETRIED with its colon: two phrases where the page lists one")
    if page is not None and ("| believed not translated |" in page or SEEN not in page):
        faults.append("a phrase is still \"believed not translated\", or no row says what the read of 2026-11-26 on a "
                      "computer set to German saw")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)

    # the gate cannot go soft: each planted fault is refused, by its own line
    def planted(why, want, page=page, version=version, **change):
        got = faults_of(page, version, **dict(args, **change))
        assert any(want in f for f in got), (why, want, got)

    planted("a phrase the code matches is taken off the page", "and the page does not list it",
            page="\n".join(ln for ln in page.splitlines() if "Permission denied (publickey)" not in ln))
    planted("a new phrase in the code", "'fatal: ' and the page does not list it",
            code_phrases=args["code_phrases"] | {"fatal: "})
    planted("a phrase the code no longer matches", "and the code does not match it",
            code_phrases=args["code_phrases"] - {leave.NO_KEY[0]})
    planted("a text of its own inside error_text", "compares the error with a text of its own, 'fatal'",
            own_texts=["fatal"])
    planted("another word in the language column", "the language column says",
            page=page.replace(SEEN, "| probably fine |", 1))
    planted("still believed in 0.1.5", "comes before 0.1.5", version=(0, 1, 5),
            page=page.replace(SEEN, "| believed not translated |", 1))
    planted("a new place that runs a program", "pitboard/hooks.py: log runs another program",
            code_places=args["code_places"] | {"pitboard/hooks.py: log"})
    planted("a place that is gone", "and no program is run there",
            code_places=args["code_places"] - {"pitboard/cli.py: _tmux"})
    planted("the call moved with nothing seen translated", "does not run with the person's own environment",
            call_env=[{"LC_ALL": "C.UTF-8"}, None])
    seen = page.replace(SEEN, "| translated |", 1)
    planted("a phrase seen translated, the call not moved", "is not moved to the C language", page=seen)
    planted("moved to plain C", "is not moved to the C language", page=seen, call_env=[{"LC_ALL": "C"}] * 2)
    planted("LANGUAGE left in", "is not moved to the C language", page=seen,
            call_env=[{"LC_ALL": "C.UTF-8", "LANGUAGE": "de"}] * 2)
    assert faults_of(page, (0, 1, 5), **args) == []            # the page as the read on a German computer left it


def test_G18_1_P69_the_scan_finds_a_program_run_in_every_form(tmp_path):
    """The scan the page is held by sees each way to start a program: called, handed on as a value, os's own ways,
    a `from` import, and a text that is itself a program."""
    (tmp_path / "pitboard").mkdir()
    (tmp_path / "pitboard" / "m.py").write_text(
        "import os, subprocess\n"
        "from subprocess import run as r\n"
        "TEXT = 'import subprocess;p=subprocess.Popen([1])'\n"
        "def called():\n    def inner():\n        return subprocess.check_output(['x'])\n    return inner\n"
        "def handed(run=None):\n    run = run or subprocess.run\n"
        "def by_os():\n    os.execv('/bin/x', ['x'])\n"
        "def also_os():\n    os.system('x')\n"
        "def quiet():\n    return os.path.join('a', 'b') + 'subprocess is only named here'\n")
    assert places_in_code(str(tmp_path)) == {
        "pitboard/m.py: (module)", "pitboard/m.py: called", "pitboard/m.py: handed", "pitboard/m.py: by_os",
        "pitboard/m.py: also_os",
        "pitboard/m.py: (module) (from subprocess import ...: write subprocess.NAME so it can be found)"}
    assert sorted(own_texts_compared(
        "def error_text(a):\n    x = [l for l in a if l.startswith('✘') and not l.startswith(P)]\n"
        "    return 'A' in a or a == \"B\" or K in a or '' in a or '\\n'.join(x)\n")) == ["A", "B", "✘"]

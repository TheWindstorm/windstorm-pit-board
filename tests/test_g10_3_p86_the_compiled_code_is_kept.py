"""P86 (G10.3): Pit Board's modules are compiled once and kept in Pit Board's own home, and what is kept there is run
only when it is what Pit Board itself wrote for the source as it is now.

Read 2026-12-22 on a Windows 11 desktop: `pitboard status` took 1.26 to 1.35 s, most of it compiling, past the 1 s
after which the status line's own script stops it."""
import marshal
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, with_python
from pitboard import compiled as C, launch, leave, page

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = sys.implementation.cache_tag


class Tree:
    """A version folder and a made home, and Pit Board run in them as the status line and the hooks run it."""
    def __init__(self, tmp):
        self.tmp, self.plug, self.pb, self.sign = tmp, tmp / "plug", tmp / "pb", tmp / "planted-code-ran"
        for d in ("bin", "pitboard", "hooks", ".claude-plugin"):
            shutil.copytree(os.path.join(ROOT, d), self.plug / d, ignore=shutil.ignore_patterns("__pycache__"))
        self.kept = self.pb / "update" / "generation-shown"
        self.planted = f"open({str(self.sign)!r}, 'w').close()\n"             # by its path: the launcher drops variables it does not know
        (tmp / "home").mkdir()

    def set_up(self):
        self.pb.mkdir(mode=0o700)
        (self.pb / "config.json").write_text("{}\n", encoding="utf-8")
        return self

    def run(self, *argv, stdin='{"session_id":"s1"}', py=()):
        env = with_python({"HOME": str(self.tmp / "home"), "USERPROFILE": str(self.tmp / "home"), "PITBOARD_HOME": str(self.pb),
                           "PATH": NO_CLAUDE_PATH, "PYTHONIOENCODING": "utf-8"})
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP", "LD_PRELOAD") if k in os.environ})
        r = subprocess.run([sys.executable, "-I", *py, str(self.plug / "pitboard" / "launch.py"), *argv], input=stdin, env=env,
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert "Traceback" not in r.stderr, r.stderr
        return r

    def file(self, module="cli"):
        return self.kept / f"compiled-{module}.{TAG}"

    def files(self):
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.kept.iterdir()} if self.kept.is_dir() else {}


@pytest.fixture
def tree(tmp_path):
    return Tree(tmp_path).set_up()


def test_G10_3_P86_the_modules_are_compiled_once_and_kept_in_pit_boards_home(tree):
    first = tree.run("status")
    names = tree.files()
    assert f"compiled-cli.{TAG}" in names and "compiled-key" in names
    assert not [n for n in names if n.endswith(".tmp")]
    r = tree.run("status", py=("-v",))                                     # Python itself says what it loads
    assert tree.files() == names                                            # nothing compiled again, nothing written again
    assert (r.returncode, r.stdout) == (first.returncode, first.stdout)
    assert not [p for p in tree.tmp.rglob("*") if p.name == "__pycache__" or p.suffix == ".pyc"]           # P37
    if os.name != "nt":
        assert {p.stat().st_mode & 0o777 for p in tree.kept.iterdir()} == {0o600}
        assert tree.kept.stat().st_mode & 0o077 == 0


def test_G10_3_P86_the_second_start_compiles_none_of_pit_boards_modules(tree):
    """Counted, not timed: Python's own compile event for each file of the version folder."""
    count = ("import runpy, sys\nn = []\nsys.addaudithook(lambda e, a: n.append(str(a[1])) if e == 'compile' else None)\n"
             "sys.argv = sys.argv[1:]\ntry:\n    runpy.run_path(sys.argv[0], run_name='__main__')\nexcept SystemExit:\n    pass\n"
             "sys.stderr.write('\\nCOMPILED ' + ' '.join(sorted({__import__('os').path.basename(x) for x in n if 'plug' in x or x.startswith('<pitboard>')})) + '\\n')\n")
    (tree.tmp / "count.py").write_text(count, encoding="utf-8")
    seen = []
    for _ in range(2):
        r = tree.run("status", py=(str(tree.tmp / "count.py"),))
        seen.append(re.search(r"^COMPILED (.*)$", r.stderr, re.M).group(1).split())
    assert "cli.py" in seen[0] and "store.py" in seen[0]
    assert set(seen[1]) <= {"launch.py", "__init__.py", "compiled.py"}      # what runs before the kept code can be read


def test_G10_3_P86_a_redraw_with_its_link_loads_nothing_only_a_page_or_a_notice_needs(tree):
    """`pitboard status` came out slower than 0.1.4's on Linux (56 against 50 ms, 2026-12-22): it loaded what only the
    writing of a page, a notice or a sum over a file needs. With one ask open and the page as it should be, none is."""
    tree.run("add", "--lane", "api", "--words", "-", stdin="check: \u00e9\u2713\ntitle: Venue\nsuggested: yes\n")
    given = '{"session_id":"s1","session_name":"api"}'
    tree.run("hook", "session-start", stdin=given)
    assert "1 ask" in tree.run("status", "--lane", "api", stdin=given).stdout
    r = tree.run("status", "--lane", "api", stdin=given, py=("-X", "importtime"))
    loaded = {ln.split("|")[-1].strip() for ln in r.stderr.splitlines() if ln.startswith("import time:")}
    assert "1 ask" in r.stdout and "asks.html" in r.stdout and {"pitboard.page", "pitboard.alarm"} <= loaded
    assert not loaded & {"pathlib", "html", "urllib.parse", "textwrap", "_hashlib"}


@pytest.mark.parametrize("path,url", [
    ("/home/jo/.pitboard/views/asks.html", "/home/jo/.pitboard/views/asks.html"),
    ("/home/jo smith/%41\u00e9/a~b.html", "/home/jo%20smith/%2541%C3%A9/a~b.html"),
    ("/home/jo/a\nb", "/home/jo/a%0Ab"), ("/home/jo/a:b", "/home/jo/a%3Ab"),
], ids=["plain", "space-percent-letter", "line-end", "colon"])
def test_G10_3_P86_the_links_address_is_what_it_was(monkeypatch, path, url):
    monkeypatch.setattr(page.store, "IS_WINDOWS", False)
    monkeypatch.setattr(page.os.path, "abspath", lambda p: p)
    monkeypatch.setattr(page.socket, "gethostname", lambda: "studio-1")
    assert page.url(path) == "file://studio-1" + url


@pytest.mark.parametrize("path", ["C:\\Users\\jo\\.pitboard\\views\\asks.html", "c:/Users/jo/x.html", "C:\\Users\\jo smith\\x.html",
                                  "C:\\Users\\jos\u00e9\\x.html", "\\\\server\\share\\jo\\x.html"],
                         ids=["plain", "slashes", "space", "letter", "share"])
def test_G10_3_P86_the_links_address_on_windows_is_the_systems_own_form(monkeypatch, path):
    from pathlib import PureWindowsPath
    monkeypatch.setattr(page.store, "IS_WINDOWS", True)
    monkeypatch.setattr(page.os.path, "abspath", lambda p: p)
    assert page.url(path) == PureWindowsPath(path).as_uri()


@pytest.mark.parametrize("argv", [["setup", "--minimal"], ["version"], ["list", "--all-lanes"], ["uninstall"], []])
def test_G10_3_P86_only_the_status_line_and_the_hooks_keep_what_they_compiled(tree, argv):
    """A plan, a listing and `version` write nothing (P41, P114); they run what is kept, and keep nothing new."""
    tree.run(*argv)
    assert tree.files() == {}
    tree.run("status")
    (tree.kept / f"compiled-render.{TAG}").unlink()
    was = tree.files()
    tree.run(*argv)
    assert tree.files() == was
    tree.run("hook", "session-start")
    assert f"compiled-hooks.{TAG}" in tree.files()


def test_G10_3_P86_what_is_kept_names_no_folder(tree):
    """P68: Claude Code takes a version folder away 14 days after an update; nothing in the home names one. An error
    in kept code still says which of Pit Board's files and which line."""
    tree.run("status")
    for name, (data, _) in tree.files().items():
        assert os.fsencode(str(tree.tmp)) not in data, name
    assert b"<pitboard>/cli.py" in tree.files()[f"compiled-cli.{TAG}"][0]


@pytest.mark.parametrize("how", ["planted, no sum", "planted, another key's sum", "one byte changed", "cut", "empty", "a folder"])
def test_G10_3_P86_a_file_that_pit_board_did_not_write_never_runs(tree, how):
    want = tree.run("status")
    f, good = tree.file(), tree.file().read_bytes()
    bad = marshal.dumps(compile(tree.planted, str(tree.plug / "pitboard" / "cli.py"), "exec"))
    if how == "planted, no sum":
        f.write_bytes(good[:C.SUM] + bad)
    elif how == "planted, another key's sum":
        from hashlib import blake2b
        path = str(tree.plug / "pitboard" / "cli.py")
        src = open(path, "rb").read()
        head = b"\0".join((C.boot.MAGIC_NUMBER, b"pitboard.cli", os.fsencode(path), b"%d" % len(src), src))
        f.write_bytes(blake2b(head + bad, key=b"k" * C.SUM, digest_size=C.SUM).digest() + bad)
    elif how == "one byte changed":
        f.write_bytes(good[:-9] + bytes([good[-9] ^ 1]) + good[-8:])
    elif how == "a folder":
        f.unlink()
        f.mkdir()
    else:
        f.write_bytes(good[:len(good) // 2] if how == "cut" else b"")
    r = tree.run("status")
    assert not tree.sign.exists()
    assert (r.returncode, r.stdout, r.stderr) == (want.returncode, want.stdout, want.stderr)
    if how != "a folder":
        assert f.read_bytes() == good                                       # written anew from the source


def test_G10_3_P86_the_planted_code_would_leave_its_mark(tree):
    """The control of the test above: with Pit Board's own key and sum the same planted code does run."""
    from hashlib import blake2b
    tree.run("status")
    path, key = str(tree.plug / "pitboard" / "cli.py"), (tree.kept / "compiled-key").read_bytes()
    with open(path, "rb") as f:
        src = f.read()
    bad = marshal.dumps(compile(tree.planted + src.decode("utf-8"), path, "exec", dont_inherit=True))
    head = b"\0".join((C.boot.MAGIC_NUMBER, b"pitboard.cli", os.fsencode(path), b"%d" % len(src), src))
    tree.file().write_bytes(blake2b(head + bad, key=key, digest_size=C.SUM).digest() + bad)
    tree.run("status")
    assert tree.sign.exists()


def test_G10_3_P86_a_source_that_changed_is_what_runs(tree):
    tree.run("status")
    cli, st = tree.plug / "pitboard" / "cli.py", (tree.plug / "pitboard" / "cli.py").stat()
    text = cli.read_text(encoding="utf-8")
    cli.write_text(text + "\n" + tree.planted, encoding="utf-8")
    os.utime(cli, ns=(st.st_atime_ns, st.st_mtime_ns))                      # the same time: the bytes are what is asked
    tree.run("status")
    assert tree.sign.exists()


@pytest.mark.parametrize("key", ["gone", "short", "a folder"])
def test_G10_3_P86_without_its_key_nothing_kept_is_run(tree, key):
    want = tree.run("status")
    k, before = tree.kept / "compiled-key", tree.files()
    k.unlink()
    if key == "short":
        k.write_bytes(b"x")
    elif key == "a folder":
        k.mkdir()
    r = tree.run("status")
    assert (r.returncode, r.stdout, r.stderr) == (want.returncode, want.stdout, want.stderr)
    after = tree.file().read_bytes()
    assert (after != before[tree.file().name][0]) is (key == "gone")        # a new key: written anew; no key: left alone


def test_G10_3_P86_a_home_that_is_not_set_up_gets_nothing(tmp_path):
    t = Tree(tmp_path)
    t.run("status")
    assert not t.kept.exists()


@pytest.mark.skipif(os.name == "nt", reason="a link is made by rights an account on Windows may not have")
@pytest.mark.parametrize("place", ["update", "update/generation-shown"])
def test_G10_3_P86_nothing_is_written_through_a_link(tree, place):
    away = tree.tmp / "away"
    away.mkdir()
    at = tree.pb / place
    at.parent.mkdir(exist_ok=True)
    at.symlink_to(away)
    tree.run("status")
    assert list(away.iterdir()) == []


def test_G10_3_P86_every_release_and_the_uninstall_take_the_kept_files_for_pit_boards_own(tree):
    tree.run("status")
    names = [p.name for p in tree.kept.iterdir()]
    assert names and leave.foreign(str(tree.pb)) == [] and launch._not_own(str(tree.pb)) == []
    kept = [v for v in sorted(os.listdir(os.path.join(ROOT, "tests", "fixtures", "releases")))
            if os.path.isfile(os.path.join(ROOT, "tests", "fixtures", "releases", v, "leave.py"))]
    assert {"0.1.3", "0.1.6"} <= set(kept)
    for v in kept:
        with open(os.path.join(ROOT, "tests", "fixtures", "releases", v, "leave.py"), encoding="utf-8") as f:
            old = {"__name__": "old", "__file__": f.name}
            exec(compile(f.read(), f.name, "exec"), old)
        assert all(old["OWN_NAMES"]["update/generation-shown"].fullmatch(n) for n in names), v

"""G21.1 (plan 1.23): one version in every place, and a tag's fresh clone is refused unless its name is every label.

A sister skill's manifest named an old version through three releases, so `claude plugin update` said it was already
at the latest version and kept the old code. Here the version is stated in .claude-plugin/plugin.json, in
pitboard/__init__.py (__version__, which `pitboard version` prints) and in CHANGELOG.md's top dated heading."""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADING = re.compile(r"^## ([0-9]+\.[0-9]+\.[0-9]+) \((.*)\)\s*$", re.M)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
UNRELEASED = "not yet released"
TAG = re.compile(r"v([0-9]+\.[0-9]+\.[0-9]+)")
LIKE_A_VERSION_HEADING = re.compile(r"^##[ \t]+[vV]?[0-9]+\.[0-9].*$", re.M)     # P100: begins like a version
LIKE_A_VERSION_TAG = re.compile(r"[vV]?[0-9]+\.[0-9].*")
WORD = "PITBOARD_RELEASE_TAG"                         # P100: the release step says the tag it expects


def _vkey(v):
    return tuple(int(x) for x in v.split("."))


def _read(root, *parts):
    with open(os.path.join(root, *parts), encoding="utf-8") as f:
        return f.read()


def manifest_version(root):
    return json.loads(_read(root, ".claude-plugin", "plugin.json"))["version"]


def package_version(root):
    m = re.search(r'^__version__ = "([^"]*)"$', _read(root, "pitboard", "__init__.py"), re.M)
    return m.group(1) if m else None


def headings(root):
    """CHANGELOG.md's release headings, top first: (version, what is in the brackets). Plan headings are not these."""
    return HEADING.findall(_read(root, "CHANGELOG.md"))


# ---- P100 begin: the three checks a stand-in replaces for the red (they see what the older read did not)
def heading_problems(root):
    """P100: a CHANGELOG.md heading that begins like a version and is not three numbers followed by a day, or by
    `not yet released`, in brackets. The older read did not see such a heading at all, above the top dated heading
    or below it. A plan's heading does not begin like a version and is left alone."""
    out = []
    for line in LIKE_A_VERSION_HEADING.findall(_read(root, "CHANGELOG.md")):
        m = HEADING.match(line)
        if not (m and (DATE.fullmatch(m.group(2)) or m.group(2) == UNRELEASED)):
            out.append(f"CHANGELOG.md heading begins like a version and is not three numbers and a day, or "
                       f"'{UNRELEASED}', in brackets: {line.strip()}")
    return out


def odd_tag_problems(tags):
    """P100: a tag that begins like a version and is not `v` and three numbers. A tag that is not a version at all
    is left alone."""
    return [f"the tag {t} on the checked-out commit begins like a version and is not v and three numbers"
            for t in tags if LIKE_A_VERSION_TAG.fullmatch(t) and not TAG.fullmatch(t)]


def expected_tag_problems(root, word):
    """P100: the release step says the tag it expects (the word in PITBOARD_RELEASE_TAG). Why this checkout is not
    a fresh clone of that tag that can be checked; every answer by name, and "could not be read" is one of them."""
    if not TAG.fullmatch(word):
        return [f"{WORD} is {word!r}: not v and three numbers"]
    tags, why = tags_at_head(root)
    if tags is None:
        return [f"{WORD} is {word}, and {why}"]
    out = [] if word in tags else [f"{word} is not on the checked-out commit (the tags there: "
                                   f"{', '.join(tags) or 'none'})"]
    out += [f"{t} is on the checked-out commit too, beside {word}" for t in tags
            if t != word and LIKE_A_VERSION_TAG.fullmatch(t)]
    try:
        _read(root, "CHANGELOG.md")
    except OSError as e:
        out.append(f"CHANGELOG.md could not be read: {type(e).__name__}")
    return out
# ---- P100 end


def tags_at_head(root):
    """P100: (every tag on the checked-out commit, None), or (None, why they could not be read)."""
    if not shutil.which("git"):
        return None, "git is not on the PATH"
    if not os.path.exists(os.path.join(root, ".git")):
        return None, "this is not a git checkout"
    p = subprocess.run(["git", "-C", root, "tag", "--points-at", "HEAD"], capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        return None, f"git could not read the tags (git's exit code: {p.returncode})"
    return p.stdout.split(), None


def _top_dated(heads):
    return next((i for i, (_, when) in enumerate(heads) if DATE.fullmatch(when)), None)


CLONE = re.compile(r"git clone\b(.*)$", re.M)


def clone_problems(root, want):
    """P36 (the family's rule 15, at the tag): every `git clone` line README.md prints names the release a person can
    paste: `--branch v<want>`, where want is the version this tree states. A placeholder, an older or newer tag, a
    branch, or a bare clone of the default branch fails. A README that cannot be read is a problem, not "no lines"."""
    try:
        text = _read(root, "README.md")
    except OSError as e:
        return [f"README.md could not be read: {type(e).__name__}"]
    out = []
    for rest in CLONE.findall(text):
        m = re.search(r"--branch\s+(\S+)", rest)
        if not m:
            out.append(f"README.md clone line has no --branch: git clone{rest}")
        elif m.group(1) != f"v{want}":
            out.append(f"README.md clone line names {m.group(1)}, not v{want}")
    return out


def version_problems(root):
    """Every place that states the version names the same one, on main and in every release."""
    man, pkg, heads = manifest_version(root), package_version(root), headings(root)
    out = [] if pkg == man else [f"pitboard/__init__.py says {pkg}, plugin.json says {man}"]
    out += clone_problems(root, man) + heading_problems(root)                # P100: on a branch
    top = _top_dated(heads)
    if top is None:
        return out + ["CHANGELOG.md has no dated release heading"]
    if heads[top][0] != man:
        out.append(f"CHANGELOG.md's top dated heading is {heads[top][0]}, plugin.json says {man}")
    for v, when in heads[:top]:
        if when != UNRELEASED:
            out.append(f"CHANGELOG.md heading {v} ({when}) above the top dated one is not '{UNRELEASED}'")
        elif _vkey(v) <= _vkey(man):
            out.append(f"CHANGELOG.md's not-yet-released heading names {v}, not later than {man}")
    return out


def tag_problems(root, tag):
    """A tag's clone: the tag's name, without its v, equals every version label in it: plugin.json, __version__,
    and each CHANGELOG.md heading down to the top dated one (so an old label or a not-yet-released heading fails)."""
    want = TAG.fullmatch(tag).group(1)
    out = [f"{where} says {v}, the tag says {want}"
           for where, v in (("plugin.json", manifest_version(root)), ("pitboard/__init__.py", package_version(root)))
           if v != want]
    out += clone_problems(root, want) + heading_problems(root)               # P100: and at a tag
    heads = headings(root)
    top = _top_dated(heads)
    for v, when in heads[:(len(heads) if top is None else top + 1)]:
        if v != want or not DATE.fullmatch(when):
            out.append(f"CHANGELOG.md heading {v} ({when}): the tag says {want}")
    return out


def promise_problems_at_tag(root, tag):
    """P18 (plan 1.29): the tag is refused while a row due in its version has an empty `proven`, unless the row
    names why it can only be proven after the release (`proven_after_release`). Returns (problems, listed ids)."""
    want = TAG.fullmatch(tag).group(1)
    try:
        rows = json.loads(_read(root, "PROMISES.json"))["rows"]
    except (OSError, ValueError, KeyError, TypeError) as e:          # could not be read is not "no rows" (rule 6)
        return [f"PROMISES.json could not be read: {type(e).__name__}"], []
    due = [r for r in rows if r.get("ship_in") == want and not r.get("proven")]
    listed = [r["id"] for r in due if str(r.get("proven_after_release") or "").strip()]
    return [f"{r['id']} is due in {want} and has no proven line" for r in due if r["id"] not in listed], listed


def release_tags_at_head(root):
    """The release tags on the checked-out commit; none on a branch, or where this is not a git checkout."""
    if not shutil.which("git") or not os.path.exists(os.path.join(root, ".git")):
        return []
    p = subprocess.run(["git", "-C", root, "tag", "--points-at", "HEAD"], capture_output=True, text=True, timeout=30)
    return [t for t in p.stdout.split() if TAG.fullmatch(t)]


GOOD_CLONE = "git clone --depth 1 --branch v0.1.2 https://github.com/TheWindstorm/windstorm-pit-board"


def _tree(tmp_path, manifest="0.1.2", package="0.1.2", changelog=("## 0.1.2 (2026-11-24)", "## 0.1.1 (2026-11-22)"),
          clone=GOOD_CLONE):
    root = tmp_path / "tree"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / "pitboard").mkdir()
    (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "windstorm-pit-board", "version": manifest}))
    (root / "pitboard" / "__init__.py").write_text(f'"""Pit Board."""\n__version__ = "{package}"\n')
    if clone is not None:
        (root / "README.md").write_text(f"# Pit Board\n\n```\n{clone}\nwindstorm-pit-board/bin/pitboard setup\n```\n")
    (root / "CHANGELOG.md").write_text("# Changelog\n\n" + "\n- a change\n\n".join(changelog)
                                       + "\n- a change\n\n## Plan 1.23 (2026-11-22)\n- a plan line\n")
    return str(root)


def test_G21_1_one_version_in_every_place(tmp_path):
    """P12 (a guard): the real tree names one version in every place, and each way a place can differ fails."""
    assert version_problems(ROOT) == []
    assert manifest_version(ROOT) == package_version(ROOT)
    assert version_problems(_tree(tmp_path)) == []
    shutil.rmtree(tmp_path / "tree")
    unreleased = ("## 0.1.3 (not yet released)", "## 0.1.2 (2026-11-24)")
    assert version_problems(_tree(tmp_path, changelog=unreleased)) == []
    for kw, want in [
        (dict(package="0.1.1"), "pitboard/__init__.py says 0.1.1, plugin.json says 0.1.2"),
        (dict(manifest="0.1.1", package="0.1.1"), "CHANGELOG.md's top dated heading is 0.1.2, plugin.json says 0.1.1"),
        (dict(changelog=("## 0.1.2 (not yet released)", "## 0.1.2 (2026-11-24)")),
         "CHANGELOG.md's not-yet-released heading names 0.1.2, not later than 0.1.2"),
        (dict(changelog=("## 0.1.3 (soon)", "## 0.1.2 (2026-11-24)")),
         "CHANGELOG.md heading 0.1.3 (soon) above the top dated one is not 'not yet released'"),
        (dict(changelog=("## 0.1.2 (not yet released)",)), "CHANGELOG.md has no dated release heading"),
    ]:
        shutil.rmtree(tmp_path / "tree")
        assert want in version_problems(_tree(tmp_path, **kw)), kw


def test_G21_1_the_readme_clone_line_names_the_release_a_person_can_paste(tmp_path):
    """P36: the README's clone line names the tag of the version this tree states; each way it can be wrong fails."""
    assert clone_problems(ROOT, manifest_version(ROOT)) == []
    assert CLONE.findall(_read(ROOT, "README.md")), "the README prints a clone line"
    for clone, want in [
        (GOOD_CLONE.replace("v0.1.2", "vX.Y.Z"), "README.md clone line names vX.Y.Z, not v0.1.2"),
        (GOOD_CLONE.replace("v0.1.2", "v0.1.1"), "README.md clone line names v0.1.1, not v0.1.2"),
        (GOOD_CLONE.replace("v0.1.2", "main"), "README.md clone line names main, not v0.1.2"),
        ("git clone https://github.com/TheWindstorm/windstorm-pit-board", "README.md clone line has no --branch"),
    ]:
        shutil.rmtree(tmp_path / "tree", ignore_errors=True)
        root = _tree(tmp_path, clone=clone)
        assert any(want in x for x in version_problems(root)), clone
        assert any(want in x for x in tag_problems(root, "v0.1.2")), clone
    shutil.rmtree(tmp_path / "tree")
    assert "README.md could not be read: FileNotFoundError" in version_problems(_tree(tmp_path, clone=None))


def test_G21_1_a_tags_clone_is_refused_unless_its_name_is_every_version_label(tmp_path, monkeypatch):
    """The release step (plan 1.23): run in a fresh clone of a tag, this refuses it unless the tag names every label."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    word = os.environ.get(WORD)
    if word is not None:                                                     # P100: the release step's run
        assert expected_tag_problems(ROOT, word) == [], word
    # Without the word this is a branch's run, as before. What is then NOT checked: a git that could not read the
    # tags, or a fresh clone of the branch in place of the tag, reads as "no tag here", and none of the labels below
    # is compared with a tag. The release step sets the word.
    assert odd_tag_problems(tags_at_head(ROOT)[0] or []) == []
    for tag in ([word] if word is not None else release_tags_at_head(ROOT)):
        assert tag_problems(ROOT, tag) == [], tag
        problems, listed = promise_problems_at_tag(ROOT, tag)
        assert problems == [], (tag, problems)
        print(f"{tag}: rows proven only after the release: {listed or 'none'}")
    assert tag_problems(_tree(tmp_path), "v0.1.2") == []
    shutil.rmtree(tmp_path / "tree")
    old = _tree(tmp_path, manifest="0.1.1", package="0.1.1")                 # the sister skill's fault: an old label
    assert tag_problems(old, "v0.1.2") == ["plugin.json says 0.1.1, the tag says 0.1.2",
                                           "pitboard/__init__.py says 0.1.1, the tag says 0.1.2"]
    shutil.rmtree(tmp_path / "tree")
    left = _tree(tmp_path, changelog=("## 0.1.2 (not yet released)", "## 0.1.1 (2026-11-22)"))
    assert tag_problems(left, "v0.1.2") == ["CHANGELOG.md heading 0.1.2 (not yet released): the tag says 0.1.2",
                                            "CHANGELOG.md heading 0.1.1 (2026-11-22): the tag says 0.1.2"]


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_a_fresh_clone_of_a_tag_finds_its_tag(tmp_path, monkeypatch):
    """`git clone --branch <tag>` checks out the tag's commit with the tag, so the check above runs there."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    src = _tree(tmp_path)
    env = dict(os.environ, HOME=str(tmp_path / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "release"], ["tag", "v0.1.2"]):
        subprocess.run(["git", "-C", src] + cmd, check=True, env=env, capture_output=True, timeout=30)
    clone = str(tmp_path / "clone")
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "v0.1.2", "file://" + src, clone],
                   check=True, env=env, capture_output=True, timeout=60)
    assert release_tags_at_head(clone) == ["v0.1.2"]
    assert release_tags_at_head(src) == ["v0.1.2"]
    subprocess.run(["git", "-C", src, "commit", "-q", "--allow-empty", "-m", "after"], check=True, env=env,
                   capture_output=True, timeout=30)
    assert release_tags_at_head(src) == []                                   # a branch past the tag: nothing to check


def _rows(root, *rows):
    with open(os.path.join(root, "PROMISES.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": list(rows)}, f)


def test_G21_1_a_tag_is_refused_while_a_row_due_in_it_has_no_proven_line(tmp_path):
    """P18 (plan 1.29): a row that leans on a stand-in is seen on a real machine before its version is tagged."""
    root = _tree(tmp_path)
    _rows(root, {"id": "P1", "ship_in": "0.1.2", "proven": "a stock machine, 0.1.2, 2026-11-23"},
          {"id": "P2", "ship_in": "0.1.3", "proven": ""})
    assert promise_problems_at_tag(root, "v0.1.2") == ([], [])
    _rows(root, {"id": "P1", "ship_in": "0.1.2", "proven": ""})
    assert promise_problems_at_tag(root, "v0.1.2") == (["P1 is due in 0.1.2 and has no proven line"], [])
    _rows(root, {"id": "P1", "ship_in": "0.1.2", "proven": "", "proven_after_release": "a count over two days"})
    assert promise_problems_at_tag(root, "v0.1.2") == ([], ["P1"])          # listed, not refused
    _rows(root, {"id": "P1", "ship_in": "0.1.2", "proven": "", "proven_after_release": "  "})
    assert promise_problems_at_tag(root, "v0.1.2")[0] == ["P1 is due in 0.1.2 and has no proven line"]
    with open(os.path.join(root, "PROMISES.json"), "w") as f:
        f.write("{not json")
    assert promise_problems_at_tag(root, "v0.1.2") == (["PROMISES.json could not be read: JSONDecodeError"], [])


# ---------------------------------------------------------------- P100

ODD_HEADINGS = ["## 0.1.2.1 (2026-11-24)",        # four numbers
                "## 0.1.3-rc1 (2026-11-24)",      # a suffix
                "## v0.1.3 (2026-11-24)",         # a v, as a tag has
                "## 0.1.3 2026-11-24",            # no brackets
                "## 0.1.3",                       # no day at all
                "## 0.1.3 (soon)"]                # another word in the brackets
ODD_TAGS = ["v0.1.2.1", "v0.1.3-rc1", "0.1.3", "v0.1", "V0.1.3"]
GIT_ENV = dict(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def _git(root, *cmd, env=None):
    return subprocess.run(["git", "-C", root] + list(cmd), check=True, env=env, capture_output=True, text=True,
                          timeout=60)


def _repo(tmp_path, monkeypatch):
    """A planted tree as a git repository with one commit, and the environment its git runs with."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    src = _tree(tmp_path)
    env = dict(os.environ, HOME=str(tmp_path / "home"), **GIT_ENV)
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "release"]):
        _git(src, *cmd, env=env)
    return src, env


def _clone(src, ref, to, env):
    """The way the release step clones: one commit, by the name of a tag (or a branch)."""
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", ref, "file://" + src, to], check=True, env=env,
                   capture_output=True, timeout=60)
    return to


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_P100_a_tag_or_a_heading_that_begins_like_a_version_and_is_not_one_is_refused(tmp_path, monkeypatch):
    """Six planted headings, each above the top dated heading and below it, read on a branch and at a tag; five
    planted tags, each read where it was made and in a clone of that tag made the way the release step clones. What
    is not a version at all (a plan's heading, a word, a tag of another kind) is left alone."""
    faults = []                                    # every planted one is read, so a red run names each one unseen
    for odd in ODD_HEADINGS:
        for where, changelog in (("above", (odd, "## 0.1.2 (2026-11-24)", "## 0.1.1 (2026-11-22)")),
                                 ("below", ("## 0.1.2 (2026-11-24)", odd, "## 0.1.1 (2026-11-22)"))):
            root = _tree(tmp_path, changelog=changelog)
            for run, got in (("on a branch", version_problems(root)), ("at a tag", tag_problems(root, "v0.1.2"))):
                if not any("begins like a version" in p and p.endswith(odd) for p in got):
                    faults.append(f"heading {odd!r} {where} the top dated one, {run}: not refused by name: {got}")
            shutil.rmtree(tmp_path / "tree")
    alone = _tree(tmp_path, changelog=("## 0.1.3 (not yet released)", "## 0.1.2 (2026-11-24)", "## Notes on 0.1.2",
                                       "## 2026 in review", "## 0.1.1 (2026-11-22)"))
    if heading_problems(alone) or version_problems(alone):
        faults.append(f"a heading that is no version was not left alone: {version_problems(alone)}")
    shutil.rmtree(tmp_path / "tree")

    src, env = _repo(tmp_path, monkeypatch)
    for n, odd in enumerate(ODD_TAGS):
        _git(src, "tag", odd, env=env)
        clone = _clone(src, odd, str(tmp_path / f"clone{n}"), env)
        for where, root in (("where it was made", src), ("in a clone of it", clone)):
            tags, why = tags_at_head(root)
            got = odd_tag_problems(tags or [])
            if why or not any(f"the tag {odd} " in p and "begins like a version" in p for p in got):
                faults.append(f"tag {odd!r} {where}: not refused by name: {why or got}")
        if release_tags_at_head(clone):
            faults.append(f"tag {odd!r}: taken for a release tag: {release_tags_at_head(clone)}")
        _git(src, "tag", "-d", odd, env=env)
    for word in ("pilot-ok", "before-the-move", "nightly-2026-11-25"):
        _git(src, "tag", word, env=env)
    if odd_tag_problems(tags_at_head(src)[0]):
        faults.append(f"a tag that is no version was not left alone: {odd_tag_problems(tags_at_head(src)[0])}")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_P100_the_release_step_says_the_tag_it_expects(tmp_path, monkeypatch):
    """With PITBOARD_RELEASE_TAG set, the release step's run fails by name when git could not read the tags, when the
    checkout is not that tag's, when CHANGELOG.md could not be read, and when the word is no release tag."""
    faults = []
    src, env = _repo(tmp_path, monkeypatch)
    _git(src, "tag", "v0.1.2", env=env)
    clone = _clone(src, "v0.1.2", str(tmp_path / "clone"), env)
    if expected_tag_problems(clone, "v0.1.2") != []:
        faults.append(f"a fresh clone of the tag: {expected_tag_problems(clone, 'v0.1.2')}")
    for word in ("0.1.2", "v0.1", "v0.1.2-rc1", "latest", ""):
        if expected_tag_problems(clone, word) != [f"{WORD} is {word!r}: not v and three numbers"]:
            faults.append(f"the word {word!r}: {expected_tag_problems(clone, word)}")

    _git(src, "commit", "-q", "--allow-empty", "-m", "after the tag", env=env)
    branch = _clone(src, "main", str(tmp_path / "branch"), env)             # the branch in place of the tag
    got = expected_tag_problems(branch, "v0.1.2")
    if got != ["v0.1.2 is not on the checked-out commit (the tags there: none)"]:
        faults.append(f"a clone of the branch with the word set: {got}")
    if release_tags_at_head(branch) != []:                                   # without the word: as before
        faults.append("a clone of the branch without the word is no longer a branch's run")

    _git(clone, "tag", "v0.1.3", env=env)                                    # another version's tag on the commit
    got = expected_tag_problems(clone, "v0.1.2")
    if got != ["v0.1.3 is on the checked-out commit too, beside v0.1.2"]:
        faults.append(f"another version's tag on the same commit: {got}")
    _git(clone, "tag", "-d", "v0.1.3", env=env)

    os.rename(os.path.join(clone, "CHANGELOG.md"), os.path.join(clone, "CHANGELOG.away"))
    got = expected_tag_problems(clone, "v0.1.2")
    if got != ["CHANGELOG.md could not be read: FileNotFoundError"]:
        faults.append(f"CHANGELOG.md away: {got}")
    os.rename(os.path.join(clone, "CHANGELOG.away"), os.path.join(clone, "CHANGELOG.md"))

    import sys                                                               # the real tree's own run, with the word
    child = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", os.path.join(
        "tests", "test_g21_versions.py") + "::test_G21_1_a_tags_clone_is_refused_unless_its_name_is_every_version_label"],
        cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **{WORD: "v9.9.9"}), capture_output=True, text=True,
        timeout=300, stdin=subprocess.DEVNULL)
    if child.returncode != 1 or "v9.9.9" not in child.stdout or "1 failed" not in child.stdout:
        faults.append(f"this tree's own run with the word set to a tag it is not: exit {child.returncode}: "
                      + (child.stdout.strip().splitlines() or [""])[-1])

    stand_in = tmp_path / "bin"                                              # a git that answers with an error
    stand_in.mkdir()
    (stand_in / "git").write_text("#!/bin/sh\necho 'fatal: a stand-in that cannot read' >&2\nexit 128\n")
    (stand_in / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{stand_in}{os.pathsep}{os.environ['PATH']}")
    got = expected_tag_problems(clone, "v0.1.2")
    if got != [f"{WORD} is v0.1.2, and git could not read the tags (git's exit code: 128)"]:
        faults.append(f"a git that answers with an error: {got}")
    if release_tags_at_head(clone) != []:                                    # without the word: as before, unseen
        faults.append("a git that answers with an error, without the word: no longer read as a branch's run")
    assert not faults, "\n".join(faults)

"""G21.1 (plan 1.23): one version in every place, and a tag's fresh clone is refused unless its name is every label.

A sister skill's manifest named an old version through three releases, so `claude plugin update` said it was already
at the latest version and kept the old code. Here the version is stated in .claude-plugin/plugin.json, in
pitboard/__init__.py (__version__, which `pitboard version` prints) and in CHANGELOG.md's top dated heading.
P341: from the first change after a release until the next release commit the tree states X.Y.Z-dev, the version to
come, and its README names the release before it, the one a person can paste."""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADING = re.compile(r"^## ([0-9]+\.[0-9]+\.[0-9]+) \((.*)\)\s*$", re.M)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
UNRELEASED = "not yet released"
NOT_OUT = re.compile(r"^Not released yet\b.*$", re.M)        # P190: the branch's line under the heading aimed at
TAG = re.compile(r"v([0-9]+\.[0-9]+\.[0-9]+)")


DEV = re.compile(r"([0-9]+\.[0-9]+\.[0-9]+)-dev")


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


def _top_dated(heads):
    return next((i for i, (_, when) in enumerate(heads) if DATE.fullmatch(when)), None)


def shipped_version(root):
    """The version README.md's lines name: the release a person can paste. P341: in a -dev tree that is the top dated
    heading's, the last release; else the version the tree states."""
    man, heads = manifest_version(root), headings(root)
    top = _top_dated(heads)
    return heads[top][0] if DEV.fullmatch(man) and top is not None else man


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


NOT_YET = re.compile(r"^## What (.*) does not do yet$", re.M)


def not_yet_problems(root, want):
    """P309: README.md's list of what this release does not do yet has one heading, and it names the version this
    tree states: "## What <want> does not do yet". A heading that names an older version tells the person its list is
    another release's. A README that cannot be read is a problem, not "no heading"."""
    try:
        text = _read(root, "README.md")
    except OSError as e:
        return [f"README.md could not be read: {type(e).__name__}"]
    named = NOT_YET.findall(text)
    if len(named) != 1:
        return [f"README.md has {len(named)} headings '## What <version> does not do yet', not one"]
    return [] if named[0] == want else [f"README.md heads its list 'What {named[0]} does not do yet', not {want}"]

def version_problems(root):
    """Every place that states the version names the same one, on main and in every release."""
    man, pkg, heads = manifest_version(root), package_version(root), headings(root)
    out = [] if pkg == man else [f"pitboard/__init__.py says {pkg}, plugin.json says {man}"]
    dev, top, shipped = DEV.fullmatch(man), _top_dated(heads), shipped_version(root)
    out += clone_problems(root, shipped) + not_yet_problems(root, shipped)
    out += heading_shape_problems(root)
    if top is None:
        return out + ["CHANGELOG.md has no dated release heading"]
    if dev:
        return out + dev_problems(man, dev.group(1), heads, top)
    if top:
        out.append(f"CHANGELOG.md has changes not yet released above {heads[top][0]}, and plugin.json says {man}: "
                   f"a tree after a release says {heads[0][0]}-dev")
    if heads[top][0] != man:
        out.append(f"CHANGELOG.md's top dated heading is {heads[top][0]}, plugin.json says {man}")
    for v, when in heads[:top]:
        if when != UNRELEASED:
            out.append(f"CHANGELOG.md heading {v} ({when}) above the top dated one is not '{UNRELEASED}'")
        elif _vkey(v) <= _vkey(man):
            out.append(f"CHANGELOG.md's not-yet-released heading names {v}, not later than {man}")
    return out


def dev_problems(man, base, heads, top):
    """P341: a tree that is not the release: one heading not yet released, for the version it states without -dev, and
    that version is later than the top dated one."""
    out = []
    if heads[:top] != [(base, UNRELEASED)]:
        out.append(f"plugin.json says {man}, and CHANGELOG.md's headings above the top dated one are "
                   f"{', '.join(f'{v} ({w})' for v, w in heads[:top]) or 'none'}, not one '{base} ({UNRELEASED})'")
    if _vkey(base) <= _vkey(heads[top][0]):
        out.append(f"plugin.json says {man}, not later than the top dated heading {heads[top][0]}")
    return out


def tag_problems(root, tag):
    """A tag's clone: the tag's name, without its v, equals every version label in it: plugin.json, __version__,
    and each CHANGELOG.md heading down to the top dated one (so an old label or a not-yet-released heading fails)."""
    want = TAG.fullmatch(tag).group(1)
    out = [f"{where} says {v}, the tag says {want}"
           for where, v in (("plugin.json", manifest_version(root)), ("pitboard/__init__.py", package_version(root)))
           if v != want]
    out += clone_problems(root, want) + not_yet_problems(root, want) + heading_shape_problems(root)
    heads = headings(root)
    top = _top_dated(heads)
    for v, when in heads[:(len(heads) if top is None else top + 1)]:
        if v != want or not DATE.fullmatch(when):
            out.append(f"CHANGELOG.md heading {v} ({when}): the tag says {want}")
    out += [f"CHANGELOG.md holds the line '{line.rstrip()}': a tagged tree would tell the person its release is not out"
            for line in NOT_OUT.findall(_read(root, "CHANGELOG.md"))]                       # P190
    return out


RELEASE_ZONE = "UTC, the time zone of a release's day"        # P350: the one the plan names (G21.1)


def tag_day(root, tag):
    """P190, P350: the day of the moment git records on the tag, read in UTC (RELEASE_ZONE), so the offset the tag
    carries never moves it: the tagger's moment of an annotated tag; for a tag with no tagger, its commit's. None where
    git cannot say."""
    git = shutil.which("git")
    if not git:
        return None
    fmt = "%(taggerdate:unix) %(*committerdate:unix) %(committerdate:unix)"      # seconds: the moment, with no offset
    try:
        p = subprocess.run([git, "-C", root, "for-each-ref", "--format=" + fmt, "refs/tags/" + tag],
                           capture_output=True, text=True, encoding="utf-8", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    moments = p.stdout.split() if p.returncode == 0 else []
    if not moments or not moments[0].isdigit():
        return None
    return datetime.fromtimestamp(int(moments[0]), timezone.utc).strftime("%Y-%m-%d")


def tag_day_problems(root, tag):
    """P190: the top dated CHANGELOG.md heading names the day the tag was made, never the day aimed at or another.
    Where the tag's day cannot be read, that is said by name, never taken for a match."""
    day = tag_day(root, tag)
    if day is None:
        return [f"the day tag {tag} was made could not be read"]
    heads = headings(root)
    top = _top_dated(heads)
    if top is not None and heads[top][1] != day:
        return [f"CHANGELOG.md's top dated heading {heads[top][0]} names {heads[top][1]}; tag {tag} was made {day} in "
                + RELEASE_ZONE]
    return []


def promise_problems_at_tag(root, tag):
    """P18 (plan 1.29): the tag is refused while a row due in its version has an empty `proven`, unless the row
    names why it can only be proven after the release (`proven_after_release`). Returns (problems, listed ids)."""
    want = TAG.fullmatch(tag).group(1)
    try:
        rows = json.loads(_read(root, "PROMISES.json"))["rows"]
    except (OSError, ValueError, KeyError, TypeError) as e:          # could not be read is not "no rows" (rule 6)
        return [f"PROMISES.json could not be read: {type(e).__name__}"], []
    due = [r for r in rows if r.get("ship_in") == want and not r.get("proven") and not str(r.get("filed") or "").strip()]
    listed = [r["id"] for r in due if str(r.get("proven_after_release") or "").strip()]
    return [f"{r['id']} is due in {want} and has no proven line" for r in due if r["id"] not in listed], listed


def release_tags_at_head(root):
    """The release tags on the checked-out commit; none on a branch, or where this is not a git checkout."""
    if not shutil.which("git") or not os.path.exists(os.path.join(root, ".git")):
        return []
    p = subprocess.run(["git", "-C", root, "tag", "--points-at", "HEAD"], capture_output=True, text=True, encoding="utf-8", timeout=30)
    return [t for t in p.stdout.split() if TAG.fullmatch(t)]


def tags_unread(root):
    """P320: why the tags on the checked-out commit could not be read, or None where they were read. No .git at all (a
    copied tree) is not a git checkout: there is nothing to read, and None too."""
    if not os.path.exists(os.path.join(root, ".git")):
        return None
    git, said = shutil.which("git"), "the tags on this commit could not be read: "
    if not git:
        return said + "no git on the PATH"
    try:
        p = subprocess.run([git, "-C", root, "tag", "--points-at", "HEAD"], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return said + type(e).__name__
    return None if p.returncode == 0 else said + f"git answered with exit code {p.returncode}"


LIKE_A_HEADING = re.compile(r"^##\s*[vV]?[0-9].*$", re.M)
LIKE_A_TAG = re.compile(r"[vV]?[0-9]")


def heading_shape_problems(root):
    """P100: a CHANGELOG.md heading that begins like a version and is not a release heading HEADING reads. Without
    this, the checks above pass such a heading by not seeing it (0.1.2.1, v0.1.3, 0.1.3-rc1, a heading with no day)."""
    return [f"CHANGELOG.md heading '{line.rstrip()}' begins like a version and is not "
            "'## MAJOR.MINOR.PATCH (a day, or not yet released)'"
            for line in LIKE_A_HEADING.findall(_read(root, "CHANGELOG.md")) if not _release_heading(line)]


def _release_heading(line):
    """P100: three numbers, and in the brackets a day or `not yet released`, wherever the heading stands."""
    m = HEADING.fullmatch(line)
    return bool(m) and (DATE.fullmatch(m.group(2)) is not None or m.group(2) == UNRELEASED)


def tag_shape_problems(root):
    """P100: a tag on the checked-out commit that begins like a version and is not v and three numbers. Without this,
    release_tags_at_head() passes such a tag by not seeing it, and its clone is never checked."""
    if not shutil.which("git") or not os.path.exists(os.path.join(root, ".git")):
        return []
    p = subprocess.run(["git", "-C", root, "tag", "--points-at", "HEAD"], capture_output=True, text=True, encoding="utf-8", timeout=30)
    return [f"tag {t} begins like a version and is not vMAJOR.MINOR.PATCH"
            for t in p.stdout.split() if LIKE_A_TAG.match(t) and not TAG.fullmatch(t)]


RELEASE_WORD = "PITBOARD_RELEASE_TAG"


def release_step_problems(root, word):
    """P100: what the release step holds when it says the tag it expects. Run in the tag's fresh clone as
        PITBOARD_RELEASE_TAG=vX.Y.Z python3 -m pytest tests/
    Three answers, each by name: git could not be read (with git's own exit code); this checkout is not that tag's
    (the tag is not on its commit, or another version-like tag is); the changelog could not be read. Then the tag's
    own checks. Without the word none of this can be told from a branch's run (see the test below)."""
    if not TAG.fullmatch(word):
        return [f"{RELEASE_WORD} is '{word}', which is not vMAJOR.MINOR.PATCH"]
    git = shutil.which("git")
    if not git:
        return ["the tags on this commit could not be read: no git on the PATH"]
    try:
        p = subprocess.run([git, "-C", root, "tag", "--points-at", "HEAD"], capture_output=True, text=True, encoding="utf-8", timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"the tags on this commit could not be read: {type(e).__name__}"]
    if p.returncode != 0:
        return [f"the tags on this commit could not be read: git answered with exit code {p.returncode}"]
    like = sorted(t for t in p.stdout.split() if LIKE_A_TAG.match(t))
    if like != [word]:
        return [f"this checkout is not {word}'s: the version tags on its commit are {', '.join(like) or 'none'}"]
    try:
        _read(root, "CHANGELOG.md")
    except (OSError, UnicodeError) as e:
        return [f"CHANGELOG.md could not be read: {type(e).__name__}"]
    return tag_problems(root, word) + tag_day_problems(root, word) + promise_problems_at_tag(root, word)[0]


GOOD_CLONE = "git clone --depth 1 --branch v0.1.2 https://github.com/TheWindstorm/windstorm-pit-board"


def _tree(tmp_path, manifest="0.1.2", package="0.1.2", changelog=("## 0.1.2 (2026-11-24)", "## 0.1.1 (2026-11-22)"),
          clone=GOOD_CLONE, not_yet="## What 0.1.2 does not do yet"):
    root = tmp_path / "tree"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / "pitboard").mkdir()
    (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "windstorm-pit-board", "version": manifest}))
    (root / "pitboard" / "__init__.py").write_text(f'"""Pit Board."""\n__version__ = "{package}"\n')
    if clone is not None:
        (root / "README.md").write_text(f"# Pit Board\n\n```\n{clone}\nwindstorm-pit-board/bin/pitboard setup\n```\n"
                                        + (f"\n{not_yet}\n\n- a line\n" if not_yet is not None else ""))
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
    dev = dict(manifest="0.1.3-dev", package="0.1.3-dev")
    assert version_problems(_tree(tmp_path, changelog=unreleased, **dev)) == []                  # P341
    for kw, want in [
        (dict(changelog=unreleased), "CHANGELOG.md has changes not yet released above 0.1.2, and plugin.json says 0.1.2: "
                                     "a tree after a release says 0.1.3-dev"),                           # P341, four
        (dict(dev, package="0.1.2", changelog=unreleased), "pitboard/__init__.py says 0.1.2, plugin.json says 0.1.3-dev"),
        (dev, "plugin.json says 0.1.3-dev, and CHANGELOG.md's headings above the top dated one are none, not one "
              "'0.1.3 (not yet released)'"),
        (dict(manifest="0.1.2-dev", package="0.1.2-dev", changelog=("## 0.1.2 (not yet released)", "## 0.1.2 (2026-11-24)")),
         "plugin.json says 0.1.2-dev, not later than the top dated heading 0.1.2"),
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
    assert clone_problems(ROOT, shipped_version(ROOT)) == []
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


def test_G21_1_P309_the_readme_list_of_what_this_release_does_not_do_yet_names_its_version(tmp_path):
    """P309: the README's heading over what this release does not do yet names the version this tree states, in the
    version check and in a tag's check; an older, a newer, a missing and a second heading each fail by name."""
    assert not_yet_problems(ROOT, shipped_version(ROOT)) == []
    for heading, want in [
        ("## What 0.1.1 does not do yet", "README.md heads its list 'What 0.1.1 does not do yet', not 0.1.2"),
        ("## What 0.1.3 does not do yet", "README.md heads its list 'What 0.1.3 does not do yet', not 0.1.2"),
        ("## What X.Y.Z does not do yet", "README.md heads its list 'What X.Y.Z does not do yet', not 0.1.2"),
        ("## What this version does not do", "README.md has 0 headings '## What <version> does not do yet', not one"),
        ("## What 0.1.2 does not do yet\n\n## What 0.1.1 does not do yet",
         "README.md has 2 headings '## What <version> does not do yet', not one"),
    ]:
        shutil.rmtree(tmp_path / "tree", ignore_errors=True)
        root = _tree(tmp_path, not_yet=heading)
        assert want in version_problems(root), heading
        assert want in tag_problems(root, "v0.1.2"), heading
    shutil.rmtree(tmp_path / "tree")
    assert "README.md could not be read: FileNotFoundError" in not_yet_problems(_tree(tmp_path, clone=None), "0.1.2")

def test_G21_1_a_tags_clone_is_refused_unless_its_name_is_every_version_label(tmp_path, monkeypatch):
    """The release step (plan 1.23): run in a fresh clone of a tag, this refuses it unless the tag names every label."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    assert tag_shape_problems(ROOT) == []                                    # P100: no tag here is passed over
    word = os.environ.get(RELEASE_WORD)
    if word is not None:                                                     # P100: the release step said its tag
        assert release_step_problems(ROOT, word) == [], word
    # Without the word this run is a branch's, or cannot be told from one: a git that fails, or a clone of the wrong
    # thing, reads as "no tag here" and nothing below is checked. It stays so because a CI leg must not turn red for
    # its machine's git, and no leg can be run from a branch to see.
    for tag in release_tags_at_head(ROOT):                                   # only in a tag's checkout
        assert tag_problems(ROOT, tag) == [] and tag_day_problems(ROOT, tag) == [], tag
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


ODD_HEADINGS = ["## 0.1.2.1 (2026-11-30)", "## v0.1.3 (2026-11-26)", "## 0.1.3", "## 0.1 (2026-11-26)",
                "## 0.1.3-rc1 (not yet released)", "## 0.1.3 (2026-11-26) and more",
                "## 0.1.3 (soon)", "## 0.1.3 2026-11-26"]                 # another word in the brackets; no brackets
ODD_TAGS = ["v0.1.2.1", "v0.1.3-rc1", "0.1.3", "v1.2", "V0.1.3"]


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_a_tag_or_heading_that_begins_like_a_version_and_is_not_three_numbers_is_refused_by_name(tmp_path, monkeypatch):
    """P100: a release heading or a tag the checks cannot read is a problem with its own name in it, never passed
    over. A plan's heading, and a tag that is not a version at all, do not begin like a version and are left alone."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    assert heading_shape_problems(ROOT) == [] and tag_shape_problems(ROOT) == []
    assert heading_shape_problems(_tree(tmp_path)) == []                      # "## Plan 1.23 (...)" is not one
    for odd in ODD_HEADINGS:
        want = (f"CHANGELOG.md heading '{odd}' begins like a version and is not "
                "'## MAJOR.MINOR.PATCH (a day, or not yet released)'")
        for changelog in ((odd, "## 0.1.2 (2026-11-24)"), ("## 0.1.2 (2026-11-24)", odd)):   # above the top dated one, and below
            shutil.rmtree(tmp_path / "tree")
            root = _tree(tmp_path, changelog=changelog)
            assert heading_shape_problems(root) == [want], odd
            assert want in version_problems(root) and want in tag_problems(root, "v0.1.2"), odd       # on a branch, at a tag
    shutil.rmtree(tmp_path / "tree")
    src = _tree(tmp_path)
    env = dict(os.environ, HOME=str(tmp_path / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")

    def git(*cmd):
        subprocess.run(["git", "-C", src] + list(cmd), check=True, env=env, capture_output=True, timeout=30)

    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "release"], ["tag", "v0.1.2"], ["tag", "pilot"]):
        git(*cmd)
    assert tag_shape_problems(src) == [] and release_tags_at_head(src) == ["v0.1.2"]
    for odd in ODD_TAGS:
        git("tag", odd)
        assert tag_shape_problems(src) == [f"tag {odd} begins like a version and is not vMAJOR.MINOR.PATCH"], odd
        assert release_tags_at_head(src) == ["v0.1.2"]                       # the older read does not see it at all
        git("tag", "-d", odd)
    git("tag", "v0.1.2.1")
    clone = str(tmp_path / "clone")                                          # as the release step meets it
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "v0.1.2.1", "file://" + src, clone],
                   check=True, env=env, capture_output=True, timeout=60)
    assert "tag v0.1.2.1 begins like a version and is not vMAJOR.MINOR.PATCH" in tag_shape_problems(clone)
    git("commit", "-q", "--allow-empty", "-m", "after")
    assert tag_shape_problems(src) == []                                     # a branch past the tags: nothing at HEAD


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


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_the_release_step_told_its_tag_refuses_what_it_cannot_read_and_a_clone_of_the_wrong_thing(tmp_path, monkeypatch):
    """P100: with PITBOARD_RELEASE_TAG set, "git could not be read", "this is not that tag's clone" and "the changelog
    could not be read" are failures with their own names, never "no tag here"; the tag's own clone passes."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    src = _tree(tmp_path)
    _rows(src, {"id": "P1", "ship_in": "0.1.2", "proven": "a stock machine, 0.1.2, 2026-11-23"})
    env = dict(os.environ, HOME=str(tmp_path / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_COMMITTER_DATE="2026-11-24T12:00:00+00:00")                # P190: made on its heading's day

    def git(*cmd, at=src):
        subprocess.run(["git", "-C", at] + list(cmd), check=True, env=env, capture_output=True, timeout=60)

    def clone(name, *how):
        to = str(tmp_path / name)
        subprocess.run(["git", "clone", "-q"] + list(how) + ["file://" + src, to], check=True, env=env,
                       capture_output=True, timeout=60)
        return to

    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "release"], ["tag", "v0.1.2"]):
        git(*cmd)
    good = clone("good", "--depth", "1", "--branch", "v0.1.2")
    assert release_step_problems(good, "v0.1.2") == []                       # the tag's own fresh clone
    for word in ("0.1.2", "v0.1.2.1", "v0.1", ""):                           # the word itself
        assert release_step_problems(good, word) == [f"{RELEASE_WORD} is '{word}', which is not vMAJOR.MINOR.PATCH"]
    assert release_step_problems(good, "v0.1.3") == [
        "this checkout is not v0.1.3's: the version tags on its commit are v0.1.2"]
    git("commit", "-q", "--allow-empty", "-m", "after")                      # the branch has gone on past the tag
    branch = clone("branch", "--depth", "1")                                 # a fresh clone of the wrong thing
    assert release_step_problems(branch, "v0.1.2") == [
        "this checkout is not v0.1.2's: the version tags on its commit are none"]
    assert release_tags_at_head(branch) == []                                # the older read: nothing checked, nothing said
    git("tag", "v0.1.2.1", "v0.1.2")                                         # a second version-like tag on the commit
    assert release_step_problems(clone("two", "--branch", "v0.1.2"), "v0.1.2") == [
        "this checkout is not v0.1.2's: the version tags on its commit are v0.1.2, v0.1.2.1"]
    os.remove(os.path.join(good, "CHANGELOG.md"))
    assert release_step_problems(good, "v0.1.2") == ["CHANGELOG.md could not be read: FileNotFoundError"]
    path = os.environ["PATH"]
    bad = tmp_path / "badgit"
    bad.mkdir()
    (bad / "git").write_text("#!/bin/sh\nexit 128\n")
    os.chmod(bad / "git", 0o755)
    if os.name != "nt":                         # Windows starts no script as `git`; the release step runs on Linux
        monkeypatch.setenv("PATH", str(bad) + os.pathsep + path)             # a git that answers with an error
        assert release_step_problems(good, "v0.1.2") == [
            "the tags on this commit could not be read: git answered with exit code 128"]
        assert release_tags_at_head(good) == [] and tag_shape_problems(good) == []  # the older reads: "no tag here"
    (tmp_path / "nogit").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "nogit"))                      # no git at all
    assert release_step_problems(good, "v0.1.2") == ["the tags on this commit could not be read: no git on the PATH"]
    monkeypatch.setenv("PATH", path)


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_P100_each_planted_tag_in_its_clone_the_headings_left_alone_and_more_words_each_by_name(tmp_path,
                                                                                                        monkeypatch):
    """P100, more of what its two tests above hold: every planted tag in a clone made the way the release step clones,
    never taken for a release tag there; "not yet released" at the top and a heading that begins with a word left
    alone; tags that are no version left alone; two more words that are no release tag; a second release tag on the
    commit; and this tree's own run with the word set to a tag it is not."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    alone = _tree(tmp_path, changelog=("## 0.1.3 (not yet released)", "## 0.1.2 (2026-11-24)", "## Notes on 0.1.2",
                                       "## 0.1.1 (2026-11-22)"))
    assert heading_shape_problems(alone) == []
    assert not [p for p in version_problems(alone) if "begins like a version" in p], version_problems(alone)
    shutil.rmtree(tmp_path / "tree")
    src = _tree(tmp_path)
    env = dict(os.environ, HOME=str(tmp_path / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid")

    def git(*cmd, at=src):
        subprocess.run(["git", "-C", at] + list(cmd), check=True, env=env, capture_output=True, timeout=60)

    def clone(name, *how):
        to = str(tmp_path / name)
        subprocess.run(["git", "clone", "-q"] + list(how) + ["file://" + src, to], check=True, env=env,
                       capture_output=True, timeout=60)
        return to

    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "release"]):
        git(*cmd)
    faults = []
    for n, odd in enumerate(ODD_TAGS):
        git("tag", odd)
        there = clone(f"odd{n}", "--depth", "1", "--branch", odd)
        if tag_shape_problems(there) != [f"tag {odd} begins like a version and is not vMAJOR.MINOR.PATCH"]:
            faults.append(f"tag {odd} in its clone: {tag_shape_problems(there)}")
        if release_tags_at_head(there) != []:
            faults.append(f"tag {odd} in its clone is taken for a release tag: {release_tags_at_head(there)}")
        git("tag", "-d", odd)
    for word in ("pilot-ok", "before-the-move", "nightly-2026-11-26"):
        git("tag", word)
    if tag_shape_problems(src) != []:
        faults.append(f"tags that are no version are not left alone: {tag_shape_problems(src)}")
    git("tag", "v0.1.2")
    good = clone("good", "--depth", "1", "--branch", "v0.1.2")
    for word in ("v0.1.2-rc1", "latest"):
        if release_step_problems(good, word) != [f"{RELEASE_WORD} is '{word}', which is not vMAJOR.MINOR.PATCH"]:
            faults.append(f"the word {word!r}: {release_step_problems(good, word)}")
    git("tag", "v0.1.3")                                                     # a second release tag on the commit
    got = release_step_problems(clone("two", "--branch", "v0.1.2"), "v0.1.2")
    if got != ["this checkout is not v0.1.2's: the version tags on its commit are v0.1.2, v0.1.3"]:
        faults.append(f"a second release tag on the commit: {got}")
    own = "tests/test_g21_versions.py::test_G21_1_a_tags_clone_is_refused_unless_its_name_is_every_version_label"
    child = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", own],
        cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **{RELEASE_WORD: "v9.9.9"}), capture_output=True,
        text=True, timeout=300, stdin=subprocess.DEVNULL)
    if child.returncode != 1 or "v9.9.9" not in child.stdout or "1 failed" not in child.stdout:
        faults.append(f"this tree's own run with the word set to a tag it is not: exit {child.returncode}: "
                      + (child.stdout.strip().splitlines() or [""])[-1])
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_G21_1_P190_a_tag_is_refused_when_its_changelog_names_another_day_or_says_not_released_yet(tmp_path,
                                                                                                    monkeypatch):
    """P190: at a tag, the top dated CHANGELOG.md heading names the day git records on the tag (the tagger's date; for
    a tag with no tagger, its commit's), and the branch's line "Not released yet" is gone. The day is read in UTC since
    P350, whose own test holds the hours around midnight; each time here is the same day in its own offset and in UTC.
    Seen 2026-12-04 in the gate's own code: it read that the top heading had a date, never which day, so a tag made on
    another day, or a tree still saying the release is not out, passed. Each tree is read in a fresh clone of
    its tag, the way the release step reads it, and each refusal names what it read."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    aimed = "Not released yet: 2026-11-24 is the day aimed at."
    cases = [  # (name, top heading, when the tag is made, annotated, what the release step says)
        ("late in the day", "## 0.1.2 (2026-11-24)", "2026-11-24T23:30:00+00:00", True, []),
        ("another day", "## 0.1.2 (2026-11-24)", "2026-11-25T10:00:00-05:00", True,
         ["CHANGELOG.md's top dated heading 0.1.2 names 2026-11-24; tag v0.1.2 was made 2026-11-25 in " + RELEASE_ZONE]),
        ("the line left in", "## 0.1.2 (2026-11-24)\n" + aimed, "2026-11-24T12:00:00+00:00", True,
         [f"CHANGELOG.md holds the line '{aimed}': a tagged tree would tell the person its release is not out"]),
        ("no tagger, its commit's day", "## 0.1.2 (2026-11-24)", "2026-11-24T12:00:00+00:00", False, []),
        ("no tagger, another day", "## 0.1.2 (2026-11-24)", "2026-11-23T10:00:00-05:00", False,
         ["CHANGELOG.md's top dated heading 0.1.2 names 2026-11-24; tag v0.1.2 was made 2026-11-23 in " + RELEASE_ZONE])]
    faults = []
    for n, (name, top, when, annotated, want) in enumerate(cases):
        src = _tree(tmp_path / f"src{n}", changelog=(top, "## 0.1.1 (2026-11-22)"))
        _rows(src, {"id": "P1", "ship_in": "0.1.2", "proven": "a stock machine, 0.1.2, 2026-11-23"})
        env = dict(os.environ, HOME=str(tmp_path / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@example.invalid", GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        tag = ["tag", "-a", "-m", "release", "v0.1.2"] if annotated else ["tag", "v0.1.2"]
        for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "release"], tag):
            subprocess.run(["git", "-C", src] + cmd, check=True, env=env, capture_output=True, timeout=60)
        there = str(tmp_path / f"clone{n}")
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "v0.1.2", "file://" + src, there],
                       check=True, env=env, capture_output=True, timeout=60)
        got = release_step_problems(there, "v0.1.2")
        if got != want:
            faults.append(f"{name}: the release step says {got}, not {want}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)

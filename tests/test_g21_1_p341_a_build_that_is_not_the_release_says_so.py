"""P341 (G21.1, 0.1.7): a build that is not the release never carries the release's number.

Read 2026-12-22: a build of 0.1.6 on a test machine, days before that release, said it was 0.1.6. And the launcher and
the home copy's check took three numbers only, so a version that ends in -dev was passed over by both. Here: every
reader of a version takes X.Y.Z-dev whole, sorted after the release before it and before X.Y.Z; the release step and a
tag's check refuse a tree that states one; and a catalog's entry must name a release tag and that tag's commit."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys

import pytest

import test_g21_stablecopy as copy_tests
import test_g21_versions as versions
from pitboard import __version__, cli, launch, stablecopy
from test_g21_1_p138_the_release_step import GIT, GREEN, Made
from test_g21_launch import pick, world  # noqa: F401 (world is a fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEFORE, DEV, RELEASE = "0.1.6", "0.1.7-dev", "0.1.7"


def test_G21_1_P341_every_reader_takes_a_dev_version_whole_between_the_two_releases(world):  # noqa: F811
    key = launch._vkey
    assert key(BEFORE) < key(DEV) < key(RELEASE) and key("0.1.99") < key("0.2.0-dev") < key("0.2.0")
    assert key("0.9.9") < key("1.0.0-dev") < key("1.0.0")
    for other in ("0.1.7-dev1", "0.1.7-rc1", "0.1.7dev", "0.1-dev", "0.1.7-dev\nx", "", None):
        assert key(other) is None, other
    # the launcher: the highest install runs, in any order the list has them
    old, dev = world.version(BEFORE), world.version(DEV)
    world.install(dev, DEV)
    world.install(old, BEFORE, scope="project")
    assert pick(world) == (dev, 6)
    new = world.version(RELEASE)
    world.install(new, RELEASE, scope="local")
    assert pick(world) == (new, 6)
    world.lines("good-versions", BEFORE, DEV)                                # a list that names it holds it
    assert pick(world) == (dev, 3)
    world.lines("pin", DEV)
    assert pick(world) == (dev, 1)
    # the newest the list names, when its folder is gone, is said by its whole name
    shutil.rmtree(new)
    shutil.rmtree(dev)
    rows = [(p, v, "user", None) for p, v in ((old, BEFORE), (dev, DEV))]
    assert launch.gone(rows)[0] == DEV


def test_G21_1_P341_the_pin_command_and_the_version_line_say_a_dev_version_as_it_is(world, monkeypatch):  # noqa: F811
    dev = world.version(DEV)
    world.install(dev, DEV)
    monkeypatch.setattr(cli, "__version__", DEV)
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["self-update", "--pin", DEV], stdout=out, stderr=err) == 0, err.getvalue()
    out = io.StringIO()
    assert cli.main(["version"], stdout=out, stderr=err) == 0
    line = out.getvalue().splitlines()[0]
    assert line.startswith(f"{DEV} (installed {DEV}, pinned {DEV}, ") and stablecopy.VERSION_LINE.match(line), line


@pytest.fixture
def copied(tmp_path, monkeypatch):
    """A home whose launcher copy came from one version, and a plugin folder of another."""
    w = copy_tests.world.__wrapped__(tmp_path, monkeypatch)
    home, pb, ver = w

    def go(was, now):
        there = ver.parent / now
        if not there.exists():
            shutil.copytree(ver, there)
            init = there / "pitboard" / "__init__.py"
            init.write_text(init.read_text(encoding="utf-8").replace(f'"{__version__}"', f'"{now}"'), encoding="utf-8")
        (pb / "pitboard" / "copied-from").write_text(was + "\n")
        (pb / "pitboard" / "launch.py").write_bytes(copy_tests.OLD_LAUNCH)
        said = stablecopy.refresh(str(pb), {"self_update": True}, root=str(there), claude_dir=str(home / ".claude"), version=now)
        return said, (pb / "pitboard" / "copied-from").read_text().strip()
    return go


def test_G21_1_P341_the_homes_copy_goes_from_the_release_to_dev_to_the_next_release_and_never_back(copied):
    assert copied(BEFORE, DEV) == (f"stable launcher {BEFORE} -> {DEV}, backup kept", DEV)
    assert copied(DEV, RELEASE) == (f"stable launcher {DEV} -> {RELEASE}, backup kept", RELEASE)
    assert copied(DEV, BEFORE) == (None, DEV)
    assert copied(RELEASE, DEV) == (None, RELEASE)


@GIT
@pytest.mark.skipif(os.name == "nt", reason="the release step runs on Linux: on Windows it leaves its own temp folder")
def test_G21_1_P341_the_release_step_refuses_a_tree_that_is_not_the_release_and_names_its_version(tmp_path):
    m = Made(tmp_path, GREEN, version="9.9.9-dev")
    rc, said = m.step("--push")
    assert rc == 1 and "REFUSED" in said and "'9.9.9-dev'" in said and "passed" not in said, said
    assert m.tags_at_origin() == [] and not os.listdir(tmp_path / "t")


def test_G21_1_P341_a_tags_check_refuses_a_dev_tree_and_a_dev_tag(tmp_path):
    dev = versions._tree(tmp_path, manifest="0.1.3-dev", package="0.1.3-dev",
                         changelog=("## 0.1.3 (not yet released)", "## 0.1.2 (2026-11-24)"))
    said = versions.tag_problems(dev, "v0.1.3")
    assert "plugin.json says 0.1.3-dev, the tag says 0.1.3" in said, said
    assert "pitboard/__init__.py says 0.1.3-dev, the tag says 0.1.3" in said, said
    assert versions.release_step_problems(dev, "v0.1.3-dev") == ["PITBOARD_RELEASE_TAG is 'v0.1.3-dev', which is not "
                                                                 "vMAJOR.MINOR.PATCH"]
    assert versions.LIKE_A_TAG.match("v0.1.3-dev") and not versions.TAG.fullmatch("v0.1.3-dev")     # so its shape is refused


def test_G21_1_P341_the_gate_asks_a_dev_tree_for_the_last_releases_rows(tmp_path):
    from gate_join import gate_version
    log = ("## 0.1.3 (not yet released)", "## 0.1.2 (2026-11-24)", "## 0.1.1 (2026-11-22)")
    assert gate_version(versions._tree(tmp_path, manifest="0.1.3-dev", package="0.1.3-dev", changelog=log)) == (0, 1, 2)
    shutil.rmtree(tmp_path / "tree")
    assert gate_version(versions._tree(tmp_path, manifest="0.1.3", package="0.1.3")) == (0, 1, 3)


def catalog(ref, sha, name="windstorm-pit-board"):
    return {"name": "made", "plugins": [{"name": "another", "source": "./x"},
                                        {"name": name, "source": {"source": "url", "url": "u", "ref": ref, "sha": sha}}]}


@GIT
def test_G21_1_P341_a_catalogs_entry_names_a_release_tag_and_that_tags_commit(tmp_path):
    path = os.path.join(ROOT, "tests", "catalog_pin.py")
    spec = importlib.util.spec_from_file_location("catalog_pin", path)
    pin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pin)
    m = Made(tmp_path, GREEN)
    for cmd in (["tag", "-a", "-m", "r", "v9.9.8"], ["tag", "-a", "-m", "d", "v9.9.9-dev"], ["tag", "v9.9.7"]):
        m.git(m.origin, *cmd)
    (tmp_path / "src" / "more").write_text("x")
    m.git(m.src, "add", "-A")
    m.git(m.src, "commit", "-q", "-m", "after")
    after, origin = m.git(m.src, "rev-parse", "HEAD"), "file://" + str(m.origin)
    faults = []
    for ref, sha, want in [
        ("v9.9.8", m.commit, None), ("v9.9.7", m.commit, None),                                 # with a tagger, and none
        ("v9.9.9-dev", m.commit, "the entry's ref is 'v9.9.9-dev', not a release tag vX.Y.Z"),
        ("main", m.commit, "the entry's ref is 'main', not a release tag vX.Y.Z"),
        (None, m.commit, "the entry's ref is None, not a release tag vX.Y.Z"),
        ("v9.9.8", m.commit[:12], f"the entry's sha is '{m.commit[:12]}', not a commit's 40 characters"),
        ("v9.9.8", after, f"the entry's sha is {after}; the origin's tag v9.9.8 stands on {m.commit}"),
        ("v9.9.9", m.commit, "the origin has no tag v9.9.9"),
    ]:
        f = tmp_path / "marketplace.json"
        f.write_text(json.dumps(catalog(ref, sha)))
        r = subprocess.run([sys.executable, "-I", path, str(f), "--origin", origin], env=m.env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
        said = (r.returncode, r.stdout.strip())
        right = (0, "catalog pin: the entry is pinned to a release.") if want is None else (1, f"catalog pin: REFUSED. {want}.")
        if said != right:
            faults.append(f"{ref} {sha}: {said}, not {right}")
    assert not faults, "\n".join(faults)
    gone = "file://" + str(tmp_path / "no-origin.git")
    assert "could not be read (git ended exit" in pin.entry_problems(catalog("v9.9.8", m.commit), gone)[0]
    assert pin.entry_problems(catalog("v9.9.8", m.commit, name="other")) == ["the catalog holds 0 entries named "
                                                                             "windstorm-pit-board, not one"]

"""P138 (G21.1): no release tag is pushed before the whole suite has passed with that tag at its head.

    python3 -I tests/release_step.py <the release commit, all 40 characters> [--push] [--origin URL]

The check that refuses a release tag acts only where that tag points at the checked-out commit. A branch's run
never has one, and a tag's push starts no run, so a tag could be pushed green and fail its own suite (seen at
v0.1.3). This step makes a fresh clone of the origin, checks out the commit, makes the tag vX.Y.Z there (X.Y.Z as
that commit's .claude-plugin/plugin.json says), and runs the suite in that clone as CI runs it: pytest with its
JUnit report, then tests/report_check.py. The suite runs with PITBOARD_RELEASE_TAG set to that tag, so the release
checks read the tag the step expects by name (row P100). The tag is pushed from that clone only with --push and only
where both ended exit 0; then it is read back from the origin. Without --push the run is a rehearsal and pushes
nothing. Anything else pushes nothing and ends exit 1 with a line that says why. A tag of that name already at the
origin is refused before the suite runs: a release tag is never moved or remade. The clone is removed in every case,
and the tree this file is run from is not touched. --origin names another origin than this checkout's (the tests use
it).

The step's run is CI's run in a folder of its own (P154). It makes its own temp folder, under /var/tmp where it can
write there, mode 700, with a short name; its first line names that folder, the suite gets it as TMPDIR, and it is
removed at the end. The suite's own short base sits inside it where the folder's real path leaves room for it. Where
it does not (/var/tmp can be a link to a longer path), the base is under /tmp, outside this folder, and the suite
removes it at its own end. The suite runs with every
environment value the workflow's test step sets, read from the clone's own .github/workflows/tests.yml (the step whose
run line starts pytest); two such steps that set one name differently, or a value only CI can give, refuse the run.
"""
import json
import os
import platform
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USAGE = "usage: release_step.py <the release commit, all 40 characters> [--push] [--origin URL]"
MAX_SECONDS = 3600
WORKFLOW = ".github/workflows/tests.yml"


class Refused(Exception):
    pass


def git(where, *cmd):
    r = subprocess.run(["git", "-C", where] + list(cmd), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=600, check=False)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def must(where, what, *cmd):
    rc, out, err = git(where, *cmd)
    if rc != 0:
        raise Refused(f"{what} (git ended exit {rc}: {(err or out).splitlines()[-1] if (err or out) else 'no words'})")
    return out


def run(cmd, cwd, more=None):
    """The command with its lines passed on as they come: (exit code, its last line with words). Its whole process
    group is ended after MAX_SECONDS, and when this step is interrupted. `more` is set in its environment."""
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", start_new_session=True,
                         env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **(more or {})))

    def end():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
    late = threading.Timer(MAX_SECONDS, end)
    late.start()
    last = ""
    try:
        for line in p.stdout:
            print("  | " + line.rstrip("\n"), flush=True)
            last = line.strip() or last
        return p.wait(), last
    finally:
        late.cancel()
        if p.poll() is None:
            end()
            p.wait()


def own_folder():
    """The step's own temp folder: under /var/tmp where it can write there, else the temp folder; mode 700 (mkdtemp
    makes it so), and a name of a few characters."""
    where = "/var/tmp" if os.path.isdir("/var/tmp") and os.access("/var/tmp", os.W_OK | os.X_OK) else None
    return tempfile.mkdtemp(prefix="pb", dir=where)


def _without_the_mark(call, path, _):
    """For rmtree: git makes the files of its store read-only, and Windows removes no file with that mark (elsewhere
    the folder alone decides). The mark is taken off that one entry, and it is removed once more. A link is left."""
    if os.name != "nt" or os.path.islink(path):
        return
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        call(path)
    except OSError:
        pass                                                   # as ignore_errors: what stays is looked at by the caller


def take_away(folder):
    """The step's own folder removed with all that is in it; what cannot be removed stops nothing."""
    shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": _without_the_mark})


def _value(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
        return raw[1:-1]
    return raw.split(" #", 1)[0].strip()


def workflow_env(clone):
    """{name: value} that the workflow's test step sets: the env of every step whose run line starts pytest, read
    from the clone's own tests.yml. {} when that file is not there."""
    try:
        with open(os.path.join(clone, WORKFLOW), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise Refused(f"{WORKFLOW} could not be read ({e.strerror})")
    got = {}
    for i, ln in enumerate(lines):
        m = re.match(r"^( *)- run: python -m pytest ", ln)
        if not m:
            continue
        keys, env_at, j = len(m.group(1)) + 2, None, i + 1          # the column of the step's own keys
        while j < len(lines):
            line = lines[j]
            spaces = len(line) - len(line.lstrip(" "))
            if line.strip() and not line.lstrip().startswith("#"):
                if spaces < keys:
                    break                                             # the next step, or the end of the job
                if spaces == keys:
                    env_at = spaces if line.strip() == "env:" else None
                elif env_at is not None:
                    kv = re.match(r"^ *([A-Za-z_][A-Za-z0-9_]*): *(.*)$", line)
                    if kv:
                        name, value = kv.group(1), _value(kv.group(2))
                        if "${{" in value:
                            raise Refused(f"{WORKFLOW}'s test step sets {name} to a value only CI can give ({value})")
                        if name in got and got[name] != value:
                            raise Refused(f"{WORKFLOW}'s test steps set {name} to {got[name]!r} and to {value!r}")
                        got[name] = value
            j += 1
    return got


def step(commit, origin, push, work):
    clone, report = os.path.join(work, "clone"), os.path.join(work, "report.xml")
    must(work, "the origin could not be cloned", "clone", "-q", origin, clone)
    must(clone, "the origin does not hold that commit", "checkout", "-q", "--detach", commit)
    if must(clone, "the clone's commit could not be read", "rev-parse", "HEAD") != commit:
        raise Refused("the clone is not at that commit")
    try:
        with open(os.path.join(clone, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            version = json.load(f).get("version")
    except (OSError, ValueError, AttributeError):
        version = None
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise Refused(f"that commit's .claude-plugin/plugin.json names no version X.Y.Z ({version!r}): "
                      "a version of Pit Board has three numbers, since the launchers already installed know no fourth")
    tag = "v" + version
    env = workflow_env(clone)
    if must(clone, "the origin's tags could not be read", "ls-remote", "origin", "refs/tags/" + tag):
        raise Refused(f"{tag} is already at the origin, and a release tag is never moved or remade")
    must(clone, "the tag could not be made in the clone", "tag", "-a", tag, "-m", f"Windstorm Pit Board {version}")
    print(f"release step: commit {commit}, tag {tag} made in a fresh clone, pushed nowhere; the suite runs there now",
          flush=True)
    print("release step: " + (f"the suite runs with {', '.join(f'{k}={v}' for k, v in env.items())}, as {WORKFLOW}'s "
                              "test step sets" if env else f"{WORKFLOW}'s test step sets no environment value here"),
          flush=True)
    rc, last = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=" + report, "tests/"],
                   clone, {**env, "TMPDIR": work, "PITBOARD_RELEASE_TAG": tag})
    print(f"release step: pytest ended exit {rc}; its last line: {last}", flush=True)
    rc2, _ = run([sys.executable, "-I", os.path.join("tests", "report_check.py"), report, "tests/"], clone)
    print(f"release step: report_check ended exit {rc2}", flush=True)
    if rc != 0 or rc2 != 0:
        raise Refused(f"the suite did not pass with {tag} at its head")
    if must(clone, "the tag could not be read", "rev-parse", tag + "^{commit}") != commit:
        raise Refused(f"after the suite, {tag} in the clone is not at that commit")
    if not push:
        return f"the suite passed with {tag} at its head. This run was a rehearsal (no --push). Nothing was pushed."
    must(clone, f"the push of {tag} failed", "push", "-q", "origin", f"refs/tags/{tag}:refs/tags/{tag}")
    back = dict(reversed(ln.split("\t")) for ln in must(
        clone, "the pushed tag could not be read back", "ls-remote", "origin", f"refs/tags/{tag}",
        f"refs/tags/{tag}^{{}}").splitlines() if "\t" in ln)
    obj, at = back.get(f"refs/tags/{tag}"), back.get(f"refs/tags/{tag}^{{}}")
    if obj != must(clone, "the tag could not be read", "rev-parse", tag) or at != commit:
        raise Refused(f"{tag} WAS PUSHED, and the origin reads back tag object {obj} at commit {at}, not what this "
                      "run made")
    return f"the suite passed with {tag} at its head; {tag} pushed; the origin reads back tag object {obj} at commit {at}."


def main(argv):
    push, origin, rest = False, None, []
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--push":
            push = True
        elif a == "--origin" and args:
            origin = args.pop(0)
        else:
            rest.append(a)
    if len(rest) != 1 or not re.fullmatch(r"[0-9a-f]{40}", rest[0]):
        print(USAGE)
        return 2
    if origin is None:
        rc, origin, _ = git(ROOT, "remote", "get-url", "origin")
        if rc != 0 or not origin:
            print("release step: REFUSED. This checkout names no origin. Nothing was pushed.")
            return 1
    work = own_folder()
    print(f"release step: its own temp folder {work} (mode 700, removed at its end); Python "
          f"{platform.python_version()}", flush=True)
    try:
        print("release step: " + step(rest[0], origin, push, work))
        return 0
    except Refused as e:
        pushed = "WAS PUSHED" in str(e)
        print(f"release step: REFUSED. {e}." + ("" if pushed else " Nothing was pushed."))
        return 1
    finally:
        take_away(work)
        if os.path.lexists(work):
            print(f"release step: {work} could not be removed whole")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

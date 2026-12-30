"""P86 (G10.3): Pit Board's own modules, compiled once and kept, so that a hook or the status line does not compile
them again at each call. Python's own compiled files are not used (P37): they would lie in the version folder, which is
Claude Code's, and Python runs one whose first bytes fit, whoever put it there.

Kept in Pit Board's own home, in update/generation-shown/: a folder whose names every release since 0.1.3 takes as Pit
Board's own, so that an earlier copy over this home minds nothing (P120) and uninstall takes it with the rest. One file
for each module and Python, compiled-<module>.<python>. Each begins with a keyed sum over this Python's magic number,
the module's name and path, the whole source as it is now, and the compiled code. The key, compiled-key, is 32 random
bytes made once. A file that is old, cut, changed, or put there by anything that does not hold the key does not fit:
it is never run, the source is compiled as before, and the file is written anew. Nothing here ever stops a command:
what cannot be read or written is as if it were not there.

Only the status line and the hooks keep what they compiled: a plan, a listing and `version` write nothing (P41, P114),
and run what is kept. The code names its file as <pitboard>/<module>.py, never by the version folder, which Claude Code
takes away after an update (P68).

Loaded by __init__.py only where the launcher runs as a program; before every other module, so it stays small.
"""
import marshal
import os
import sys
from importlib import _bootstrap_external as boot

FOLDER, FIRST, KEY, SUM = ("update", "generation-shown"), "compiled-", "compiled-key", 32


def _key(home, folder, keep):
    """The home's key, made on the first call that may keep; None where there is no home yet or it could not be read or
    written."""
    path = os.path.join(folder, KEY)
    for _ in range(2):
        try:
            with open(path, "rb") as f:
                key = f.read(SUM + 1)
            return key if len(key) == SUM else None
        except FileNotFoundError:
            if not keep or not os.path.isfile(os.path.join(home, "config.json")):      # set up homes only: nothing is
                return None                                                             # made in one not there yet
        for d in (os.path.dirname(folder), folder):
            if not os.path.isdir(d):
                os.mkdir(d) if os.name == "nt" else os.mkdir(d, 0o700)                                          # P329
        tmp = f"{path}.{os.getpid()}.tmp"
        _write(tmp, os.urandom(SUM))
        try:
            os.link(tmp, path)                                # the first of two at once stands; the other reads it
        except OSError:
            if not os.path.exists(path):
                _move(tmp, path)
                continue
        os.unlink(tmp)
    return None


def _write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def _move(tmp, path):
    """P288: into place, and what Windows refuses for a file held a moment tried again as leave.py tries it. leave.py
    is loaded only then: it is one of the modules this file loads (while it is the one, nothing is kept this time)."""
    try:
        os.replace(tmp, path)
    except PermissionError:
        try:
            from . import leave
            leave._move(tmp, path)
        except Exception:
            os.unlink(tmp)
            raise


def whole(source, file):
    """P417: a file of Pit Board's code ends with a line that names it: one that is empty, cut or overwritten does
    not. alarm.py is the same bytes in every Windstorm tool, so its own last line stands for it."""
    last = b"sys.exit(main(sys.argv[1:]))" if file == "alarm.py" else b"the last line of %s." % file.encode()
    return last in source


class Loader(boot.SourceFileLoader):
    folder = key = None
    keep = False

    def get_code(self, name):
        source, file = self.get_data(self.path), os.path.basename(self.path)
        if not whole(source, file):
            e = ImportError(f"pitboard/{file} is damaged")
            e.lost = [file]                                   # as a file that is not there (P396)
            raise e
        if not self.key:
            return compile(source, f"<pitboard>/{file}", "exec", dont_inherit=True)
        try:
            from _blake2 import blake2b                    # the same sum, without loading all of hashlib at each start
        except ImportError:
            from hashlib import blake2b
        kept = os.path.join(self.folder, f"{FIRST}{name.rpartition('.')[2]}.{sys.implementation.cache_tag}")
        first = blake2b(b"\0".join((boot.MAGIC_NUMBER, name.encode(), os.fsencode(self.path),
                                    b"%d" % len(source), source)), key=self.key, digest_size=SUM)
        try:
            with open(kept, "rb") as f:
                got = f.read()
            of = first.copy()
            of.update(got[SUM:])
            if len(got) > SUM and of.digest() == got[:SUM]:
                return marshal.loads(got[SUM:])
        except Exception:  # noqa: BLE001 - as if it were not there
            pass
        code = compile(source, f"<pitboard>/{file}", "exec", dont_inherit=True)
        if not self.keep:
            return code
        try:
            data = marshal.dumps(code)
            first.update(data)
            tmp = f"{kept}.{os.getpid()}.tmp"
            _write(tmp, first.digest() + data)
            _move(tmp, kept)
        except Exception:  # noqa: BLE001 - not kept, run all the same
            pass
        return code


class Finder:
    """Pit Board's modules only, from the folder the launcher picked."""
    def __init__(self, place, loader):
        self.place, self.loader = place, loader

    def find_spec(self, name, path=None, target=None):
        head, _, tail = name.rpartition(".")
        file = os.path.join(self.place, tail + ".py")
        if head != "pitboard" or not os.path.isfile(file):
            return None
        return boot.spec_from_file_location(name, file, loader=self.loader(name, file))


def on(place, home, linked, keep):
    """`linked`: the launcher's own answer to whether a path is a link (on Windows a junction too). `keep`: this call
    may write what it compiled. With no key nothing is kept, and each file is still looked at (P417)."""
    folder = os.path.join(home, *FOLDER)
    try:                                                  # P324: what a link in the home leads to is not Pit Board's
        away = any(os.path.lexists(d) and linked(d) for d in (os.path.dirname(folder), folder))
        key = None if away else _key(home, folder, keep)
    except OSError:
        key = None
    kind = type("Loader", (Loader,), {"folder": folder, "key": key, "keep": keep})
    sys.meta_path.insert(0, Finder(place, kind))
# P417: the last line of compiled.py.

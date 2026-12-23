"""P233 (G20.2): the scratch environment a test hands a child process. Kept out of conftest.py, whose reads of the
environment are held to PATH and the user base by P51's guard (the guard has no switch)."""
import os


def scratch_env(env):
    """`env` with what Windows' Python needs to start at all: SYSTEMROOT (Python 3.9 on Windows stops before its first
    line without it, "Fatal Python error: _Py_HashRandomization_Init: failed to get random numbers"; 3.13 starts), and
    with PATHEXT: without it Windows PowerShell 5.1 finds no program by its bare name (a laptop of ours, 2026-12-23), so
    a hook's line found no Python there. Every real session has both.
    On Linux and macOS `env` is returned as it is. A name the test sets itself is never replaced."""
    if os.name != "nt":
        return env
    return {**{n: os.environ[n] for n in ("SYSTEMROOT", "PATHEXT") if n in os.environ}, **env}

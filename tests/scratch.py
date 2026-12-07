"""P233 (G20.2): the scratch environment a test hands a child process. Kept out of conftest.py, whose reads of the
environment are held to PATH and the user base by P51's guard (the guard has no switch)."""
import os


def scratch_env(env):
    """`env` with what Windows' Python needs to start at all: SYSTEMROOT (Python 3.9 on Windows stops before its first
    line without it, "Fatal Python error: _Py_HashRandomization_Init: failed to get random numbers"; 3.13 starts).
    On Linux and macOS `env` is returned as it is. A name the test sets itself is never replaced."""
    if True:                                                     # MUTANT: nothing added
        return env
    return {"SYSTEMROOT": os.environ["SYSTEMROOT"], **env}

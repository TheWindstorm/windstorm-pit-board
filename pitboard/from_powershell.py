"""P303 (G6.1): Pit Board's launcher, started by bin/pitboard.ps1, with the words as they were typed in PowerShell.

Windows PowerShell 5.1 drops double quotes on the way to a native program, so the words never come as arguments: they
come as JSON in one environment variable. Only this file reads it, and takes it out before anything is started: a
variable left behind is read by no other start of Pit Board, and never runs a second time.
"""
import json
import os
import sys

NAME = "PITBOARD_POWERSHELL_WORDS"
DAMAGED = 12
LAUNCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch.py")
END = b"# P129: the last line of launch.py. The home's launcher runs this file only when it ends with this line and compiles."


def words():
    """The words, or None where the variable is not there or does not hold a list of texts."""
    try:
        got = json.loads(os.environ.pop(NAME, ""))
    except ValueError:
        return None
    return got if isinstance(got, list) and all(isinstance(w, str) for w in got) else None


def launcher():
    """launch.py's code and None, or None and what is wrong with it. P129: it runs only whole."""
    try:
        with open(LAUNCH, "rb") as f:
            s = f.read()
        if s.rstrip().endswith(END):
            return compile(s, LAUNCH, "exec"), None
    except OSError as e:
        return None, f"could not be read ({type(e).__name__})"
    except (SyntaxError, ValueError):
        pass
    return None, "is damaged"


def refusal():
    """Three lines: what happened, then a line that works before setup has run, then one for after it. PowerShell finds
    this version's launcher beside its own `pitboard`, so the first needs no home of Pit Board and names no version
    folder (P68)."""
    ends = "'\u2018\u2019\u201a\u201b"                     # P216: each of the five ends a '...' in PowerShell
    exe = "".join(c * 2 if c in ends else c for c in sys.executable)
    run = f"  $env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; & '{exe}' -I "
    return ("pitboard: the words typed in PowerShell did not arrive, so nothing was run or recorded. In Git Bash the "
            "same line works. In PowerShell, the next line plans setup, also before setup has run; once it has, the "
            "last line lists your asks:\n"
            + run + '"$(Split-Path (Split-Path (Get-Command pitboard).Path))\\pitboard\\launch.py" setup --minimal\n'
            + run + '"$env:USERPROFILE\\.pitboard\\pitboard\\launch.py" list --all-lanes\n')


def main():
    given = words()
    if given is None:
        sys.stderr.write(refusal())
        return 2
    code, why = launcher()
    if code is None:
        sys.stderr.write(f"pitboard: Pit Board's own launcher {why}, so nothing was run or recorded: {LAUNCH}\n"
                         "Start a new Claude Code session, then run the same command again. If it says this again, "
                         "install Pit Board again as its README says.\n")
        return DAMAGED
    os.environ["PITBOARD_WORDS_WHOLE"] = "1"              # P295 (c): these words are whole
    sys.argv = [LAUNCH] + given
    m = type(sys)("__main__")
    m.__file__ = LAUNCH
    sys.modules["__main__"] = m
    exec(code, m.__dict__)                                # launch.py ends the process with its own code
    return 0


if __name__ == "__main__":
    sys.exit(main())
# P417: the last line of from_powershell.py.

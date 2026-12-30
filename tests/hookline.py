"""The one shape of a command in hooks/hooks.json (plan G7.0; P238, P262, P264): one line that sh and Windows
PowerShell 5.1 each read whole. sh runs what stands between `<# "` and `#>`, PowerShell what stands after `#>;`."""
AFTER = "#>;"
NO_PYTHON = ('{"systemMessage":"Pit Board needs Python 3.9 or newer and found none that runs, so it records no ask. '
             'Next step: install Python (on Windows from python.org, with the box Add python.exe to PATH ticked), then '
             'start Claude Code again."}')

# P416: Python opens and runs launch.py from this text, not by its name: for a file it cannot open Python ends 2,
# Claude Code's blocking code. Here that and a damaged file end 1 with one line for the person, and a 2 of the
# program's own ends 1 too. No double quote (Windows PowerShell loses it), no slash (Git Bash may take it for a path),
# no percent sign (a .cmd reads it). Claude Code shows about 160 characters of the line at a start and a prompt (seen
# with 2.1.356), so the file's path stands last. P417: a launch.py that is empty or cut can run to its end and do
# nothing, so its last act leaves ENDED in the program's names, and without that nothing did the work.
RUN = "exec('''" + r"\n".join([
    "import sys", "del sys.argv[0]", "p=sys.argv[0]", "m=type(sys)('__main__')", "m.__file__=p",
    "sys.modules['__main__']=m",
    "def no(why):",
    " sys.stderr.buffer.write(('Pit Board '+why+'). Next step: '+"
    "'close any program that has it open, or '*(sys.platform=='win32')+'let your account read it, or uninstall the "
    "plugin and install it again. The file: '+p+chr(10)).encode('utf-8','replace'))",
    " sys.exit(1)",
    "try:", " with open(p,'rb') as f: c=compile(f.read(),p,'exec')",
    "except Exception as e: no('cannot read its own file ('+type(e).__name__)",
    "w='nothing in it ran'",
    "try: exec(c,m.__dict__)",
    "except SystemExit as e:", " if hasattr(m,'ENDED'): sys.exit(1 if e.code==2 else e.code)",
    "except Exception as e: w=type(e).__name__",
    "no('did not run its own file to the end ('+w)"]) + "''')"


# P396: the look before Python is for the version's folder: one that an uninstall or an update took away is silent, in a
# session that is still open (G7.0); one that is there without launch.py gets RUN's line.


def sh_part(event):
    # P353 (c): the input is read beside the line, and stopped after 3 s; the read ends 1 on a compaction alone
    none = ("exec 3<&0; { IFS= read -r L; case \"$L\" in *'\"source\"'*'\"compact\"'*) exit 1 ;; "
            "esac; exit 0; } <&3 3<&- & r=\"$!\"; "
            "{ PATH=\"$PATH:/usr/bin:/bin\"; sleep 3; kill \"$r\"; } </dev/null >/dev/null 2>&1 3<&- & "
            "k=\"$!\"; { wait \"$r\"; c=\"$?\"; kill \"$k\"; } 2>/dev/null; "
            f"[ \"$c\" -eq 1 ] || printf '%s\\n' '{NO_PYTHON}'; " if event == "session-start" else "")
    return ('export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; R="${CLAUDE_PLUGIN_ROOT}"; '
            '[ -d "$R" ] || exit 0; for P in python3 python py; do set --; '
            '[ "$P" != py ] || set -- -3; "$P" "$@" -I -c pass </dev/null >/dev/null 2>&1 && '
            f'exec "$P" "$@" -I -c "{RUN}" "$R/pitboard/launch.py" hook {event}; done; {none}exit 0')


def powershell_part(event):
    # P416: PowerShell 5.1 finds a program by its bare name only by the endings in PATHEXT. Started without it, it holds
    # ".CPL" alone (seen on a laptop, 2026-12-23), so the look is for .EXE, not for an empty name.
    # A name that is not there (python3 beside a python.org install) sends PowerShell through all its modules: 1.7 s of
    # a hook's 5 on a quiet laptop, more on a busy one (2026-12-25). From there on the line needs none, so none is
    # looked in.
    none = ("$s=''; try { $t=(New-Object IO.StreamReader ([Console]::OpenStandardInput())).ReadToEndAsync(); "
            "if ($t.Wait(3000)) { $s=$t.Result } } catch {}; "
            f"if ($s -notmatch '\"source\"\\s*:\\s*\"compact\"') {{ '{NO_PYTHON}' }}; "
            if event == "session-start" else "")
    return ("$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; $R=$env:CLAUDE_PLUGIN_ROOT; "
            "if (-not $R -or -not (Test-Path -LiteralPath \"$R\")) { exit 0 }; "
            "if ($env:PATHEXT -notmatch '\\.EXE') { $env:PATHEXT+=';.COM;.EXE;.BAT;.CMD' }; "
            "[Console]::OutputEncoding=New-Object Text.UTF8Encoding $false; "
            "$PSModuleAutoLoadingPreference='None'; "
            "foreach ($c in @(@('python3'),@('python'),@('py','-3'))) { $ok=$false; "
            "try { $null | & $c[0] $c[1..9] -I -c pass *> $null; $ok=$LASTEXITCODE -eq 0 } catch {}; "
            f"if ($ok) {{ & $c[0] $c[1..9] -I -c \"{RUN}\" \"$R/pitboard/launch.py\" hook {event}; "
            "exit $LASTEXITCODE } }; "
            f"{none}exit 0")


def line(event):
    return f'set x "\\" <# "; {sh_part(event)} {AFTER} {powershell_part(event)}'


def sh_of(command):
    """What sh runs of a line: all before the comment. A line of another shape is given back whole."""
    head, mark, _ = command.partition(" " + AFTER)
    return head.split('<# "; ', 1)[-1] if mark else command

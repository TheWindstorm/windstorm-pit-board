"""The one shape of a command in hooks/hooks.json (plan G7.0; P238, P262, P264): one line that sh and Windows
PowerShell 5.1 each read whole. sh runs what stands between `<# "` and `#>`, PowerShell what stands after `#>;`."""
AFTER = "#>;"
NO_PYTHON = ('{"systemMessage":"Pit Board needs Python 3.9 or newer and found none that runs, so it records no ask. '
             'Next step: install Python (on Windows from python.org, with the box Add python.exe to PATH ticked), then '
             'start Claude Code again."}')


def sh_part(event):
    # P353 (c): the input is read beside the line, and stopped after 3 s; the read ends 1 on a compaction alone
    none = ("exec 3<&0; { IFS= read -r L; case \"$L\" in *'\"source\"'*'\"compact\"'*) exit 1 ;; "
            "esac; exit 0; } <&3 3<&- & r=\"$!\"; "
            "{ PATH=\"$PATH:/usr/bin:/bin\"; sleep 3; kill \"$r\"; } </dev/null >/dev/null 2>&1 3<&- & "
            "k=\"$!\"; { wait \"$r\"; c=\"$?\"; kill \"$k\"; } 2>/dev/null; "
            f"[ \"$c\" -eq 1 ] || printf '%s\\n' '{NO_PYTHON}'; " if event == "session-start" else "")
    return ('export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; R="${CLAUDE_PLUGIN_ROOT}"; '
            '[ -f "$R/pitboard/launch.py" ] || exit 0; for P in python3 python py; do set --; '
            '[ "$P" != py ] || set -- -3; "$P" "$@" -I -c pass </dev/null >/dev/null 2>&1 && '
            f'exec "$P" "$@" -I "$R/pitboard/launch.py" hook {event}; done; {none}exit 0')


def powershell_part(event):
    none = ("$s=''; try { $t=(New-Object IO.StreamReader ([Console]::OpenStandardInput())).ReadToEndAsync(); "
            "if ($t.Wait(3000)) { $s=$t.Result } } catch {}; "
            f"if ($s -notmatch '\"source\"\\s*:\\s*\"compact\"') {{ '{NO_PYTHON}' }}; "
            if event == "session-start" else "")
    return ("$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; $R=$env:CLAUDE_PLUGIN_ROOT; "
            "if (-not $R -or -not (Test-Path -LiteralPath \"$R/pitboard/launch.py\")) { exit 0 }; "
            "[Console]::OutputEncoding=New-Object Text.UTF8Encoding $false; "
            "foreach ($c in @(@('python3'),@('python'),@('py','-3'))) { $ok=$false; "
            "try { $null | & $c[0] $c[1..9] -I -c pass *> $null; $ok=$LASTEXITCODE -eq 0 } catch {}; "
            f"if ($ok) {{ & $c[0] $c[1..9] -I \"$R/pitboard/launch.py\" hook {event}; exit $LASTEXITCODE }} }}; "
            f"{none}exit 0")


def line(event):
    return f'set x "\\" <# "; {sh_part(event)} {AFTER} {powershell_part(event)}'


def sh_of(command):
    """What sh runs of a line: all before the comment. A line of another shape is given back whole."""
    head, mark, _ = command.partition(" " + AFTER)
    return head.split('<# "; ', 1)[-1] if mark else command

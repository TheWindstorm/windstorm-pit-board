# Windstorm Pit Board (P300): PowerShell picks this file before bin/pitboard beside it, a file with no extension that it
# would hand to Windows to open (Windows' app picker, and the console waits on it). This file never runs Python:
# Windows PowerShell 5.1 drops an ask's double quotes on the way to a native program. It says so in one line, never
# with the words typed, and stops with a code that is not 0, so nothing is recorded and nothing is said to be.
$launch = Join-Path (Split-Path -Parent $PSScriptRoot) 'pitboard\launch.py'
[Console]::Error.WriteLine("Pit Board: ``pitboard`` does not run in PowerShell, and nothing was recorded. " +
    "In PowerShell, type in its place the line Pit Board's note at the session's start gives (Python by its full " +
    "path, then -I '" + $launch.Replace("'", "''") + "'), then the same command, an ask's words on standard input as " +
    "that note shows (never as arguments: PowerShell changes their double quotes); at a console of your own, the lines " +
    "under 'On Windows, at a terminal of your own' in Pit Board's README. In Git Bash, ``pitboard`` runs as typed.")
exit 2

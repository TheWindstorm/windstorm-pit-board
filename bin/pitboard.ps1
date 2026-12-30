# Windstorm Pit Board (P303): `pitboard` typed in PowerShell. PowerShell picks this file before bin/pitboard beside it,
# a file with no extension that it would hand to Windows to open (P300). Windows PowerShell 5.1 drops double quotes on
# the way to a native program, so the words never go as arguments: they go as JSON in one environment variable, which
# pitboard/from_powershell.py takes out before it starts Pit Board's launcher.
$start = Join-Path (Split-Path -Parent $PSScriptRoot) 'pitboard\from_powershell.py'
$words = New-Object 'System.Collections.Generic.List[string]'
$name = $null
function whole([string]$x) { $x }     # a number typed bare (007, 1e3, 5d) comes back as it was typed only this way
for ($i = 0; $i -lt $args.Count; $i++) {
    $a = $args[$i]
    # -name:value comes as two words, the first of them marked by PowerShell: put together again as it was typed
    if ($null -ne $name) { $words.Add($name + (whole $args[$i])); $name = $null; continue }
    $text = if ($a -is [array]) { $a -join ',' } else { whole $args[$i] }
    if ($a -is [string] -and $text.EndsWith(':') -and $a.PSObject.Properties['<CommandParameterName>']) { $name = $text; continue }
    $words.Add($text)
}
if ($null -ne $name) { $words.Add($name) }
$json = ConvertTo-Json -Compress -InputObject ([string[]]$words.ToArray())
if ($words.Count -eq 0) { $json = '[]' }
if ($json.Length -gt 32000) {
    [Console]::Error.WriteLine('Pit Board: these words are longer than Windows hands from PowerShell to a program, so nothing was ' +
        'recorded. Make them shorter, or put them in a file and give the file: pitboard add --words FILE')
    exit 2
}
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = '0'
$python = $null
foreach ($c in @(@('python3'), @('python'), @('py', '-3'))) {
    $exe = (Get-Command $c[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Path
    if (-not $exe) { continue }
    try { $null | & $exe $c[1..9] -I -c pass *> $null; if ($LASTEXITCODE -eq 0) { $python = $exe; $more = $c[1..9]; break } } catch { }
}
if (-not $python) {
    [Console]::Error.WriteLine('Pit Board needs Python 3.9 or newer and found none that runs, so nothing was recorded. Install Python ' +
        'from python.org, with the box Add python.exe to PATH ticked, then open a new window and run the same command again.')
    exit 10
}
$before = $null
try { $before = [Console]::OutputEncoding; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }
$code = 1
try {
    $env:PITBOARD_POWERSHELL_WORDS = $json
    if ($MyInvocation.ExpectingInput) { $input | & $python $more -I $start } else { & $python $more -I $start }
    $code = $LASTEXITCODE
} finally {
    Remove-Item Env:PITBOARD_POWERSHELL_WORDS -ErrorAction SilentlyContinue
    if ($before) { try { [Console]::OutputEncoding = $before } catch { } }
}
exit $code

param(
    [ValidateSet("probe", "test", "init", "auto", "midday", "close", "patrol")]
    [string]$Action = "probe",
    [switch]$ForceTradingDay,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$RootDir = Split-Path -Parent $PSScriptRoot

$Py = $null
if (Get-Command python -ErrorAction SilentlyContinue) {
    $ver = & python --version 2>&1
    if ($ver -match "Python 3") { $Py = "python" }
}
if (-not $Py) {
    $Py = (Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe" -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
}
if (-not $Py) {
    Write-Error "未找到 Python 3，请先安装 Python 3.12。"
    exit 1
}

Push-Location $RootDir
try {
    switch ($Action) {
        "probe" {
            & $Py "engine/probe_quotes.py"
        }
        "test" {
            & $Py -m unittest discover -s tests -v
        }
        default {
            $argsList = @("engine/run_trading_cycle.py", "--mode", $Action)
            if ($ForceTradingDay) { $argsList += "--force-trading-day" }
            if ($DryRun) { $argsList += "--dry-run" }
            & $Py @argsList
        }
    }
} finally {
    Pop-Location
}

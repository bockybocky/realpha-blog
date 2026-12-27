# XiaozhiPriorityKeeper.ps1
# Keep the xiaozhi app.py and the shim (hermes_shim.py) at AboveNormal priority.
#
# Why: on this box both were found running at BelowNormal, so when the CPU got busy
# (installer / local model) ASR fell from 0.3 s to 56-172 s. Windows Task Scheduler,
# the launcher and a background "optimiser" can all leave them demoted, so this task
# re-applies the floor once a minute. It only ever RAISES priority, never lowers it,
# never uses RealTime, and only touches those two exact command lines under XIAODI_HOME
# (default: the repo folder one level up) or the uv-managed CPython they run on.
$ErrorActionPreference = 'SilentlyContinue'
if (-not $env:XIAODI_HOME) { $env:XIAODI_HOME = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path }
$home_ = $env:XIAODI_HOME
$log = Join-Path $home_ 'xiaozhi_priority_keeper.log'

function Say($m) {
    Add-Content -Path $log -Value ("[" + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + "] " + $m) -Encoding UTF8
}

# AboveNormal == 0x8000. Anything at AboveNormal or higher already satisfies us.
$alreadyOk = @('AboveNormal', 'High', 'RealTime')

$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object {
    $_.CommandLine -and
    ($_.CommandLine -match '(?i)(app\.py|hermes_shim\.py)"?\s*$') -and
    ($_.ExecutablePath -like ($home_ + '\*') -or $_.ExecutablePath -like '*\uvpython\*')
}

foreach ($p in $procs) {
    $proc = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
    if (-not $proc) { continue }
    $cur = $proc.PriorityClass
    if ($alreadyOk -contains $cur) { continue }
    try {
        $proc.PriorityClass = 'AboveNormal'
        Say ("raised pid=" + $p.ProcessId + " " + $proc.ProcessName + " from " + $cur + " to " + (Get-Process -Id $p.ProcessId).PriorityClass + " :: " + $p.CommandLine)
    } catch {
        Say ("FAILED pid=" + $p.ProcessId + " " + $cur + " err=" + $_.Exception.Message)
    }
}

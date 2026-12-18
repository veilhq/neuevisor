# Creates Neuevisor.lnk next to this script, running the app on its pinned venv,
# and stamps the AppUserModelID so a pinned taskbar icon groups with the window.
# Creates the venv from requirements.lock first when this machine does not have one.
$ErrorActionPreference = 'Stop'
$venv = "$env:LOCALAPPDATA\Neuevisor\venv"
$pythonw = "$venv\Scripts\pythonw.exe"
$venvPython = "$venv\Scripts\python.exe"

if (-not (Test-Path $pythonw)) {
    Write-Host "No Neuevisor venv at $venv - creating it from requirements.lock."
    $base = $null
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.11 -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { $base = @('py', '-3.11') }
    }
    if (-not $base -and (Get-Command python -ErrorAction SilentlyContinue)) {
        $ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
        if ($ver -eq '3.11') { $base = @('python') } else { Write-Host "python on PATH is $ver; Neuevisor pins 3.11." }
    }
    if (-not $base) { throw "Python 3.11 not found. Install it (winget install Python.Python.3.11) and rerun." }

    $exe = $base[0]; $baseArgs = @($base | Select-Object -Skip 1)
    & $exe @baseArgs -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Creating the venv at $venv failed." }
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r "$PSScriptRoot\requirements.lock"
    if ($LASTEXITCODE -ne 0) { throw "Installing requirements.lock failed; the venv is at $venv." }
}

$ws = New-Object -ComObject WScript.Shell
$lnk = "$PSScriptRoot\Neuevisor.lnk"
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $pythonw
$sc.Arguments = "`"$PSScriptRoot\neuevisor.py`""
$sc.WorkingDirectory = $PSScriptRoot
$sc.IconLocation = "$PSScriptRoot\assets\brand\neuevisor-box.ico,0"
$sc.Save()
[System.Runtime.InteropServices.Marshal]::ReleaseComObject($sc) | Out-Null
[System.Runtime.InteropServices.Marshal]::ReleaseComObject($ws) | Out-Null
[GC]::Collect(); [GC]::WaitForPendingFinalizers()
Start-Sleep -Milliseconds 300
Write-Host "Shortcut created at: $lnk"

# WScript.Shell cannot set System.AppUserModel.ID; pywin32's propsys can. It must
# match APP_USER_MODEL_ID in config.py.
$py = @"
from win32com.propsys import propsys, pscon
from win32com.shell import shellcon
store = propsys.SHGetPropertyStoreFromParsingName(r'$lnk', None, shellcon.GPS_READWRITE, propsys.IID_IPropertyStore)
store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType('Hyper.Neuevisor'))
store.Commit()
print('AppUserModelID set: Hyper.Neuevisor')
"@
$py | & $venvPython -
if ($LASTEXITCODE -ne 0) {
    Write-Host "Note: could not set AppUserModelID - the process-level ID still applies at runtime."
}

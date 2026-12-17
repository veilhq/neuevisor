# Creates Neuevisor.lnk next to this script, running the app on its pinned venv,
# and stamps the AppUserModelID so a pinned taskbar icon groups with the window.
$pythonw = "$env:LOCALAPPDATA\Neuevisor\venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) { throw "Neuevisor venv not found at $pythonw" }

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
try {
    $py | python -
} catch {
    Write-Host "Note: could not set AppUserModelID (pywin32 missing?) - the process-level ID still applies at runtime."
}

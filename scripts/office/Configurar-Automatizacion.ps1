param([string]$Root='C:\AppAllin',[Parameter(Mandatory=$true)][string]$BridgeConfig,[string]$Operator=[Security.Principal.WindowsIdentity]::GetCurrent().Name)
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
Assert-Administrator
if ((Get-TimeZone).Id -ne 'SA Pacific Standard Time') { throw 'Para respaldo 20:00 Lima, configura el huso horario de la oficina antes de registrar tareas. No se cambio el reloj.' }
foreach ($entry in @(@{Name='AppAllin-Capturas';Script='bridge_entry.py'},@{Name='AppAllin-Respaldo';Script='task_entry.py'})) {
    $existing=Get-ScheduledTask -TaskName $entry.Name -ErrorAction SilentlyContinue
    if ($existing) {
        foreach ($previousAction in $existing.Actions) {
            if ($previousAction.Execute -ne (Join-Path $Root 'runtime\python\pythonw.exe') -or $previousAction.Arguments.IndexOf((Join-Path $Root "tools\$($entry.Script)"),[StringComparison]::OrdinalIgnoreCase) -lt 0) { throw 'Existe una tarea con ese nombre ajena a esta instalacion. No se modifico.' }
        }
    }
}
$config=Get-Content -LiteralPath $BridgeConfig -Raw | ConvertFrom-Json
if ([IO.Path]::GetFullPath($config.shared_root) -ne (Join-Path $Root 'shared\bridge')) { throw 'shared_root debe apuntar a shared\bridge.' }
foreach ($path in @($config.automation_root,$config.kilometraje.file,$config.kilometraje.workbook,$config.salidas.file,$config.salidas.control_db)) {
    if (-not (Test-Path -LiteralPath $path)) { throw 'Falta una ruta de las automatizaciones. Revisar configuracion.' }
}
Copy-Item -LiteralPath $BridgeConfig -Destination (Join-Path $Root 'shared\bridge\config.json')
Invoke-Checked 'icacls.exe' @((Join-Path $Root 'shared'),'/grant',"${Operator}:RX")
Invoke-Checked 'icacls.exe' @((Join-Path $Root 'shared\bridge'),'/grant',"${Operator}:(OI)(CI)M")
$action=New-ScheduledTaskAction -Execute (Join-Path $Root 'runtime\python\pythonw.exe') -Argument "`"$Root\tools\bridge_entry.py`" --root `"$Root`""
$repeat=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$logon=New-ScheduledTaskTrigger -AtLogOn -User $Operator
$principal=New-ScheduledTaskPrincipal -UserId $Operator -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 4)
Register-ScheduledTask -TaskName 'AppAllin-Capturas' -Action $action -Trigger @($repeat,$logon) -Principal $principal -Settings $settings -Force | Out-Null
$backupAction=New-ScheduledTaskAction -Execute (Join-Path $Root 'runtime\python\pythonw.exe') -Argument "`"$Root\tools\task_entry.py`" --root `"$Root`""
$backupTrigger=New-ScheduledTaskTrigger -Daily -At '20:00'
$backupSettings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 6)
Register-ScheduledTask -TaskName 'AppAllin-Respaldo' -Action $backupAction -Trigger $backupTrigger -User 'SYSTEM' -RunLevel Highest -Settings $backupSettings -Force | Out-Null
Write-Host 'Tareas registradas. El puente usa sesion interactiva; respaldo no necesita sesion abierta.'

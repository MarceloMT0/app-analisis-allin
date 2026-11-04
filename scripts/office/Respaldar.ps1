param([string]$Root='C:\AppAllin',[ValidateSet('daily','preupdate')][string]$Reason='daily')
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
$release=Get-Release $Root
Set-ReleaseEnvironment $Root $release
Invoke-Checked (Join-Path $release 'venv\Scripts\python.exe') @((Join-Path $PSScriptRoot 'office_data.py'),'backup','--pg-bin',(Join-Path $Root 'runtime\pgsql\bin'),'--root',$Root,'--reason',$Reason)

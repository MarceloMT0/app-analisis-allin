param([ValidateSet('list','create','reset','disable','enable')][string]$Command='list',[string]$Username,[ValidateSet('viewer','admin')][string]$Role='viewer',[string]$Root='C:\AppAllin')
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
Assert-Administrator
$release=Get-Release $Root
Set-ReleaseEnvironment $Root $release
$arguments=@('-m','allin_api.accounts',$Command)
if ($Username) { $arguments+=@($Username,'--role',$Role) }
Invoke-Checked (Join-Path $release 'venv\Scripts\python.exe') $arguments

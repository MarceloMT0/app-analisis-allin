Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'Common\VisualCommon.ps1')
. (Join-Path $PSScriptRoot 'Profiles\ProfileLayouts.ps1')

Export-ModuleMember -Function @(
    'Invoke-AllinVisualUpdate',
    'Apply-AllinVisualLayer',
    'Test-AllinVisualWorkbook'
)

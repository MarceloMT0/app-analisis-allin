param(
    [ValidateSet('TODOS', 'FICHA', 'ANALISIS', 'PREVENTIVOS', 'PROYECCION')]
    [string]$Perfil = 'TODOS'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$modulePath = Join-Path $projectRoot 'Sistema_Allin\Scripts\Allin.Visual\Allin.Visual.psd1'

try {
    if (-not (Test-Path -LiteralPath $modulePath)) { throw "No existe el modulo visual: $modulePath" }
    Import-Module $modulePath -Force -DisableNameChecking
    Write-Host ("[" + (Get-Date -Format 'HH:mm:ss') + "] Actualizacion visual " + $Perfil)
    Write-Host 'No se leeran bases ni se ejecutara el generador Python.'
    $result = Invoke-AllinVisualUpdate -Profile $Perfil -ProjectRoot $projectRoot
    Write-Host ''
    Write-Host ("OK. Actualizacion visual terminada en " + $result.Seconds + " s")
    Write-Host ("Perfiles: " + ($result.Profiles -join ', '))
    Write-Host ("Respaldo: " + $result.Backup)
    Write-Host ("Log: " + $result.Log)
    exit 0
} catch {
    Write-Host ''
    Write-Host 'ERROR en la actualizacion visual:'
    Write-Host $_.Exception.Message
    Write-Host $_.InvocationInfo.PositionMessage
    exit 1
}

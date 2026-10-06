$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$modulePath = Join-Path $projectRoot 'Sistema_Allin\Scripts\Allin.Visual\Allin.Visual.psd1'
$registryPath = Join-Path $projectRoot 'Sistema_Allin\Scripts\Allin.Visual\Profiles.psd1'

Describe 'Allin.Visual' {
    It 'tiene un manifiesto valido para Windows PowerShell 5.1' {
        $manifest = Test-ModuleManifest -Path $modulePath
        $manifest.PowerShellVersion.ToString() | Should Be '5.1'
        $manifest.ExportedFunctions.Keys.Count | Should Be 3
    }

    It 'declara los cuatro perfiles sin rutas duplicadas' {
        $profiles = Import-PowerShellDataFile -LiteralPath $registryPath
        @($profiles.Keys | Sort-Object) -join ',' | Should Be 'ANALISIS,FICHA,PREVENTIVOS,PROYECCION'
        @($profiles.Values.FileName | Select-Object -Unique).Count | Should Be 4
    }

    It 'mantiene separados los modulos VBA visuales del funcional' {
        $profiles = Import-PowerShellDataFile -LiteralPath $registryPath
        foreach ($profile in $profiles.Values) {
            ($profile.VisualModules -contains 'modAllinV5Final_latest.bas') | Should Be $false
            foreach ($module in $profile.VisualModules) {
                Test-Path (Join-Path $projectRoot ('Sistema_Allin\Scripts\VBA_Visual\' + $module)) | Should Be $true
            }
        }
    }

    It 'expone solo la interfaz publica acordada' {
        Import-Module $modulePath -Force -DisableNameChecking
        $commands = @(Get-Command -Module Allin.Visual | Select-Object -ExpandProperty Name | Sort-Object)
        $commands -join ',' | Should Be 'Apply-AllinVisualLayer,Invoke-AllinVisualUpdate,Test-AllinVisualWorkbook'
    }
}

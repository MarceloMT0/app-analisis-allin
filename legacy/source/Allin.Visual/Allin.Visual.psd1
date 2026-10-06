@{
    RootModule = 'Allin.Visual.psm1'
    ModuleVersion = '1.0.0'
    GUID = '989e08e0-61e1-4b28-b433-1882e0d47a85'
    Author = 'Allingroup'
    CompanyName = 'Allingroup'
    Copyright = '(c) Allingroup'
    Description = 'Capa visual modular y publicacion segura de los cuatro libros Allin.'
    PowerShellVersion = '5.1'
    FunctionsToExport = @(
        'Invoke-AllinVisualUpdate',
        'Apply-AllinVisualLayer',
        'Test-AllinVisualWorkbook'
    )
    CmdletsToExport = @()
    VariablesToExport = @()
    AliasesToExport = @()
    FileList = @(
        'Allin.Visual.psm1',
        'Profiles.psd1',
        'Common\VisualCommon.ps1',
        'Profiles\ProfileLayouts.ps1'
    )
    PrivateData = @{
        PSData = @{
            Tags = @('Excel', 'Allin', 'Visual', 'XLSM')
            ProjectUri = 'local://allingroup/ficha-repuestos'
        }
    }
}

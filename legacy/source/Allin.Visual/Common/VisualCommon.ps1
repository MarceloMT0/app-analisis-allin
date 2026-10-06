$script:AllinVisualModuleRoot = Split-Path -Parent $PSScriptRoot
$script:AllinVisualRegistryPath = Join-Path $script:AllinVisualModuleRoot 'Profiles.psd1'
$script:AllinVisualProfiles = $null

function Get-AllinVisualProjectRoot {
    return Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $script:AllinVisualModuleRoot))
}

function Get-AllinVisualProfiles {
    if ($null -eq $script:AllinVisualProfiles) {
        $script:AllinVisualProfiles = Import-PowerShellDataFile -LiteralPath $script:AllinVisualRegistryPath
    }
    return $script:AllinVisualProfiles
}

function Get-AllinVisualProfile([string]$Profile) {
    $profiles = Get-AllinVisualProfiles
    $key = $Profile.ToUpperInvariant()
    if (-not $profiles.ContainsKey($key)) { throw "Perfil visual no reconocido: $Profile" }
    return $profiles[$key]
}

function Get-AllinOleColor([string]$Hex) {
    $value = $Hex.TrimStart('#')
    return [Convert]::ToInt32($value.Substring(4, 2) + $value.Substring(2, 2) + $value.Substring(0, 2), 16)
}

if (-not ('AllinVisualExcelNative' -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class AllinVisualExcelNative {
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
}
"@
}

function Get-AllinExcelProcessId($Excel) {
    if ($null -eq $Excel) { return 0 }
    try {
        [uint32]$processId = 0
        [void][AllinVisualExcelNative]::GetWindowThreadProcessId([IntPtr]$Excel.Hwnd, [ref]$processId)
        return [int]$processId
    } catch { return 0 }
}

function Stop-AllinOwnExcelProcess([int]$ProcessId) {
    if ($ProcessId -le 0) { return }
    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($null -ne $process) { Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue }
}

function Write-AllinVisualLog([string]$LogPath, [string]$Profile, [string]$Step, [string]$Status, [double]$Seconds, [string]$Detail) {
    $line = '{0}`t{1}`t{2}`t{3}`t{4}`t{5}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Profile, $Step, $Status, ([Math]::Round($Seconds, 3)), $Detail
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}

function Assert-AllinTargetAvailable([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { throw "No existe el archivo: $Path" }
    $stream = $null
    try {
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    } catch {
        throw "El archivo esta abierto o bloqueado: $Path"
    } finally {
        if ($null -ne $stream) { $stream.Dispose() }
    }
}

function Get-AllinTextHash([string]$Text) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
        return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '')
    } finally { $sha.Dispose() }
}

function Get-AllinVbaModuleHash($Workbook, [string]$ModuleName) {
    try {
        $component = $Workbook.VBProject.VBComponents.Item($ModuleName)
        $code = $component.CodeModule
        $text = if ($code.CountOfLines -gt 0) { [string]$code.Lines(1, $code.CountOfLines) } else { '' }
        # El editor de VBA normaliza el uso de mayusculas/minusculas de
        # identificadores a nivel de proyecto al importar otro modulo. Esa
        # normalizacion no cambia la logica; el control debe detectar cambios
        # sustantivos y no falsos positivos de capitalizacion.
        return Get-AllinTextHash $text.ToUpperInvariant()
    } catch { return '' }
}

function Import-AllinVisualModules($Workbook, [hashtable]$Config, [string]$ProjectRoot) {
    $sourceDir = Join-Path $ProjectRoot 'Sistema_Allin\Scripts\VBA_Visual'
    foreach ($fileName in $Config.VisualModules) {
        $path = Join-Path $sourceDir ([string]$fileName)
        if (-not (Test-Path -LiteralPath $path)) { throw "No existe el modulo VBA visual: $path" }
        $moduleName = [System.IO.Path]::GetFileNameWithoutExtension($path)
        try {
            $old = $Workbook.VBProject.VBComponents.Item($moduleName)
            $Workbook.VBProject.VBComponents.Remove($old)
        } catch {}
        [void]$Workbook.VBProject.VBComponents.Import($path)
        if (-not (Get-AllinVbaModuleHash $Workbook $moduleName)) { throw "No se pudo importar el modulo visual $moduleName" }
    }
}

function Set-AllinVisualProperty($Workbook, [string]$Value) {
    $name = 'AllinVisualLayoutVersion'
    try {
        $property = $Workbook.CustomDocumentProperties.Item($name)
        if ($null -eq $property) { throw 'Propiedad no disponible por COM' }
        $property.Value = $Value
        return
    } catch {
        try {
            $properties = $Workbook.CustomDocumentProperties
            [void]$properties.GetType().InvokeMember('Add', [System.Reflection.BindingFlags]::InvokeMethod, $null, $properties, @($name, $false, 4, $Value))
            return
        } catch {
            # Algunas versiones de Office no exponen DocumentProperties de
            # forma estable por COM. Un nombre oculto conserva la misma marca
            # interna sin tocar celdas, formulas ni datos del libro.
            $definedName = '_AllinVisualLayoutVersion'
            try { $Workbook.Names.Item($definedName).Delete() } catch {}
            [void]$Workbook.Names.Add($definedName, ('="' + $Value.Replace('"', '""') + '"'), $false)
        }
    }
}

function Set-AllinNamedStyle($Workbook, [string]$Name, [string]$Fill, [string]$FontColor, [double]$FontSize, [bool]$Bold, [string]$BorderColor) {
    $style = $null
    try { $style = $Workbook.Styles.Item($Name) } catch { $style = $Workbook.Styles.Add($Name) }
    $style.IncludeNumber = $false
    $style.IncludeProtection = $false
    $style.IncludeFont = $true
    $style.IncludeAlignment = $true
    $style.IncludeBorder = $true
    $style.IncludePatterns = $true
    $style.Font.Name = 'Aptos'
    $style.Font.Size = $FontSize
    $style.Font.Bold = $Bold
    $style.Font.Color = Get-AllinOleColor $FontColor
    $style.Interior.Color = Get-AllinOleColor $Fill
    $style.HorizontalAlignment = -4108
    $style.VerticalAlignment = -4108
    $style.Borders.LineStyle = 1
    $style.Borders.Color = Get-AllinOleColor $BorderColor
}

function Ensure-AllinNamedStyles($Workbook) {
    Set-AllinNamedStyle $Workbook 'AllinCanvas' '#F8F9F5' '#232C2B' 9 $false '#F8F9F5'
    Set-AllinNamedStyle $Workbook 'AllinPanel' '#FFFFFF' '#232C2B' 9 $false '#D9DEDA'
    Set-AllinNamedStyle $Workbook 'AllinInput' '#FFFFFF' '#232C2B' 9 $true '#C6D0CF'
    Set-AllinNamedStyle $Workbook 'AllinKpi' '#FFFFFF' '#232C2B' 11 $true '#D9DEDA'
    Set-AllinNamedStyle $Workbook 'AllinSectionTitle' '#FFFFFF' '#B42D1C' 11 $true '#D9DEDA'
    Set-AllinNamedStyle $Workbook 'AllinTableHeader' '#C55427' '#FFFFFF' 9 $true '#C55427'
}

function Set-AllinProfileVisibility($Workbook, [hashtable]$Config) {
    foreach ($sheet in $Workbook.Worksheets) {
        if ($Config.VisibleSheets -contains [string]$sheet.Name) { $sheet.Visible = -1 } else { $sheet.Visible = 0 }
    }
}

function Invoke-AllinWorkbookMacro($Excel, $Workbook, [string]$MacroName) {
    try {
        [void]$Excel.Run("'" + $Workbook.Name + "'!" + $MacroName)
    } catch {
        throw "Fallo la macro local $MacroName en $($Workbook.Name): $($_.Exception.Message)"
    }
}

function Set-AllinWorkbookUiValue($Workbook, [string]$Name, [string]$Sheet, [string]$FallbackAddress, $Value) {
    try {
        $Workbook.Names.Item($Name).RefersToRange.Value2 = $Value
    } catch {
        $Workbook.Worksheets.Item($Sheet).Range($FallbackAddress).Value2 = $Value
    }
}

function Get-AllinFirstListValue($Workbook, [string]$Name) {
    try {
        $range = $Workbook.Names.Item($Name).RefersToRange
        foreach ($cell in $range.Cells) {
            $value = [string]$cell.Value2
            if ($value.Trim()) { return $value.Trim() }
        }
    } catch {}
    return ''
}

function Reset-AllinUiDefaults($Excel, $Workbook, [hashtable]$Config, [string]$Profile) {
    foreach ($macro in $Config.ResetMacros) {
        Invoke-AllinWorkbookMacro $Excel $Workbook ([string]$macro)
    }
    if ($Profile -eq 'ANALISIS') {
        # Limpiar el selector de componente deja la vista sin series. Para un
        # estado inicial util y determinista se usa la primera opcion vigente
        # del catalogo ya almacenado en el propio libro.
        $component = Get-AllinFirstListValue $Workbook 'lstACComponentes'
        if (-not $component) { $component = 'ALTERNADOR' }
        Set-AllinWorkbookUiValue $Workbook 'uiACComponente' 'Analisis Componentes' 'A5' $component
        Set-AllinWorkbookUiValue $Workbook 'uiACCondicion' 'Analisis Componentes' 'E5' 'TODOS'
        Set-AllinWorkbookUiValue $Workbook 'uiACPadron' 'Analisis Componentes' 'I5' ''
        Set-AllinWorkbookUiValue $Workbook 'uiACFamilia' 'Analisis Componentes' 'M5' ''
        Set-AllinWorkbookUiValue $Workbook 'uiACFechaInicio' 'Analisis Componentes' 'Q5' ''
        Set-AllinWorkbookUiValue $Workbook 'uiACFechaFin' 'Analisis Componentes' 'U5' ''
        Invoke-AllinWorkbookMacro $Excel $Workbook 'AllinComponentes_ActualizarTodo'
    }
}

function Apply-AllinVisualLayer {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]$Workbook,
        [Parameter(Mandatory = $true)]$Excel,
        [Parameter(Mandatory = $true)][ValidateSet('FICHA', 'ANALISIS', 'PREVENTIVOS', 'PROYECCION')][string]$Profile,
        [switch]$ResetDefaults,
        [switch]$SkipVisualMacro,
        [switch]$InstallVba,
        [switch]$SkipVisibility,
        [switch]$SkipActiveSheet
    )
    $config = Get-AllinVisualProfile $Profile
    $stage = 'inicio'
    try {
        $stage = 'importacion VBA visual'
        if ($InstallVba) { Import-AllinVisualModules $Workbook $config (Get-AllinVisualProjectRoot) }
        $stage = 'estilos nombrados'
        Ensure-AllinNamedStyles $Workbook
        $stage = 'filtros iniciales y refresco local'
        if ($ResetDefaults) { Reset-AllinUiDefaults $Excel $Workbook $config $Profile }
        $stage = 'presentacion PowerShell'
        Apply-AllinProfilePresentation $Workbook $Profile
        $stage = 'presentacion VBA'
        if (-not $SkipVisualMacro) { Invoke-AllinWorkbookMacro $Excel $Workbook ([string]$config.VisualMacro) }
        $stage = 'visibilidad de hojas'
        if (-not $SkipVisibility) { Set-AllinProfileVisibility $Workbook $config }
        $stage = 'hoja inicial'
        if (-not $SkipActiveSheet) { $Workbook.Worksheets.Item([string]$config.ActiveSheet).Activate() | Out-Null }
        $stage = 'version de diseno'
        Set-AllinVisualProperty $Workbook ([string]$config.LayoutVersion)
    } catch {
        throw "Fallo la capa visual $Profile en '$stage': $($_.Exception.Message)"
    }
}

function Test-AllinVisualWorkbook {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][ValidateSet('FICHA', 'ANALISIS', 'PREVENTIVOS', 'PROYECCION')][string]$Profile
    )
    if (-not (Test-Path -LiteralPath $Path)) { throw "No existe el XLSM a validar: $Path" }
    if ((Get-Item -LiteralPath $Path).Length -lt 1024) { throw "El XLSM esta vacio: $Path" }
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $config = Get-AllinVisualProfile $Profile
    $archive = [System.IO.Compression.ZipFile]::OpenRead($Path)
    try {
        $names = @($archive.Entries | ForEach-Object { $_.FullName })
        if ($names -notcontains 'xl/vbaProject.bin') { throw "El archivo no contiene proyecto VBA: $Path" }
        if ($names -notcontains 'xl/workbook.xml') { throw "El archivo no contiene workbook.xml: $Path" }
        $entry = $archive.GetEntry('xl/workbook.xml')
        $reader = New-Object System.IO.StreamReader($entry.Open())
        try { [xml]$xml = $reader.ReadToEnd() } finally { $reader.Dispose() }
        $sheetNames = @($xml.workbook.sheets.sheet | ForEach-Object { [string]$_.name })
        foreach ($required in $config.RequiredSheets) {
            if ($sheetNames -notcontains [string]$required) { throw "Falta la hoja requerida $required en $Path" }
        }
        $tableCount = @($names | Where-Object { $_ -like 'xl/tables/table*.xml' }).Count
        $chartCount = @($names | Where-Object { $_ -like 'xl/charts/chart*.xml' }).Count
        if ($tableCount -lt [int]$config.MinimumTables) { throw "Cantidad inesperada de tablas en ${Path}: $tableCount" }
        if ($chartCount -lt [int]$config.MinimumCharts) { throw "Cantidad inesperada de graficos en ${Path}: $chartCount" }
    } finally { $archive.Dispose() }
    return $true
}

function Invoke-AllinManifestTool([string]$ProjectRoot, [string]$Action, [string]$InputPath, [string]$Profile, [string]$OutputPath, [string]$BaselinePath) {
    $scriptPath = Join-Path $ProjectRoot 'Sistema_Allin\Scripts\validar_visual_xlsm.py'
    if (-not (Test-Path -LiteralPath $scriptPath)) { throw "No existe el validador visual: $scriptPath" }
    if ($Action -eq 'snapshot') {
        & python $scriptPath snapshot --input $InputPath --profile $Profile --output $OutputPath
    } else {
        & python $scriptPath compare --before $BaselinePath --after $OutputPath --profile $Profile
    }
    if ($LASTEXITCODE -ne 0) { throw "Fallo el validador OOXML ($Action) para $Profile" }
}

function Invoke-AllinVisualUpdate {
    [CmdletBinding()]
    param(
        [ValidateSet('TODOS', 'FICHA', 'ANALISIS', 'PREVENTIVOS', 'PROYECCION')][string]$Profile = 'TODOS',
        [string]$ProjectRoot = '',
        [string]$TargetRoot = ''
    )
    if (-not $ProjectRoot) { $ProjectRoot = Get-AllinVisualProjectRoot }
    $ProjectRoot = [System.IO.Path]::GetFullPath($ProjectRoot)
    if (-not $TargetRoot) { $TargetRoot = $ProjectRoot }
    $TargetRoot = [System.IO.Path]::GetFullPath($TargetRoot)
    $profiles = if ($Profile -eq 'TODOS') { @('FICHA', 'ANALISIS', 'PREVENTIVOS', 'PROYECCION') } else { @($Profile) }
    $runId = Get-Date -Format 'yyyyMMdd_HHmmss'
    $systemRoot = Join-Path $TargetRoot 'Sistema_Allin'
    $tempRoot = Join-Path $TargetRoot ("_visual_tmp\" + $runId)
    $backupRoot = Join-Path $systemRoot ("Respaldos\VISUAL_" + $runId)
    $logPath = Join-Path $systemRoot 'Logs\actualizacion_visual_allin.log'
    New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null
    New-Item -ItemType Directory -Path (Split-Path -Parent $logPath) -Force | Out-Null

    $items = @()
    foreach ($name in $profiles) {
        $config = Get-AllinVisualProfile $name
        $target = Join-Path $TargetRoot ([string]$config.FileName)
        Assert-AllinTargetAvailable $target
        $temp = Join-Path $tempRoot ([string]$config.FileName)
        Copy-Item -LiteralPath $target -Destination $temp -Force
        $beforeManifest = Join-Path $tempRoot ($name + '_before.json')
        $afterManifest = Join-Path $tempRoot ($name + '_after.json')
        Invoke-AllinManifestTool $ProjectRoot 'snapshot' $target $name $beforeManifest ''
        $items += [pscustomobject]@{ Profile = $name; Config = $config; Target = $target; Temp = $temp; Before = $beforeManifest; After = $afterManifest }
    }

    $excel = $null
    $workbook = $null
    $processId = 0
    $runTimer = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $excel = New-Object -ComObject Excel.Application
        $processId = Get-AllinExcelProcessId $excel
        $excel.Visible = $false
        $excel.DisplayAlerts = $false
        $excel.EnableEvents = $false
        $excel.ScreenUpdating = $false
        $excel.DisplayStatusBar = $false
        $excel.AutomationSecurity = 1
        try { $excel.Calculation = -4135 } catch {}
        try { $excel.CalculateBeforeSave = $false } catch {}

        foreach ($item in $items) {
            $timer = [System.Diagnostics.Stopwatch]::StartNew()
            $workbook = $excel.Workbooks.Open([string]$item.Temp, 0, $false)
            $coreBefore = Get-AllinVbaModuleHash $workbook 'modAllinV5Final'
            if (-not $coreBefore) { throw "No existe modAllinV5Final en $($item.Temp)" }
            Apply-AllinVisualLayer -Workbook $workbook -Excel $excel -Profile $item.Profile -ResetDefaults -InstallVba
            $coreAfter = Get-AllinVbaModuleHash $workbook 'modAllinV5Final'
            if ($coreBefore -ne $coreAfter) { throw "El VBA funcional cambio durante la actualizacion visual de $($item.Profile). Antes=$coreBefore Despues=$coreAfter" }
            try { $workbook.ForceFullCalculation = $false } catch {}
            try { $workbook.FullCalculationOnLoad = $false } catch {}
            try { $workbook.CalculateBeforeSave = $false } catch {}
            $workbook.Save()
            $workbook.Close($false)
            [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($workbook)
            $workbook = $null
            $timer.Stop()
            Write-AllinVisualLog $logPath $item.Profile 'Excel visual y refresco local' 'OK' $timer.Elapsed.TotalSeconds $item.Temp
        }
    } catch {
        Write-AllinVisualLog $logPath $Profile 'Actualizacion visual' 'ERROR' $runTimer.Elapsed.TotalSeconds $_.Exception.Message
        throw
    } finally {
        if ($null -ne $workbook) {
            try { $workbook.Close($false) | Out-Null } catch {}
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($workbook) } catch {}
        }
        if ($null -ne $excel) {
            try { $excel.AutomationSecurity = 2 } catch {}
            try { $excel.DisplayAlerts = $true } catch {}
            try { $excel.EnableEvents = $true } catch {}
            try { $excel.ScreenUpdating = $true } catch {}
            try { $excel.DisplayStatusBar = $true } catch {}
            try { $excel.Quit() } catch {}
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) } catch {}
        }
        [GC]::Collect()
        [GC]::WaitForPendingFinalizers()
        if ($processId -gt 0 -and (Get-Process -Id $processId -ErrorAction SilentlyContinue)) { Stop-AllinOwnExcelProcess $processId }
    }

    foreach ($item in $items) {
        [void](Test-AllinVisualWorkbook -Path $item.Temp -Profile $item.Profile)
        Invoke-AllinManifestTool $ProjectRoot 'snapshot' $item.Temp $item.Profile $item.After ''
        Invoke-AllinManifestTool $ProjectRoot 'compare' '' $item.Profile $item.After $item.Before
    }

    New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
    $published = New-Object System.Collections.ArrayList
    try {
        foreach ($item in $items) {
            $backup = Join-Path $backupRoot ([string]$item.Config.FileName)
            [System.IO.File]::Replace([string]$item.Temp, [string]$item.Target, $backup, $false)
            [void]$published.Add([pscustomobject]@{ Target = $item.Target; Backup = $backup })
            Write-AllinVisualLog $logPath $item.Profile 'Publicacion' 'OK' 0 $item.Target
        }
    } catch {
        for ($index = $published.Count - 1; $index -ge 0; $index--) {
            [System.IO.File]::Copy([string]$published[$index].Backup, [string]$published[$index].Target, $true)
        }
        throw "Fallo la publicacion visual; se restauraron los archivos previos. $($_.Exception.Message)"
    } finally {
        Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
    $runTimer.Stop()
    Write-AllinVisualLog $logPath $Profile 'Tiempo total' 'OK' $runTimer.Elapsed.TotalSeconds ("Perfiles=" + ($profiles -join ','))
    return [pscustomobject]@{ Profiles = $profiles; Seconds = [Math]::Round($runTimer.Elapsed.TotalSeconds, 3); Backup = $backupRoot; Log = $logPath }
}

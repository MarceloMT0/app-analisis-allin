param(
    [ValidateSet("COMPLETO", "FICHA", "ANALISIS", "PREVENTIVOS", "PROYECCION")]
    [string]$Modo = "COMPLETO"
)

$ErrorActionPreference = "Stop"
$Modo = $Modo.ToUpperInvariant()

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $root
$allingroupRoot = Split-Path -Parent $root
$system = Join-Path $root "Sistema_Allin"
$scripts = Join-Path $system "Scripts"
$basePath = if ($env:ALLIN_BASE_PATH) { $env:ALLIN_BASE_PATH } else { Join-Path $allingroupRoot "Bases Allin" }
$generator = Join-Path $scripts "crear_ficha_local_v1.py"
$applyV5 = Join-Path $scripts "AplicarV5Final.ps1"
$latestModule = Join-Path $scripts "modAllinV5Final_latest.bas"
$analysisLayout = Join-Path $scripts "AnalisisLayout.ps1"
if (-not (Test-Path -LiteralPath $analysisLayout)) { throw "No existe el modulo visual de analisis: $analysisLayout" }
. $analysisLayout
$visualModule = Join-Path $scripts "Allin.Visual\Allin.Visual.psd1"
if (-not (Test-Path -LiteralPath $visualModule)) { throw "No existe el modulo visual modular: $visualModule" }
Import-Module $visualModule -Force -DisableNameChecking
$target = if ($env:ALLIN_TARGET_XLSM) { $env:ALLIN_TARGET_XLSM } else { Join-Path $root "Ficha Allin General V5 Final.xlsm" }
$fichaTarget = if ($env:ALLIN_FICHA_TARGET_XLSM) { $env:ALLIN_FICHA_TARGET_XLSM } else { Join-Path $root "Ficha Repuestos.xlsm" }
$analisisTarget = if ($env:ALLIN_ANALISIS_TARGET_XLSM) { $env:ALLIN_ANALISIS_TARGET_XLSM } else { Join-Path $root "Analisis Repuestos.xlsm" }
$preventivosTarget = if ($env:ALLIN_PREVENTIVOS_TARGET_XLSM) { $env:ALLIN_PREVENTIVOS_TARGET_XLSM } else { Join-Path $root "Seguimiento Preventivos.xlsm" }
$proyeccionTarget = if ($env:ALLIN_PROYECCION_TARGET_XLSM) { $env:ALLIN_PROYECCION_TARGET_XLSM } else { Join-Path $root "Proyeccion Repuestos.xlsm" }
$splitMode = if ($env:ALLIN_SPLIT_MODE) { $env:ALLIN_SPLIT_MODE -ne "0" } else { -not [bool]$env:ALLIN_TARGET_XLSM }
$tempXlsx = if ($env:ALLIN_TEMP_XLSX) { $env:ALLIN_TEMP_XLSX } else { Join-Path $root "_tmp_actualizacion_datos.xlsx" }
$tempXlsm = if ($env:ALLIN_TEMP_XLSM) { $env:ALLIN_TEMP_XLSM } else { Join-Path $root "_tmp_actualizacion_base.xlsm" }
$tempFullXlsm = Join-Path $root "_tmp_actualizacion_completa.xlsm"
$tempFichaXlsm = Join-Path $root "_tmp_ficha_repuestos.xlsm"
$tempAnalisisXlsm = Join-Path $root "_tmp_analisis_repuestos.xlsm"
$tempPreventivosXlsm = Join-Path $root "_tmp_seguimiento_preventivos.xlsm"
$tempProyeccionXlsm = Join-Path $root "_tmp_proyeccion_repuestos.xlsm"
$logDir = Join-Path $system "Logs"
$trace = Join-Path $logDir "actualizacion_ficha_allin.log"
$runStarted = Get-Date
$updaterScript = $MyInvocation.MyCommand.Path
$isPartialMode = $Modo -ne "COMPLETO"
$modeConfig = @{
    "FICHA" = @{ Target = $fichaTarget; Temp = $tempFichaXlsm; Profile = "FICHA_REPUESTOS" }
    "ANALISIS" = @{ Target = $analisisTarget; Temp = $tempAnalisisXlsm; Profile = "ANALISIS_REPUESTOS" }
    "PREVENTIVOS" = @{ Target = $preventivosTarget; Temp = $tempPreventivosXlsm; Profile = "SEGUIMIENTO_PREVENTIVOS" }
    "PROYECCION" = @{ Target = $proyeccionTarget; Temp = $tempProyeccionXlsm; Profile = "PROYECCION_REPUESTOS" }
}

if (-not ("AllinExcelNative" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class AllinExcelNative {
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
}
"@
}

function Get-ExcelProcessId($excelApplication) {
    if ($null -eq $excelApplication) { return 0 }
    try {
        [uint32]$processId = 0
        [void][AllinExcelNative]::GetWindowThreadProcessId([IntPtr]$excelApplication.Hwnd, [ref]$processId)
        return [int]$processId
    } catch { return 0 }
}

function Stop-OwnExcelProcess([int]$processId) {
    if ($processId -le 0) { return }
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if ($null -ne $process) { Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue }
}

function Write-Step([string]$text) {
    Write-Host ("[" + (Get-Date -Format "HH:mm:ss") + "] " + $text)
}

function Write-Performance([string]$name, [System.Diagnostics.Stopwatch]$timer) {
    $timer.Stop()
    $seconds = [Math]::Round($timer.Elapsed.TotalSeconds, 3)
    Write-Step ("$name completado en $seconds s")
    try {
        Add-Content -LiteralPath $trace -Value ((Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "`t" + $name + "`tOK`t" + $seconds + "`tPowerShell/Excel") -Encoding UTF8
    } catch {}
}

function Assert-XlsmPackage([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { throw "No se genero el archivo temporal: $path" }
    if ((Get-Item -LiteralPath $path).Length -lt 1024) { throw "El archivo temporal esta vacio o incompleto: $path" }
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = $null
    try {
        $archive = [System.IO.Compression.ZipFile]::OpenRead($path)
        foreach ($requiredEntry in @("[Content_Types].xml", "xl/workbook.xml", "xl/vbaProject.bin")) {
            if ($null -eq $archive.GetEntry($requiredEntry)) { throw "El XLSM no contiene $requiredEntry" }
        }
    } finally {
        if ($null -ne $archive) { $archive.Dispose() }
    }
}

function Get-OleColor([string]$hex) {
    $h = $hex.TrimStart("#")
    return [Convert]::ToInt32($h.Substring(4, 2) + $h.Substring(2, 2) + $h.Substring(0, 2), 16)
}

function Get-PythonExe {
    $candidates = @()
    if ($env:PYTHON) { $candidates += $env:PYTHON }
    $candidates += (Join-Path $env:USERPROFILE "anaconda3\python.exe")
    $candidates += "python"
    foreach ($candidate in $candidates) {
        try {
            $cmd = Get-Command $candidate -ErrorAction Stop
            return $cmd.Source
        } catch {}
    }
    throw "No se encontro Python. Instala Python o configura la variable PYTHON."
}

function Convert-XlsxToXlsm([string]$xlsx, [string]$xlsm) {
    # Un XLSX y un XLSM comparten el mismo contenedor OOXML. Antes se abria el
    # libro tecnico completo en Excel solo para cambiar el tipo de archivo, lo
    # que disparaba la fase lenta "Publishing". En este punto aun no existen
    # macros: basta copiar el paquete y declarar workbook.xml como macro-enabled;
    # AplicarV5Final agrega despues vbaProject.bin mediante Excel.
    if (Test-Path -LiteralPath $xlsm) { Remove-Item -LiteralPath $xlsm -Force }
    Copy-Item -LiteralPath $xlsx -Destination $xlsm -Force
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = $null
    $reader = $null
    $writer = $null
    try {
        $archive = [System.IO.Compression.ZipFile]::Open($xlsm, [System.IO.Compression.ZipArchiveMode]::Update)
        $entry = $archive.GetEntry("[Content_Types].xml")
        if ($null -eq $entry) { throw "El paquete Excel no contiene [Content_Types].xml." }
        $reader = New-Object System.IO.StreamReader($entry.Open())
        $contentTypes = $reader.ReadToEnd()
        $reader.Dispose(); $reader = $null
        $xlsxType = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
        $xlsmType = "application/vnd.ms-excel.sheet.macroEnabled.main+xml"
        if (-not $contentTypes.Contains($xlsxType) -and -not $contentTypes.Contains($xlsmType)) {
            throw "No se encontro un tipo de libro Excel compatible en [Content_Types].xml."
        }
        $contentTypes = $contentTypes.Replace($xlsxType, $xlsmType)
        $entry.Delete()
        $newEntry = $archive.CreateEntry("[Content_Types].xml", [System.IO.Compression.CompressionLevel]::Optimal)
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        $writer = New-Object System.IO.StreamWriter($newEntry.Open(), $utf8NoBom)
        $writer.Write($contentTypes)
        $writer.Flush()
    } finally {
        if ($null -ne $writer) { $writer.Dispose() }
        if ($null -ne $reader) { $reader.Dispose() }
        if ($null -ne $archive) { $archive.Dispose() }
    }
}

function Ensure-Button($ws, [string]$name, [string]$text, [string]$cellAddress, [string]$macroName, [double]$width = 120, [double]$height = 24) {
    $shape = $null
    try { $shape = $ws.Shapes.Item($name) } catch {}
    $cell = $ws.Range($cellAddress)
    if ($shape -eq $null) {
        $shape = $ws.Shapes.AddShape(5, $cell.Left, $cell.Top, $width, $height)
        $shape.Name = $name
    }
    $shape.Left = $cell.Left
    $shape.Top = $cell.Top
    $shape.Width = $width
    $shape.Height = $height
    $shape.OnAction = $macroName
    $shape.Placement = 3
    $shape.Fill.ForeColor.RGB = 2914016
    $shape.Line.ForeColor.RGB = 1846452
    $shape.Line.Weight = 1.25
    $shape.TextFrame2.TextRange.Text = $text
    $shape.TextFrame2.TextRange.Font.Size = 8
    $shape.TextFrame2.TextRange.Font.Bold = $true
    $shape.TextFrame2.TextRange.Font.Fill.ForeColor.RGB = 16777215
    $shape.TextFrame2.TextRange.ParagraphFormat.Alignment = 2
    $shape.TextFrame2.VerticalAnchor = 3
    $shape.ZOrder(0)
}

function Delete-ShapeIfExists($ws, [string]$name) {
    try { $ws.Shapes.Item($name).Delete() } catch {}
}

function AutoFit-VisibleSheets($wb) {
    # Evita medir cientos de miles de celdas. Las hojas de interfaz ya tienen
    # anchos propios; las hojas de datos visibles usan anchos deterministas.
    $layouts = @{
        "Salidas" = @{
            "FECHA" = 13; "OT" = 12; "PADRON" = 10; "CODIGO_PRODUCTO" = 18;
            "DESCRIPCION" = 48; "CANTIDAD" = 13; "MOVIMIENTOS" = 13; "CLASIFICACION" = 24
        }
        "Pendientes de Clasificar" = @{
            "CODIGO_PRODUCTO" = 18; "DESCRIPCION" = 48; "MOVIMIENTOS" = 13;
            "CANTIDAD_TOTAL" = 16; "PADRONES" = 14; "ULTIMA_FECHA" = 14; "ESTADO" = 24
        }
    }
    foreach ($sheetName in $layouts.Keys) {
        $ws = $null
        try { $ws = $wb.Worksheets.Item($sheetName) } catch {}
        if ($null -eq $ws) { continue }
        $ws.ScrollArea = ""
        foreach ($lo in $ws.ListObjects) {
            $lo.HeaderRowRange.WrapText = $false
            for ($i = 1; $i -le $lo.ListColumns.Count; $i++) {
                $header = ([string]$lo.ListColumns.Item($i).Name).Trim().ToUpperInvariant()
                $width = if ($layouts[$sheetName].ContainsKey($header)) { $layouts[$sheetName][$header] } else { 14 }
                $lo.ListColumns.Item($i).Range.EntireColumn.ColumnWidth = $width
            }
        }
    }
}

function Set-ControlMetadata($wb, [string]$profileName, [string]$fileName) {
    $ws = $null
    try { $ws = $wb.Worksheets.Item("Control Actualizacion") } catch {}
    if ($null -eq $ws) {
        $ws = $wb.Worksheets.Add([System.Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
        $ws.Name = "Control Actualizacion"
        $ws.Range("A1:B1").Value2 = @(@("CAMPO", "VALOR"))
        $ws.Range("A2:B7").Value2 = @(
            @("TIPO_ARCHIVO", "BASE_COMUN"),
            @("VERSION_ACTUALIZACION", [string]$env:ALLIN_RUN_VERSION),
            @("FECHA_ACTUALIZACION", [string]$env:ALLIN_RUN_TIMESTAMP),
            @("FECHA_CORTE", (Get-Date -Format "yyyy-MM-dd")),
            @("ORIGEN_CALCULO", "Calculo completo desde las bases"),
            @("LECTURA_BASES", "Unica para Ficha, Analisis, Seguimiento Preventivos y Proyeccion Repuestos")
        )
        $lo = $ws.ListObjects.Add(1, $ws.Range("A1:B7"), $null, 1)
        $lo.Name = "tblControlActualizacion"
    }

    $lo = $null
    try { $lo = $ws.ListObjects.Item("tblControlActualizacion") } catch {}
    if ($null -eq $lo) {
        $used = $ws.UsedRange
        $lo = $ws.ListObjects.Add(1, $used, $null, 1)
        $lo.Name = "tblControlActualizacion"
    }

    $updates = @{
        "TIPO_ARCHIVO" = $profileName
        "ARCHIVO_GENERADO" = $fileName
        "VERSION_ACTUALIZACION" = [string]$env:ALLIN_RUN_VERSION
        "FECHA_ACTUALIZACION" = [string]$env:ALLIN_RUN_TIMESTAMP
    }
    foreach ($field in @($updates.Keys)) {
        $found = $false
        if ($null -ne $lo.DataBodyRange) {
            foreach ($row in $lo.DataBodyRange.Rows) {
                if (([string]$row.Cells.Item(1, 1).Value2).Trim().ToUpperInvariant() -eq $field) {
                    $row.Cells.Item(1, 2).Value2 = [string]$updates[$field]
                    $found = $true
                    break
                }
            }
        }
        if (-not $found) {
            $newRow = $lo.ListRows.Add()
            $newRow.Range.Cells.Item(1, 1).Value2 = $field
            $newRow.Range.Cells.Item(1, 2).Value2 = [string]$updates[$field]
        }
    }
    $ws.Visible = 0
}

function Style-PreventiveTrackingProfile($wb, $excel) {
    $cBg = Get-OleColor "#F8F9F5"
    $cRed = Get-OleColor "#B42D1C"
    $cHeader = Get-OleColor "#C55427"
    $cOrange = Get-OleColor "#D7762C"
    $cLight = Get-OleColor "#C6D0CF"
    $cGrayFill = Get-OleColor "#ECEFEF"
    $cGrayText = Get-OleColor "#505858"
    $cRedFill = Get-OleColor "#FCE8E6"
    $cOrangeFill = Get-OleColor "#FFF0E3"
    $cGreenFill = Get-OleColor "#E9F4EA"
    $cGreenText = Get-OleColor "#35663C"
    $cBlueFill = Get-OleColor "#EAF1F4"
    $visible = @(
        "Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia",
        "Historial Preventivos", "Pendientes Verificacion"
    )
    foreach ($sheetName in $visible) {
        $ws = $wb.Worksheets.Item($sheetName)
        $ws.Visible = -1
        $ws.ScrollArea = ""
        $ws.Range("A1:X3").Interior.Color = $cBg
        $ws.Range("A1").Font.Name = "Aptos Display"
        $ws.Range("A1").Font.Size = 18
        $ws.Range("A1").Font.Bold = $true
        $ws.Range("A1").Font.Color = $cRed
        $ws.Range("A2").Font.Name = "Aptos"
        $ws.Range("A2").Font.Size = 10
        $ws.Range("A2").Font.Color = $cGrayText
        $ws.Rows.Item(1).RowHeight = 26
        $ws.Rows.Item(2).RowHeight = 20
        $freezeRow = 5

        foreach ($lo in $ws.ListObjects) {
            $freezeRow = $lo.HeaderRowRange.Row
            $ws.Rows.Item($freezeRow).RowHeight = 30
            try { $lo.TableStyle = "TableStyleMedium2" } catch {}
            $lo.HeaderRowRange.Interior.Color = $cHeader
            $lo.HeaderRowRange.Font.Color = Get-OleColor "#FFFFFF"
            $lo.HeaderRowRange.Font.Bold = $true
            $lo.HeaderRowRange.Font.Size = 9
            $lo.HeaderRowRange.HorizontalAlignment = -4108
            $lo.HeaderRowRange.VerticalAlignment = -4108
            $lo.HeaderRowRange.WrapText = $true
            if ($null -ne $lo.DataBodyRange) {
                $lo.DataBodyRange.Font.Name = "Aptos"
                $lo.DataBodyRange.Font.Size = 9
                $lo.DataBodyRange.VerticalAlignment = -4108
                for ($colIndex = 1; $colIndex -le $lo.ListColumns.Count; $colIndex++) {
                    $header = ([string]$lo.ListColumns.Item($colIndex).Name).Trim().ToUpperInvariant()
                    $columnRange = $lo.ListColumns.Item($colIndex).DataBodyRange
                    if ($null -eq $columnRange) { continue }
                    if ($header -like "*CUMPLIMIENTO*PCT*") { $columnRange.NumberFormatLocal = '0,0"%"' }
                    elseif ($header -in @("ESPERADOS","CAMBIADOS","PARCIALES","NO_CAMBIADOS","ADICIONALES","BUSES","OPERATIVOS","AL_DIA","PROXIMOS","VENCIDOS","REVISAR","OMISIONES","PREVENTIVOS_EVALUADOS","PENDIENTES_VERIFICACION","SIN_PLAN_O_REGISTRO")) {
                        $columnRange.NumberFormatLocal = "#.##0"
                    } elseif ($header -like "*KM*" -or $header -like "*CANTIDAD*") {
                        $columnRange.NumberFormatLocal = "#.##0,0"
                    }
                    if ($header -like "*FECHA*") { $columnRange.HorizontalAlignment = -4108 }
                    if ($header -like "*ESTADO*" -or $header -like "*RESULTADO*" -or $header -like "*VERIFICACION*") {
                        foreach ($cell in $columnRange.Cells) {
                            $text = ([string]$cell.Value2).Trim().ToUpperInvariant()
                            if (-not $text) { continue }
                            if ($text.Contains("VENCIDO") -or $text.Contains("NO CAMBIADO") -or $text.Contains("INCOMPLETO")) {
                                $cell.Interior.Color = $cRedFill; $cell.Font.Color = $cRed; $cell.Font.Bold = $true
                            } elseif ($text.Contains("PROXIMO") -or $text.Contains("PARCIAL") -or $text.Contains("CORRESPONDE")) {
                                $cell.Interior.Color = $cOrangeFill; $cell.Font.Color = $cOrange; $cell.Font.Bold = $true
                            } elseif ($text.Contains("AL DIA") -or $text -eq "CAMBIADO" -or $text.Contains("COMPLETO")) {
                                $cell.Interior.Color = $cGreenFill; $cell.Font.Color = $cGreenText; $cell.Font.Bold = $true
                            } elseif ($text.Contains("ADICIONAL")) {
                                $cell.Interior.Color = $cBlueFill; $cell.Font.Color = $cGrayText
                            } elseif ($text.Contains("SIN ") -or $text.Contains("NO VERIFICABLE") -or $text.Contains("REVISAR")) {
                                $cell.Interior.Color = $cGrayFill; $cell.Font.Color = $cGrayText
                            }
                        }
                    }
                }
            }
            $lo.Range.Borders.Color = $cLight
            $lo.Range.Borders.LineStyle = 1
        }

        foreach ($lo in $ws.ListObjects) {
            for ($colIndex = 1; $colIndex -le $lo.ListColumns.Count; $colIndex++) {
                $header = ([string]$lo.ListColumns.Item($colIndex).Name).Trim().ToUpperInvariant()
                $column = $lo.ListColumns.Item($colIndex).Range.EntireColumn
                if ($header -like "*DESCRIPCION*" -or $header -like "*ACTIVIDAD*" -or $header -like "*OBSERVACION*" -or $header -like "*DETALLE*" -or $header -like "*ACCION*" -or $header -like "*ALERTA*") {
                    $column.ColumnWidth = 38
                } elseif ($header -like "*FAMILIA*" -or $header -like "*COMPONENTE*" -or $header -like "*FUENTE*" -or $header -like "*VERIFICACION*") {
                    $column.ColumnWidth = 24
                } else {
                    $column.ColumnWidth = 14
                }
            }
        }
        $ws.Activate() | Out-Null
        $excel.ActiveWindow.FreezePanes = $false
        $excel.ActiveWindow.SplitRow = $freezeRow
        $excel.ActiveWindow.SplitColumn = 0
        $excel.ActiveWindow.FreezePanes = $true
        $excel.ActiveWindow.DisplayGridlines = $false
        $excel.ActiveWindow.Zoom = 75
    }

    $padronSheet = $wb.Worksheets.Item("Seguimiento Padron")
    $listSheet = $null
    try { $listSheet = $wb.Worksheets.Item("Listas Preventivos") } catch {}
    if ($null -eq $listSheet) {
        $listSheet = $wb.Worksheets.Add([System.Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
        $listSheet.Name = "Listas Preventivos"
    }
    $listSheet.Cells.Clear() | Out-Null
    $listSheet.Range("A1").Value2 = "TODOS"
    $padronValues = New-Object System.Collections.Generic.List[string]
    $padronValues.Add("TODOS")
    $summaryTable = $wb.Worksheets.Item("Resumen Preventivos").ListObjects.Item("tblPrevResumen")
    if ($null -ne $summaryTable.DataBodyRange) {
        $padronIndex = $summaryTable.ListColumns.Item("PADRON").Index
        foreach ($row in $summaryTable.DataBodyRange.Rows) {
            $padronValue = ([string]$row.Cells.Item(1, $padronIndex).Value2).Trim()
            if ($padronValue -and -not $padronValues.Contains($padronValue)) { $padronValues.Add($padronValue) }
        }
    }
    if ($padronValues.Count -gt 1) {
        for ($i = 1; $i -lt $padronValues.Count; $i++) { $listSheet.Cells.Item($i + 1, 1).Value2 = $padronValues[$i] }
    }
    try { $wb.Names.Item("lstPrevPadrones").Delete() } catch {}
    $wb.Names.Add("lstPrevPadrones", ("='Listas Preventivos'!`$A`$1:`$A`$" + $padronValues.Count)) | Out-Null
    $listSheet.Visible = 0

    $padronSheet.Range("A4").Value2 = "Padron"
    $padronSheet.Range("A4").Font.Bold = $true
    $padronSheet.Range("A4").Font.Color = $cHeader
    $padronSheet.Range("B4:C4").UnMerge() | Out-Null
    $padronSheet.Range("B4:C4").Merge() | Out-Null
    if (-not $padronSheet.Range("B4").Value2) { $padronSheet.Range("B4").Value2 = "TODOS" }
    $padronSheet.Range("B4:C4").Interior.Color = Get-OleColor "#FFFFFF"
    $padronSheet.Range("B4:C4").Borders.LineStyle = 1
    $padronSheet.Range("B4:C4").Borders.Color = $cLight
    $padronSheet.Range("B4:C4").Font.Bold = $true
    try { $padronSheet.Range("B4").Validation.Delete() | Out-Null } catch {}
    $padronSheet.Range("B4").Validation.Add(3, 1, 1, "=lstPrevPadrones") | Out-Null
    $padronSheet.Range("B4").Validation.InCellDropdown = $true
    $padronSheet.Range("B4").Validation.IgnoreBlank = $true
    Ensure-Button $padronSheet "btnPrevFiltrarPadron" "Aplicar filtro" "E4" "AllinPreventivos_FiltrarPadron" 110 22
    Ensure-Button $padronSheet "btnPrevTodosPadrones" "Mostrar todos" "G4" "AllinPreventivos_MostrarTodosPadrones" 110 22
    $padronSheet.Rows.Item(4).RowHeight = 24

    $wb.Worksheets.Item("Resumen Preventivos").Activate() | Out-Null
}

function Set-WorkbookProfile([string]$path, [ValidateSet("FICHA_REPUESTOS", "ANALISIS_REPUESTOS", "SEGUIMIENTO_PREVENTIVOS", "PROYECCION_REPUESTOS")][string]$profile, [string]$outputFileName) {
    $excel = $null
    $wb = $null
    $excelProcessId = 0
    try {
        $excel = New-Object -ComObject Excel.Application
        $excelProcessId = Get-ExcelProcessId $excel
        $excel.Visible = $false
        $excel.DisplayAlerts = $false
        $excel.EnableEvents = $false
        $excel.ScreenUpdating = $false
        $excel.AskToUpdateLinks = $false
        $excel.AutomationSecurity = 1
        $wb = $excel.Workbooks.Open($path)
        try { $excel.Calculation = -4135 } catch {}

        if ($profile -eq "FICHA_REPUESTOS") {
            $visibleSheets = @("Ficha Preventivo", "Ficha Componente", "Salidas", "Pendientes de Clasificar")
            $keepSheets = @(
                "Control Actualizacion", "UI Listas", "Ficha Preventivo", "Ficha Componente", "Validaciones",
                "Flota", "Preventivo", "Salidas", "Seguimiento Vencimiento", "Pendientes de Clasificar",
                "Overhaul", "Ficha Comp Catalogo", "Log Local"
            )
            $activeSheet = "Ficha Preventivo"
            $title = "Ficha Repuestos"
        } elseif ($profile -eq "ANALISIS_REPUESTOS") {
            $visibleSheets = @("Analisis General", "Analisis Componentes", "Salidas Repetidas")
            $keepSheets = @(
                "Control Actualizacion", "UI Listas", "Analisis General", "Analisis Componentes", "Salidas Repetidas", "Validaciones",
                "Detalle Analisis", "Ana Dim Filtros", "Ana Dim Componentes", "Ana Dim Padrones",
                "AC Component Catalogo", "Cache AG Kpi Dia", "Cache AC Detalle",
                "Cache AC Alertas", "Cache AC Desempeno", "Cache AC Intervalos Vida", "Ana Alertas",
                "SR Casos", "SR Calidad", "SR Parametros",
                "SR Vista Casos", "SR Vista Detalle", "SR Listas", "Log Local"
            )
            $activeSheet = "Analisis General"
            $title = "Analisis Repuestos"
        } elseif ($profile -eq "SEGUIMIENTO_PREVENTIVOS") {
            $visibleSheets = @(
                "Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia",
                "Historial Preventivos", "Pendientes Verificacion"
            )
            $keepSheets = @(
                "Control Actualizacion", "Resumen Preventivos", "Seguimiento Padron",
                "Seguimiento Familia", "Historial Preventivos", "Detalle Preventivos",
                "Pendientes Verificacion", "Flota", "Preventivo", "Log Local"
            )
            $activeSheet = "Resumen Preventivos"
            $title = "Seguimiento Preventivos"
        } else {
            $visibleSheets = @(
                "Consulta Proyeccion", "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados",
                "Demanda Historica", "Calidad y Exclusiones", "Metodologia"
            )
            $keepSheets = @(
                "Control Actualizacion", "UI Listas", "Consulta Proyeccion", "Demanda Componentes",
                "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones",
                "Metodologia", "PR Asociaciones", "Log Local"
            )
            $activeSheet = "Consulta Proyeccion"
            $title = "Proyeccion Repuestos"
        }

        $wb.Worksheets.Item($activeSheet).Visible = -1
        $wb.Worksheets.Item($activeSheet).Activate() | Out-Null
        for ($i = $wb.Worksheets.Count; $i -ge 1; $i--) {
            $ws = $wb.Worksheets.Item($i)
            if ($keepSheets -notcontains $ws.Name) {
                $ws.Delete()
            }
        }
        foreach ($ws in $wb.Worksheets) {
            if ($visibleSheets -contains $ws.Name) { $ws.Visible = -1 } else { $ws.Visible = 0 }
        }

        if ($profile -eq "SEGUIMIENTO_PREVENTIVOS") {
            Style-PreventiveTrackingProfile $wb $excel
        }

        for ($i = $wb.Names.Count; $i -ge 1; $i--) {
            try {
                $name = $wb.Names.Item($i)
                if (([string]$name.RefersTo).Contains("#REF!")) { $name.Delete() }
            } catch {}
        }

        Set-ControlMetadata $wb $profile $outputFileName
        try { $wb.BuiltinDocumentProperties("Title").Value = $title } catch {}
        $wb.Worksheets.Item($activeSheet).Activate() | Out-Null
        $excel.ActiveWindow.Zoom = if ($profile -eq "SEGUIMIENTO_PREVENTIVOS") { 75 } elseif ($profile -eq "PROYECCION_REPUESTOS") { 70 } else { 65 }
        try { $wb.ForceFullCalculation = $false } catch {}
        try { $wb.FullCalculationOnLoad = $false } catch {}
        try { $wb.CalculateBeforeSave = $false } catch {}
        try { $excel.Calculation = -4105 } catch {}
        $wb.Save()
        $wb.Close($false)
        $wb = $null
    } finally {
        if ($null -ne $wb) { try { $wb.Close($false) | Out-Null } catch {} }
        if ($null -ne $excel) {
            try { $excel.Quit() } catch {}
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) } catch {}
        }
        [GC]::Collect()
        [GC]::WaitForPendingFinalizers()
        Stop-OwnExcelProcess $excelProcessId
    }
}

function New-WorkbookProfileIsolated([string]$source, [string]$destination, [string]$profile, [string]$outputFileName) {
    $oldSource = $env:ALLIN_PROFILE_ONLY_SOURCE
    $oldTarget = $env:ALLIN_PROFILE_ONLY_TARGET
    $oldName = $env:ALLIN_PROFILE_ONLY_NAME
    $oldOutputName = $env:ALLIN_PROFILE_ONLY_OUTPUT_NAME
    try {
        $env:ALLIN_PROFILE_ONLY_SOURCE = $source
        $env:ALLIN_PROFILE_ONLY_TARGET = $destination
        $env:ALLIN_PROFILE_ONLY_NAME = $profile
        $env:ALLIN_PROFILE_ONLY_OUTPUT_NAME = $outputFileName
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $updaterScript
        if ($LASTEXITCODE -ne 0) { throw "Fallo la creacion aislada del perfil $profile." }
    } finally {
        if ($null -eq $oldSource) { Remove-Item Env:ALLIN_PROFILE_ONLY_SOURCE -ErrorAction SilentlyContinue } else { $env:ALLIN_PROFILE_ONLY_SOURCE = $oldSource }
        if ($null -eq $oldTarget) { Remove-Item Env:ALLIN_PROFILE_ONLY_TARGET -ErrorAction SilentlyContinue } else { $env:ALLIN_PROFILE_ONLY_TARGET = $oldTarget }
        if ($null -eq $oldName) { Remove-Item Env:ALLIN_PROFILE_ONLY_NAME -ErrorAction SilentlyContinue } else { $env:ALLIN_PROFILE_ONLY_NAME = $oldName }
        if ($null -eq $oldOutputName) { Remove-Item Env:ALLIN_PROFILE_ONLY_OUTPUT_NAME -ErrorAction SilentlyContinue } else { $env:ALLIN_PROFILE_ONLY_OUTPUT_NAME = $oldOutputName }
    }
}

function Backup-ExistingTarget([string]$path, [string]$backupDir) {
    if (-not (Test-Path -LiteralPath $path)) { return }
    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    $stem = [System.IO.Path]::GetFileNameWithoutExtension($path)
    $ext = [System.IO.Path]::GetExtension($path)
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    Copy-Item -LiteralPath $path -Destination (Join-Path $backupDir ($stem + "_" + $stamp + $ext)) -Force
}

function Assert-TargetAvailable([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { return }
    $stream = $null
    try {
        $stream = [System.IO.File]::Open($path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    } catch {
        throw "El archivo esta abierto o bloqueado: $path"
    } finally {
        if ($null -ne $stream) { $stream.Close(); $stream.Dispose() }
    }
}

function Style-FichaPreventivo($wb) {
    $ws = $wb.Worksheets.Item("Ficha Preventivo")
    $ui = $wb.Worksheets.Item("UI Listas")
    $cBg = Get-OleColor "#F8F9F5"
    $cRed = Get-OleColor "#B42D1C"
    $cHeader = Get-OleColor "#C55427"
    $cOrange = Get-OleColor "#D7762C"
    $cGray = Get-OleColor "#B0BBBB"
    $cLight = Get-OleColor "#C6D0CF"
    $cWhite = Get-OleColor "#FFFFFF"
    $cGreen = Get-OleColor "#4F8F59"
    $cBlueGray = Get-OleColor "#7897A2"
    $cDark = Get-OleColor "#505858"
    $cInactive = Get-OleColor "#787C7C"
    $currentPadron = [string]$ws.Range("B4").Value2
    if (-not $currentPadron) { $currentPadron = [string]$ws.Range("B3").Value2 }
    if (-not $currentPadron -or $currentPadron -eq "TODOS") { $currentPadron = [string]$ui.Range("A2").Value2 }

    for ($i = $ws.ListObjects.Count; $i -ge 1; $i--) {
        $name = [string]$ws.ListObjects.Item($i).Name
        if ($name.StartsWith("tblFicha") -or $name.StartsWith("tblFP")) { $ws.ListObjects.Item($i).Delete() }
    }
    foreach ($name in @("chtFPDistribucion","chtFPRanking","btnFichaPrevActualizar","btnFichaPrevComponente","btnFichaPrevAplicar","btnFichaPrevLimpiar")) {
        try { $ws.Shapes.Item($name).Delete() } catch {}
    }

    $ws.Activate() | Out-Null
    $ws.ScrollArea = ""
    $ws.Range("A1:R600").UnMerge() | Out-Null
    $ws.Range("A1:R600").Clear() | Out-Null
    $ws.Range("A1:R600").Interior.Color = $cBg

    $mergeRanges = @(
        "A1:L1","A2:L2","B4:C4",
        "A6:F6","G6:L6","M6:R6",
        "A7:B7","C7:F7","A8:B8","C8:F8","A9:B9","C9:F9","A10:B10","C10:F10","A11:B11","C11:F11","A12:B12","C12:F12",
        "G7:I7","J7:L7","G8:I8","J8:L8","G9:I9","J9:L9","G10:I10","J10:L10","G11:I11","J11:L11","G12:I12","J12:L12",
        "M7:O7","P7:R7","M8:O8","P8:R8","M9:O9","P9:R9","M10:O10","P10:R10","M11:O11","P11:R11","M12:O12","P12:R12","M13:O13","P13:R13",
        "A14:R15",
        "A17:C17","A18:C19","D17:F17","D18:F19","G17:I17","G18:I19","J17:L17","J18:L19","M17:O17","M18:O19","P17:R17","P18:R19",
        "A34:R34","B36:D36","F36:H36"
    )
    foreach ($addr in $mergeRanges) { $ws.Range($addr).Merge() | Out-Null }

    $ws.Range("A1").Value2 = "Ficha Preventiva por Padron - Flota Allin"
    $ws.Range("A2").Value2 = "Estado preventivo y componentes del bus seleccionado"
    $ws.Range("A4").Value2 = "Padron"
    $ws.Range("B4").Value2 = $currentPadron
    $ws.Range("A6").Value2 = "Identificacion del bus"
    $ws.Range("G6").Value2 = "Preventivo actual"
    $ws.Range("M6").Value2 = "Kilometraje"
    $busLabels = @("Placa","Familia","Marca","Anio","Combustible","Estado")
    for ($i = 0; $i -lt $busLabels.Count; $i++) { $ws.Cells.Item(7 + $i, 1).Value2 = $busLabels[$i] }
    $prevLabels = @("Siguiente MP","Ultimo MP","Fecha ultimo MP","Estado","Dias para / atraso MP","Fecha objetivo / cruce")
    for ($i = 0; $i -lt $prevLabels.Count; $i++) { $ws.Cells.Item(7 + $i, 7).Value2 = $prevLabels[$i] }
    $kmLabels = @("KM actual","KM desde ultimo MP","KM restante MP","Ultimo kilometraje","Promedio diario","Fuente promedio","KM objetivo proximo MP")
    for ($i = 0; $i -lt $kmLabels.Count; $i++) { $ws.Cells.Item(7 + $i, 13).Value2 = $kmLabels[$i] }
    $ws.Range("A14").Value2 = "Alerta preventiva: sin datos"
    $kpiLabels = @("Vencidos","Proximos","Vigentes","Sin registro","Sin referencia","Inoperativos")
    foreach ($pair in @(@("A17",$kpiLabels[0]),@("D17",$kpiLabels[1]),@("G17",$kpiLabels[2]),@("J17",$kpiLabels[3]),@("M17",$kpiLabels[4]),@("P17",$kpiLabels[5]))) { $ws.Range($pair[0]).Value2 = $pair[1] }
    foreach ($cell in @("A18","D18","G18","J18","M18","P18")) { $ws.Range($cell).Value2 = 0 }
    $ws.Range("A34").Value2 = "Detalle de componentes por sistema"
    $ws.Range("A36").Value2 = "Sistema"
    $ws.Range("B36").Value2 = "TODOS"
    $ws.Range("E36").Value2 = "Estado"
    $ws.Range("F36").Value2 = "TODOS"

    $ws.Range("A1").Font.Name = "Aptos Display"
    $ws.Range("A1").Font.Size = 18
    $ws.Range("A1").Font.Bold = $true
    $ws.Range("A1").Font.Color = $cRed
    $ws.Range("A2").Font.Name = "Aptos"
    $ws.Range("A2").Font.Size = 10
    $ws.Range("A2").Font.Color = $cGray
    $ws.Range("A4").Font.Bold = $true
    $ws.Range("A4").Font.Color = $cHeader
    $ws.Range("B4:C4").Interior.Color = $cWhite
    $ws.Range("B4:C4").Borders.Color = $cLight
    $ws.Range("B4:C4").Borders.LineStyle = 1
    $ws.Range("B4:C4").Font.Name = "Aptos"
    $ws.Range("B4:C4").Font.Size = 11
    $ws.Range("B4:C4").Font.Bold = $true

    foreach ($card in @("A6:F12","G6:L12","M6:R13")) {
        $ws.Range($card).Interior.Color = $cWhite
        $ws.Range($card).Borders.Color = $cLight
        $ws.Range($card).Borders.LineStyle = 1
    }
    foreach ($header in @("A6:F6","G6:L6","M6:R6")) {
        $ws.Range($header).Font.Name = "Aptos Display"
        $ws.Range($header).Font.Size = 12
        $ws.Range($header).Font.Bold = $true
        $ws.Range($header).Font.Color = $cRed
        $ws.Range($header).Borders.Item(9).Color = $cOrange
        $ws.Range($header).Borders.Item(9).Weight = 2
    }
    foreach ($divider in @("F6:F12","L6:L12")) {
        $ws.Range($divider).Borders.Item(10).LineStyle = 1
        $ws.Range($divider).Borders.Item(10).Color = $cGray
        $ws.Range($divider).Borders.Item(10).Weight = 3
    }
    foreach ($addr in @("A7:B12","G7:I12","M7:O13")) {
        $ws.Range($addr).Font.Name = "Aptos"
        $ws.Range($addr).Font.Size = 9
        $ws.Range($addr).Font.Bold = $true
        $ws.Range($addr).Font.Color = $cDark
    }
    foreach ($addr in @("C7:F12","J7:L12","P7:R13")) {
        $ws.Range($addr).Font.Name = "Aptos"
        $ws.Range($addr).Font.Size = 10
        $ws.Range($addr).Font.Bold = $true
    }

    $ws.Range("A14:R15").Interior.Color = Get-OleColor "#FFF4E8"
    $ws.Range("A14:R15").Borders.Color = $cOrange
    $ws.Range("A14:R15").Borders.LineStyle = 1
    $ws.Range("A14:R15").Font.Name = "Aptos"
    $ws.Range("A14:R15").Font.Size = 10
    $ws.Range("A14:R15").Font.Bold = $true
    $ws.Range("A14:R15").Font.Color = $cDark
    $ws.Range("A14:R15").WrapText = $true
    $ws.Range("A14:R15").VerticalAlignment = -4108

    $cards = @(
        @("A17:C19","A17","A18",$cRed),@("D17:F19","D17","D18",$cOrange),@("G17:I19","G17","G18",$cGreen),
        @("J17:L19","J17","J18",$cGray),@("M17:O19","M17","M18",$cBlueGray),@("P17:R19","P17","P18",$cInactive)
    )
    foreach ($card in $cards) {
        $ws.Range($card[0]).Interior.Color = $cWhite
        $ws.Range($card[0]).Borders.Color = $cLight
        $ws.Range($card[0]).Borders.LineStyle = 1
        $ws.Range($card[1]).Font.Name = "Aptos"
        $ws.Range($card[1]).Font.Size = 9
        $ws.Range($card[1]).Font.Bold = $true
        $ws.Range($card[1]).HorizontalAlignment = -4108
        $ws.Range($card[2]).Font.Name = "Aptos Display"
        $ws.Range($card[2]).Font.Size = 18
        $ws.Range($card[2]).Font.Bold = $true
        $ws.Range($card[2]).Font.Color = $card[3]
        $ws.Range($card[2]).HorizontalAlignment = -4108
        $ws.Range($card[2]).VerticalAlignment = -4108
    }

    foreach ($panel in @("A21:H32","J21:R32")) {
        $range = $ws.Range($panel)
        $range.Interior.Color = $cWhite
        $range.Borders.LineStyle = 0
        foreach ($edge in @(7,8,9,10)) {
            $range.Borders.Item($edge).LineStyle = 1
            $range.Borders.Item($edge).Color = $cLight
        }
    }
    $ws.Range("A34:R34").Font.Name = "Aptos"
    $ws.Range("A34:R34").Font.Size = 12
    $ws.Range("A34:R34").Font.Bold = $true
    $ws.Range("A34:R34").Font.Color = $cRed
    $ws.Range("A34:R34").Borders.Item(8).Color = $cOrange
    $ws.Range("A34:R34").Borders.Item(8).Weight = 3
    foreach ($label in @("A36","E36")) {
        $ws.Range($label).Font.Bold = $true
        $ws.Range($label).Font.Color = $cHeader
    }
    foreach ($addr in @("B36:D36","F36:H36")) {
        $ws.Range($addr).Interior.Color = $cWhite
        $ws.Range($addr).Borders.Color = $cLight
        $ws.Range($addr).Borders.LineStyle = 1
        $ws.Range($addr).Font.Bold = $true
    }

    $lastPadron = $ui.Cells.Item($ui.Rows.Count, 1).End(-4162).Row
    try { $wb.Names.Item("lstFichaPadrones").Delete() } catch {}
    $wb.Names.Add("lstFichaPadrones", ("='UI Listas'!`$A`$2:`$A`$" + $lastPadron)) | Out-Null
    $states = @("TODOS","VENCIDO","PROXIMO","VIGENTE","SIN REGISTRO","SIN REFERENCIA")
    $ui.Range("O1:O20").ClearContents() | Out-Null
    for ($i = 0; $i -lt $states.Count; $i++) { $ui.Cells.Item($i + 1, 15).Value2 = $states[$i] }
    try { $wb.Names.Item("lstFichaPreventivoEstados").Delete() } catch {}
    $wb.Names.Add("lstFichaPreventivoEstados", "='UI Listas'!`$O`$1:`$O`$6") | Out-Null
    foreach ($item in @(@($ws.Range("B4"),"=lstFichaPadrones"),@($ws.Range("B36"),"=lstV5Sistemas"),@($ws.Range("F36"),"=lstFichaPreventivoEstados"))) {
        try { $item[0].Validation.Delete() | Out-Null } catch {}
        $item[0].Validation.Add(3,1,1,$item[1]) | Out-Null
        $item[0].Validation.InCellDropdown = $true
        $item[0].Validation.IgnoreBlank = $true
    }

    $widths = @(24,14,14,10,15,16,16,16,16,22,15,16,15,11,13,15,12,12)
    for ($i = 1; $i -le 18; $i++) { $ws.Columns.Item($i).ColumnWidth = $widths[$i - 1] }
    $ws.Rows.Item(1).RowHeight = 26
    $ws.Rows.Item(2).RowHeight = 20
    $ws.Rows.Item(4).RowHeight = 24
    $ws.Rows.Item(6).RowHeight = 24
    for ($i = 7; $i -le 13; $i++) { $ws.Rows.Item($i).RowHeight = 20 }
    $ws.Rows.Item(14).RowHeight = 22
    $ws.Rows.Item(15).RowHeight = 22
    $ws.Rows.Item(17).RowHeight = 18
    $ws.Rows.Item(18).RowHeight = 22
    $ws.Rows.Item(19).RowHeight = 22
    $ws.Rows.Item(34).RowHeight = 24
    $ws.Rows.Item(36).RowHeight = 24
    $ws.Columns("T:X").Hidden = $true
    $ws.Application.ActiveWindow.DisplayGridlines = $false
    $ws.Application.ActiveWindow.FreezePanes = $false
    $ws.Application.ActiveWindow.SplitRow = 0
    $ws.Application.ActiveWindow.SplitColumn = 0
}

function Style-FichaComponente($wb) {
    $ws = $wb.Worksheets.Item("Ficha Componente")
    $ui = $wb.Worksheets.Item("UI Listas")
    $currentComponent = [string]$ws.Range("B5").Value2
    $cBg = Get-OleColor "#F8F9F5"
    $cRed = Get-OleColor "#B42D1C"
    $cHeader = Get-OleColor "#C55427"
    $cOrange = Get-OleColor "#D7762C"
    $cGray = Get-OleColor "#B0BBBB"
    $cLight = Get-OleColor "#C6D0CF"
    $cWhite = Get-OleColor "#FFFFFF"
    $cGreen = Get-OleColor "#4F8F59"
    $cBlueGray = Get-OleColor "#7897A2"
    $cDark = Get-OleColor "#505858"
    $cInactive = Get-OleColor "#787C7C"

    $ws.Activate() | Out-Null
    $ws.ScrollArea = ""
    $ws.Cells.Interior.Color = $cBg
    $ws.Range("A1:S26").UnMerge() | Out-Null
    $ws.Range("A1:S26").ClearContents() | Out-Null

    foreach ($addr in @("A1:L1","A2:L2","M1:O1","P1:R1","M2:O2","P2:R2","B4:D4","F4:G4","I4:J4","L4:N4","B5:D5","F5:G5","I5:J5","L5:N5","A7:B7","A8:B9","C7:E7","C8:E9","F7:H7","F8:H9","I7:K7","I8:K9","L7:N7","L8:N9","O7:P7","O8:P9","Q7:R7","Q8:R9","A25:S25")) {
        $ws.Range($addr).Merge() | Out-Null
    }

    $ws.Range("A1").Value2 = "Ficha de Componente - Flota Allin"
    $ws.Range("A2").Value2 = "Estado del componente seleccionado en todos los padrones"
    $ws.Range("M1").Value2 = "Frecuencia definida"
    $ws.Range("M2").Value2 = "Vida historica flota"
    $ws.Range("P1").Value2 = "Sin frecuencia"
    $ws.Range("P2").Value2 = "Sin registro"
    $ws.Range("B4").Value2 = "Componente"
    $ws.Range("F4").Value2 = "Familia"
    $ws.Range("I4").Value2 = "Estado"
    $ws.Range("L4").Value2 = "Sistema"
    $ws.Range("F5").Value2 = "TODOS"
    $ws.Range("I5").Value2 = "TODOS"
    $ws.Range("L5").Value2 = "TODOS"
    $ws.Range("A7").Value2 = "Padrones"
    $ws.Range("C7").Value2 = "Vencidos"
    $ws.Range("F7").Value2 = "Proximos"
    $ws.Range("I7").Value2 = "Vigentes"
    $ws.Range("L7").Value2 = "Sin registro"
    $ws.Range("O7").Value2 = "Sin referencia"
    $ws.Range("Q7").Value2 = "Inoperativos"
    $ws.Range("A25").Value2 = "Detalle del componente por padron"

    $ws.Range("A1").Font.Name = "Aptos Display"
    $ws.Range("A1").Font.Size = 18
    $ws.Range("A1").Font.Bold = $true
    $ws.Range("A1").Font.Color = $cRed
    $ws.Range("A2").Font.Name = "Aptos"
    $ws.Range("A2").Font.Size = 10
    $ws.Range("A2").Font.Color = $cGray
    $ws.Range("M1:O2").Font.Name = "Aptos"
    $ws.Range("M1:O2").Font.Size = 9
    $ws.Range("M1:O2").Font.Bold = $true
    $ws.Range("P1:R2").Font.Name = "Aptos"
    $ws.Range("P1:R2").Font.Size = 12
    $ws.Range("P1:R2").Font.Bold = $true
    $ws.Range("P1:R2").Font.Color = $cHeader
    $ws.Range("M1:R2").Interior.Color = $cWhite
    $ws.Range("M1:R2").Borders.Color = $cLight
    $ws.Range("M1:R2").Borders.LineStyle = 1

    foreach ($label in @("B4","F4","I4","L4")) {
        $ws.Range($label).Font.Name = "Aptos"
        $ws.Range($label).Font.Size = 9
        $ws.Range($label).Font.Bold = $true
        $ws.Range($label).Font.Color = $cHeader
    }
    foreach ($addr in @("B5:D5","F5:G5","I5:J5","L5:N5")) {
        $ws.Range($addr).Interior.Color = $cWhite
        $ws.Range($addr).Borders.Color = $cLight
        $ws.Range($addr).Borders.LineStyle = 1
        $ws.Range($addr).Font.Name = "Aptos"
        $ws.Range($addr).Font.Size = 10
        $ws.Range($addr).Font.Bold = $true
        $ws.Range($addr).VerticalAlignment = -4108
    }

    $states = @("TODOS","VENCIDO","PROXIMO","VIGENTE","SIN REGISTRO","SIN REFERENCIA","INOPERATIVO")
    $ui.Range("N1:N20").ClearContents() | Out-Null
    for ($i = 0; $i -lt $states.Count; $i++) { $ui.Cells.Item($i + 1, 14).Value2 = $states[$i] }
    try { $wb.Names.Item("lstFichaEstados").Delete() } catch {}
    $wb.Names.Add("lstFichaEstados", "='UI Listas'!`$N`$1:`$N`$7") | Out-Null

    $componentOptions = New-Object System.Collections.Generic.List[string]
    $catalog = $null
    foreach ($sheet in $wb.Worksheets) {
        try {
            $catalog = $sheet.ListObjects.Item("tblFichaCompCatalogo")
            if ($catalog -ne $null) { break }
        } catch {}
    }
    if ($catalog -ne $null -and $catalog.DataBodyRange -ne $null) {
        $optionIndex = 0
        foreach ($column in $catalog.ListColumns) {
            if (([string]$column.Name).Trim().ToUpperInvariant() -eq "OPCION") {
                $optionIndex = $column.Index
                break
            }
        }
        if ($optionIndex -gt 0) {
            foreach ($row in $catalog.DataBodyRange.Rows) {
                $option = ([string]$row.Cells.Item(1, $optionIndex).Value2).Trim()
                if ($option -and -not $componentOptions.Contains($option)) {
                    $componentOptions.Add($option)
                }
            }
        }
    }
    if ($componentOptions.Count -eq 0) {
        $lastFallback = $ui.Cells.Item($ui.Rows.Count, 4).End(-4162).Row
        for ($rowIndex = 1; $rowIndex -le $lastFallback; $rowIndex++) {
            $option = ([string]$ui.Cells.Item($rowIndex, 4).Value2).Trim()
            if ($option -and -not $componentOptions.Contains($option)) {
                $componentOptions.Add($option)
            }
        }
    }
    $ui.Range("P1:P2000").ClearContents() | Out-Null
    for ($optionIndex = 0; $optionIndex -lt $componentOptions.Count; $optionIndex++) {
        $ui.Cells.Item($optionIndex + 1, 16).Value2 = $componentOptions[$optionIndex]
    }
    if ($componentOptions.Count -eq 0) {
        $ui.Range("P1").Value2 = "Sin componentes"
        $componentListLastRow = 1
    } else {
        $componentListLastRow = $componentOptions.Count
    }
    try { $wb.Names.Item("lstFichaComponentes").Delete() } catch {}
    $wb.Names.Add("lstFichaComponentes", ("='UI Listas'!`$P`$1:`$P`$" + $componentListLastRow)) | Out-Null
    if ($currentComponent -and $componentOptions.Contains($currentComponent)) {
        $ws.Range("B5").Value2 = $currentComponent
    } elseif ($componentOptions.Count -gt 0) {
        $ws.Range("B5").Value2 = $componentOptions[0]
    }

    $validations = @(
        @($ws.Range("B5"), "=lstFichaComponentes"),
        @($ws.Range("F5"), "=lstV5Familias"),
        @($ws.Range("I5"), "=lstFichaEstados"),
        @($ws.Range("L5"), "=lstV5Sistemas")
    )
    foreach ($item in $validations) {
        try { $item[0].Validation.Delete() | Out-Null } catch {}
        $item[0].Validation.Add(3, 1, 1, $item[1]) | Out-Null
        $item[0].Validation.InCellDropdown = $true
        $item[0].Validation.IgnoreBlank = $true
    }

    $cards = @(
        @("A7:B9", "A7", "A8", $cDark),
        @("C7:E9", "C7", "C8", $cRed),
        @("F7:H9", "F7", "F8", $cOrange),
        @("I7:K9", "I7", "I8", $cGreen),
        @("L7:N9", "L7", "L8", $cGray),
        @("O7:P9", "O7", "O8", $cBlueGray),
        @("Q7:R9", "Q7", "Q8", $cInactive)
    )
    foreach ($card in $cards) {
        $ws.Range($card[0]).Interior.Color = $cWhite
        $ws.Range($card[0]).Borders.Color = $cLight
        $ws.Range($card[0]).Borders.LineStyle = 1
        $ws.Range($card[1]).Font.Name = "Aptos"
        $ws.Range($card[1]).Font.Size = 9
        $ws.Range($card[1]).Font.Bold = $true
        $ws.Range($card[1]).HorizontalAlignment = -4108
        $ws.Range($card[2]).Font.Name = "Aptos Display"
        $ws.Range($card[2]).Font.Size = 18
        $ws.Range($card[2]).Font.Bold = $true
        $ws.Range($card[2]).Font.Color = $card[3]
        $ws.Range($card[2]).HorizontalAlignment = -4108
        $ws.Range($card[2]).VerticalAlignment = -4108
    }
    $ws.Range("A25:S25").Font.Name = "Aptos"
    $ws.Range("A25:S25").Font.Size = 11
    $ws.Range("A25:S25").Font.Bold = $true
    $ws.Range("A25:S25").Font.Color = $cRed
    $ws.Range("A25:S25").Borders.Item(8).Color = $cOrange
    $ws.Range("A25:S25").Borders.Item(8).Weight = 3

    $widths = @(9,18,18,12,10,16,12,14,14,14,14,14,14,15,11,13,12,23,10)
    for ($i = 1; $i -le 19; $i++) { $ws.Columns.Item($i).ColumnWidth = $widths[$i - 1] }
    $ws.Rows.Item(1).RowHeight = 26
    $ws.Rows.Item(2).RowHeight = 20
    $ws.Rows.Item(3).RowHeight = 26
    $ws.Rows.Item(4).RowHeight = 18
    $ws.Rows.Item(5).RowHeight = 24
    $ws.Rows.Item(7).RowHeight = 18
    $ws.Rows.Item(8).RowHeight = 22
    $ws.Rows.Item(9).RowHeight = 22
    $ws.Rows.Item(25).RowHeight = 22
    $ws.Columns("T:X").Hidden = $true
    $ws.Application.ActiveWindow.DisplayGridlines = $false
    $ws.Application.ActiveWindow.FreezePanes = $false
    $ws.Application.ActiveWindow.SplitRow = 0
    $ws.Application.ActiveWindow.SplitColumn = 0
}

function Set-ACComponentSelector($wb) {
    $ui = $wb.Worksheets.Item("UI Listas")
    $ac = $wb.Worksheets.Item("Analisis Componentes")
    $catalog = $null
    foreach ($sheet in $wb.Worksheets) {
        try {
            $catalog = $sheet.ListObjects.Item("tblACComponentCatalogo")
            if ($catalog -ne $null) { break }
        } catch {}
    }

    $options = New-Object System.Collections.Generic.List[string]
    if ($catalog -ne $null -and $catalog.DataBodyRange -ne $null) {
        $optionColumn = $catalog.ListColumns.Item("OPCION").Index
        foreach ($row in $catalog.DataBodyRange.Rows) {
            $value = ([string]$row.Cells.Item(1, $optionColumn).Value2).Trim()
            if ($value -and -not $options.Contains($value)) { $options.Add($value) }
        }
    }

    $ui.Range("Q1:R2000").ClearContents() | Out-Null
    if ($options.Count -eq 0) {
        $ui.Range("Q1").Value2 = "Sin componentes"
        $lastRow = 1
    } else {
        # El catalogo es pequeno. La escritura directa evita que el binder COM
        # intente convertir object[,] a String en algunas versiones de Excel.
        for ($i = 0; $i -lt $options.Count; $i++) { $ui.Cells.Item($i + 1, 17).Value2 = [string]$options[$i] }
        $lastRow = $options.Count
    }
    $ui.Range("R1").Value2 = "TODOS"
    $ui.Range("R2").Value2 = "NUEVO"
    $ui.Range("R3").Value2 = "REPARADO"
    try { $wb.Names.Item("lstACComponentes").Delete() } catch {}
    try { $wb.Names.Item("lstACCondiciones").Delete() } catch {}
    $wb.Names.Add("lstACComponentes", ("='UI Listas'!`$Q`$1:`$Q`$" + $lastRow)) | Out-Null
    $wb.Names.Add("lstACCondiciones", "='UI Listas'!`$R`$1:`$R`$3") | Out-Null
    foreach ($address in @("A5", "E5")) {
        try { $ac.Range($address).Validation.Delete() | Out-Null } catch {}
    }
    $ac.Range("A5").Validation.Add(3, 1, 1, "=lstACComponentes") | Out-Null
    $ac.Range("E5").Validation.Add(3, 1, 1, "=lstACCondiciones") | Out-Null
    $ac.Range("A5").Validation.InCellDropdown = $true
    $ac.Range("A5").Validation.IgnoreBlank = $true
    $ac.Range("E5").Validation.InCellDropdown = $true
    $ac.Range("E5").Validation.IgnoreBlank = $true
    if (-not ([string]$ac.Range("E5").Value2).Trim()) { $ac.Range("E5").Value2 = "TODOS" }
}

function Get-ProjectionDimensionValues($wb, [string]$columnName) {
    $values = @{}
    foreach ($sheetName in @("Preventivos Proyectados", "Demanda Historica")) {
        $ws = $wb.Worksheets.Item($sheetName)
        foreach ($lo in $ws.ListObjects) {
            $column = $null
            try { $column = $lo.ListColumns.Item($columnName) } catch {}
            if ($null -eq $column -or $null -eq $column.DataBodyRange) { continue }
            $range = $column.DataBodyRange
            $data = $range.Value2
            if ($range.Cells.Count -eq 1) {
                $value = ([string]$data).Trim()
                if ($value) { $values[$value] = $value }
            } else {
                for ($i = 1; $i -le $range.Rows.Count; $i++) {
                    $value = ([string]$data[$i, 1]).Trim()
                    if ($value) { $values[$value] = $value }
                }
            }
        }
    }
    return @($values.Values | Sort-Object)
}

function Set-ProjectionNamedList($wb, $ui, [string]$columnLetter, [string]$name, [object[]]$values) {
    $ui.Range("${columnLetter}:$columnLetter").ClearContents()
    $ui.Range("${columnLetter}1").Value2 = $name
    for ($index = 0; $index -lt $values.Count; $index++) {
        $ui.Range("${columnLetter}" + ($index + 2)).Value2 = [string]$values[$index]
    }
    $lastRow = [Math]::Max(2, $values.Count + 1)
    try { $wb.Names.Item($name).Delete() } catch {}
    $refersTo = "='UI Listas'!" + '$' + $columnLetter + '$2:' + '$' + $columnLetter + '$' + $lastRow
    $wb.Names.Add($name, $refersTo) | Out-Null
}

function Set-ProjectionLists($wb) {
    $ui = $wb.Worksheets.Item("UI Listas")
    Set-ProjectionNamedList $wb $ui "U" "lstProyHorizontes" @("30 DIAS", "60 DIAS", "90 DIAS", "180 DIAS", "PERSONALIZADO")
    Set-ProjectionNamedList $wb $ui "V" "lstProyFamilias" (@("TODOS") + @(Get-ProjectionDimensionValues $wb "FAMILIA"))
    Set-ProjectionNamedList $wb $ui "W" "lstProySistemas" (@("TODOS") + @(Get-ProjectionDimensionValues $wb "SISTEMA"))
    Set-ProjectionNamedList $wb $ui "X" "lstProyComponentes" (@("TODOS") + @(Get-ProjectionDimensionValues $wb "COMPONENTE"))
    Set-ProjectionNamedList $wb $ui "Y" "lstProyUnidades" (@("TODOS") + @(Get-ProjectionDimensionValues $wb "UNIDAD"))
    Set-ProjectionNamedList $wb $ui "Z" "lstProyFuentes" @("TODOS", "PREVENTIVA", "HISTORICA")
    Set-ProjectionNamedList $wb $ui "AA" "lstProyMetricas" @("COSTO", "EVENTOS", "CANTIDAD")

    $ws = $wb.Worksheets.Item("Consulta Proyeccion")
    $validations = @{
        "B3" = "lstProyHorizontes"; "F3" = "lstProyFamilias"; "H3" = "lstProySistemas";
        "J3" = "lstProyComponentes"; "L3" = "lstProyUnidades"; "B5" = "lstProyFuentes";
        "D5" = "lstProyMetricas"
    }
    foreach ($address in $validations.Keys) {
        try { $ws.Range($address).Validation.Delete() | Out-Null } catch {}
        $ws.Range($address).Validation.Add(3, 1, 1, "=" + $validations[$address]) | Out-Null
        $ws.Range($address).Validation.InCellDropdown = $true
        $ws.Range($address).Validation.IgnoreBlank = $true
    }
}

function Get-SRDimensionValues($wb, [string]$columnName) {
    $values = @{}
    $lo = $null
    try { $lo = $wb.Worksheets.Item("SR Listas").ListObjects.Item("tblSRListas") } catch {}
    if ($null -eq $lo -or $null -eq $lo.DataBodyRange) { return @() }
    $column = $null
    try { $column = $lo.ListColumns.Item($columnName) } catch {}
    if ($null -eq $column -or $null -eq $column.DataBodyRange) { return @() }
    $range = $column.DataBodyRange
    $data = $range.Value2
    if ($range.Cells.Count -eq 1) {
        $value = ([string]$data).Trim()
        if ($value) { $values[$value] = $value }
    } else {
        for ($i = 1; $i -le $range.Rows.Count; $i++) {
            $value = ([string]$data[$i, 1]).Trim()
            if ($value) { $values[$value] = $value }
        }
    }
    return @($values.Values | Sort-Object)
}

function Set-SRLists($wb) {
    $ui = $wb.Worksheets.Item("UI Listas")
    Set-ProjectionNamedList $wb $ui "AB" "lstSRPadrones" (@("TODOS") + @(Get-SRDimensionValues $wb "PADRON"))
    Set-ProjectionNamedList $wb $ui "AC" "lstSRComponentesVista" (@("TODOS") + @(Get-SRDimensionValues $wb "COMPONENTE"))
    $ws = $wb.Worksheets.Item("Salidas Repetidas")
    $validations = @{ "B3" = "lstSRPadrones"; "D3" = "lstSRComponentesVista" }
    foreach ($address in $validations.Keys) {
        try { $ws.Range($address).Validation.Delete() | Out-Null } catch {}
        $ws.Range($address).Validation.Add(3, 1, 1, "=" + $validations[$address]) | Out-Null
        $ws.Range($address).Validation.InCellDropdown = $true
        $ws.Range($address).Validation.IgnoreBlank = $true
        if (-not ([string]$ws.Range($address).Value2).Trim()) { $ws.Range($address).Value2 = "TODOS" }
    }
    $ws.Range("A3:H3").Font.Name = "Aptos"
    foreach ($label in @("A3", "C3", "E3", "G3")) {
        $ws.Range($label).Font.Bold = $true
        $ws.Range($label).Font.Color = Get-OleColor "#365B70"
    }
    $ws.Range("F3,H3").NumberFormatLocal = "dd/mm/aaaa"
    $ws.Range("A1:X10").Interior.Color = Get-OleColor "#F8F9F5"
    $ws.Range("A1").Font.Name = "Aptos Display"
    $ws.Range("A1").Font.Size = 18
    $ws.Range("A1").Font.Bold = $true
    $ws.Range("A1").Font.Color = Get-OleColor "#B42D1C"
    $ws.Range("A2").ClearContents()
    $ws.Application.ActiveWindow.DisplayGridlines = $false
}

function Style-ProjectionDashboard($wb, $excel) {
    $ws = $wb.Worksheets.Item("Consulta Proyeccion")
    $cBg = Get-OleColor "#F8F9F5"
    $cRed = Get-OleColor "#B42D1C"
    $cHeader = Get-OleColor "#C55427"
    $cWhite = Get-OleColor "#FFFFFF"
    $cLight = Get-OleColor "#D9DEDA"
    $cBlueGray = Get-OleColor "#365B70"
    $ws.ScrollArea = ""
    $ws.Range("A1:AT130").Interior.Color = $cBg
    $ws.Range("A2").ClearContents()
    $ws.Range("A1").Value2 = "Consulta Proyeccion de Repuestos"
    $ws.Range("A1").Font.Name = "Aptos Display"
    $ws.Range("A1").Font.Size = 20
    $ws.Range("A1").Font.Bold = $true
    $ws.Range("A1").Font.Color = $cRed
    foreach ($address in @("A3", "C3", "C4", "E3", "G3", "I3", "K3", "A5", "C5")) {
        $ws.Range($address).Font.Name = "Aptos"
        $ws.Range($address).Font.Bold = $true
        $ws.Range($address).Font.Color = $cBlueGray
    }
    foreach ($address in @("B3", "D3", "D4", "F3", "H3", "J3", "L3", "B5", "D5")) {
        $cell = $ws.Range($address)
        $cell.Interior.Color = $cWhite
        $cell.Borders.LineStyle = 1
        $cell.Borders.Color = $cLight
        $cell.HorizontalAlignment = -4108
        $cell.VerticalAlignment = -4108
    }
    $ws.Range("D3:D4").NumberFormatLocal = "dd/mm/aaaa"
    $ws.Range("A6:V6").Borders.Item(9).Color = $cHeader
    $ws.Range("A6:V6").Borders.Item(9).Weight = 3
    $ws.Rows.Item(1).RowHeight = 28
    $ws.Rows.Item(3).RowHeight = 23
    $ws.Rows.Item(4).RowHeight = 23
    $ws.Rows.Item(5).RowHeight = 23
    $ws.Columns("A:V").ColumnWidth = 11
    $ws.Columns("A").ColumnWidth = 13
    $ws.Columns("B").ColumnWidth = 15
    $ws.Columns("C").ColumnWidth = 13
    $ws.Columns("D").ColumnWidth = 14
    $ws.Columns("E:G").ColumnWidth = 13
    $ws.Columns("H").ColumnWidth = 22
    $ws.Columns("I").ColumnWidth = 13
    $ws.Columns("J").ColumnWidth = 16
    $ws.Columns("K").ColumnWidth = 13
    $ws.Columns("L").ColumnWidth = 28
    $ws.Columns("M").ColumnWidth = 10
    $ws.Columns("W:AT").Hidden = $true
    Set-ProjectionLists $wb
    Ensure-Button $ws "btnProyActualizar" "Actualizar" "N1" "AllinProyeccion_Actualizar" 105 22
    Ensure-Button $ws "btnProyLimpiar" "Limpiar filtros" "Q1" "AllinProyeccion_Limpiar" 110 22
    Ensure-Button $ws "btnProyDemanda" "Ver demanda" "N3" "AllinProyeccion_VerDemanda" 105 22
    Ensure-Button $ws "btnProyPreventivos" "Ver preventivos" "Q3" "AllinProyeccion_VerPreventivos" 110 22
    Ensure-Button $ws "btnProyCodigos" "Ver codigos" "N5" "AllinProyeccion_VerCodigos" 105 22
    Ensure-Button $ws "btnProyCalidad" "Ver calidad" "Q5" "AllinProyeccion_VerCalidad" 110 22
    $ws.Activate() | Out-Null
    try { $excel.ActiveWindow.DisplayGridlines = $false } catch {}
}

function Style-ProjectionSheets($wb) {
    $cBg = Get-OleColor "#F8F9F5"
    $cRed = Get-OleColor "#B42D1C"
    $cHeader = Get-OleColor "#C55427"
    $cWhite = Get-OleColor "#FFFFFF"
    $cLight = Get-OleColor "#D9DEDA"
    $cGray = Get-OleColor "#66706F"
    $sheets = @("Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia")
    foreach ($name in $sheets) {
        $ws = $wb.Worksheets.Item($name)
        $ws.ScrollArea = ""
        $ws.Range("A2").ClearContents()
        $ws.Range("A1:V2").Interior.Color = $cBg
        $ws.Range("A1").Font.Name = "Aptos Display"
        $ws.Range("A1").Font.Size = 18
        $ws.Range("A1").Font.Bold = $true
        $ws.Range("A1").Font.Color = $cRed
        foreach ($lo in $ws.ListObjects) {
            try { $lo.TableStyle = "" } catch {}
            $lo.HeaderRowRange.Interior.Color = $cHeader
            $lo.HeaderRowRange.Font.Color = $cWhite
            $lo.HeaderRowRange.Font.Bold = $true
            $lo.HeaderRowRange.WrapText = $true
            $lo.HeaderRowRange.RowHeight = 32
            if ($null -ne $lo.DataBodyRange) {
                if ($lo.ListRows.Count -le 5000) {
                    $lo.Range.Borders.LineStyle = 1
                    $lo.Range.Borders.Color = $cLight
                    $lo.DataBodyRange.Interior.Color = $cWhite
                    $lo.DataBodyRange.Font.Size = 9
                    $lo.DataBodyRange.VerticalAlignment = -4108
                }
            }
            foreach ($column in $lo.ListColumns) {
                $header = ([string]$column.Name).ToUpperInvariant()
                if ($null -eq $column.DataBodyRange) { continue }
                if ($header -like "*FECHA*") { $column.DataBodyRange.NumberFormatLocal = "dd/mm/aaaa" }
                elseif ($header -like "*COBERTURA*PCT*") { $column.DataBodyRange.NumberFormatLocal = "0,0%" }
                elseif (($header -match '^COSTO_' -and $header -ne "COSTO_ESTIMABLE") -or $header -eq "PRECIO_REFERENCIAL" -or $header -eq "PRECIO_MEDIANO_CODIGOS") {
                    $column.DataBodyRange.NumberFormatLocal = '"S/ " #.##0,00'
                }
                elseif ($header -eq "CANTIDAD_PREPARAR") { $column.DataBodyRange.NumberFormatLocal = "#.##0,0" }
                elseif ($header -match '^EVENTOS_(VALIDOS|HISTORICOS|PREVENTIVOS_90D)$' -or $header -match '^(PADRONES|PADRONES_EVENTOS|FAMILIAS_EVENTOS)$') {
                    $column.DataBodyRange.NumberFormatLocal = "#.##0"
                }
                elseif ($header -like "EVENTOS_PROY*" -or $header -like "EVENTOS_CON_PRECIO" -or $header -like "EVENTOS_SIN_PRECIO") {
                    $column.DataBodyRange.NumberFormatLocal = "#.##0,0000"
                }
                elseif ($header -like "*DEMANDA*" -or $header -like "*TASA*" -or $header -like "MEDIANA_CANTIDAD" -or $header -eq "CANTIDAD") {
                    $column.DataBodyRange.NumberFormatLocal = "#.##0,0000"
                }
                elseif ($header -like "*KM*") { $column.DataBodyRange.NumberFormatLocal = "#.##0,00" }
            }
        }
        $ws.UsedRange.Columns.ColumnWidth = 14
        foreach ($lo in $ws.ListObjects) {
            foreach ($column in $lo.ListColumns) {
                $header = ([string]$column.Name).ToUpperInvariant()
                if ($header -like "*DESCRIPCION*" -or $header -like "*OBSERVACION*" -or $header -like "*DETALLE*" -or $header -like "*ACCION*") {
                    $column.Range.ColumnWidth = 38
                } elseif ($header -like "*COMPONENTE*" -or $header -like "*FAMILIA*" -or $header -like "*FUENTE*") {
                    $column.Range.ColumnWidth = 24
                } elseif ($header -like "*COSTO*" -or $header -like "*PRECIO*") {
                    $column.Range.ColumnWidth = 16
                }
            }
        }
    }

    $projectionGroups = @{
        "Demanda Componentes" = @(
            @("A4:D4", "Identificacion"), @("E4:H4", "Demanda proyectada"),
            @("I4:L4", "Programacion preventiva"), @("M4:R4", "Sustento historico"),
            @("S4:U4", "Eventos proyectados"), @("V4:AB4", "Costos estimados")
        )
        "Preventivos Proyectados" = @(
            @("A4:L4", "Identificacion y programacion"), @("M4:N4", "Promedio utilizado"),
            @("O4:V4", "Repuesto proyectado"), @("W4:AC4", "Calidad y costo"),
            @("AD4:AJ4", "Resolucion de codigo nuevo")
        )
    }
    foreach ($sheetName in $projectionGroups.Keys) {
        $ws = $wb.Worksheets.Item($sheetName)
        foreach ($group in $projectionGroups[$sheetName]) {
            $range = $ws.Range($group[0])
            if (-not $range.MergeCells) { $range.Merge() | Out-Null }
            $range.Value2 = $group[1]
            $range.Interior.Color = $cRed
            $range.Font.Name = "Aptos Display"
            $range.Font.Size = 11
            $range.Font.Bold = $true
            $range.Font.Color = $cWhite
            $range.HorizontalAlignment = -4108
            $range.VerticalAlignment = -4108
            $range.Borders.LineStyle = 1
            $range.Borders.Color = $cWhite
            $range.Borders(7).Weight = 2
            $range.Borders(10).Weight = 2
        }
        $ws.Rows.Item(4).RowHeight = 22
    }
}

function Apply-FinalPolish([string]$path, [string]$scope = "COMPLETO", [string]$outputFileName = "") {
    $excel = $null
    $wb = $null
    $excelProcessId = 0
    try {
        $excel = New-Object -ComObject Excel.Application
        $excelProcessId = Get-ExcelProcessId $excel
        $excel.Visible = $false
        $excel.DisplayAlerts = $false
        $excel.EnableEvents = $false
        $excel.ScreenUpdating = $false
        $excel.AutomationSecurity = 1
        $wb = $excel.Workbooks.Open($path)
        try { $excel.Calculation = -4135 } catch {}

        if (Test-Path -LiteralPath $latestModule) {
            try {
                $old = $wb.VBProject.VBComponents.Item("modAllinV5Final")
                $wb.VBProject.VBComponents.Remove($old)
            } catch {}
            $wb.VBProject.VBComponents.Import($latestModule) | Out-Null
        }

        # El modulo funcional invoca la capa visual al terminar cada refresco.
        # Instalarla antes de ejecutar cualquier macro evita referencias ausentes
        # y mantiene una sola fuente de presentacion para el flujo completo.
        $profilesToInstall = if ($scope -eq "COMPLETO") {
            @("FICHA", "ANALISIS", "PREVENTIVOS", "PROYECCION")
        } else {
            @($scope)
        }
        foreach ($visualProfile in $profilesToInstall) {
            Apply-AllinVisualLayer -Workbook $wb -Excel $excel -Profile $visualProfile -InstallVba -SkipVisualMacro -SkipVisibility -SkipActiveSheet
        }

        $visibleSheets = switch ($scope) {
            "FICHA" { @("Ficha Preventivo", "Ficha Componente", "Salidas", "Pendientes de Clasificar") }
            "ANALISIS" { @("Analisis General", "Analisis Componentes", "Salidas Repetidas") }
            "PREVENTIVOS" { @("Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia", "Historial Preventivos", "Pendientes Verificacion") }
            "PROYECCION" { @("Consulta Proyeccion", "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia") }
            default { @("Ficha Preventivo", "Ficha Componente", "Analisis General", "Analisis Componentes", "Salidas Repetidas", "Salidas", "Pendientes de Clasificar", "Consulta Proyeccion", "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia") }
        }
        foreach ($ws in $wb.Worksheets) {
            if ($visibleSheets -contains $ws.Name) { $ws.Visible = -1 } else { $ws.Visible = 0 }
        }

        if ($outputFileName) {
            $profileCode = switch ($scope) {
                "FICHA" { "FICHA_REPUESTOS" }
                "ANALISIS" { "ANALISIS_REPUESTOS" }
                "PREVENTIVOS" { "SEGUIMIENTO_PREVENTIVOS" }
                "PROYECCION" { "PROYECCION_REPUESTOS" }
                default { "BASE_COMUN" }
            }
            Set-ControlMetadata $wb $profileCode $outputFileName
        }

        if ($scope -in @("COMPLETO", "FICHA")) {
        $fp = $wb.Worksheets.Item("Ficha Preventivo")
        $fp.Activate() | Out-Null
        $excel.ActiveWindow.FreezePanes = $false
        $excel.ActiveWindow.SplitRow = 0
        $excel.ActiveWindow.SplitColumn = 0

        Style-FichaPreventivo $wb
        Ensure-Button $fp "btnFichaPrevActualizar" "Actualizar ficha" "E4" "AllinFicha_ActualizarPadron" 110 22
        Ensure-Button $fp "btnFichaPrevComponente" "Ver por componente" "G4" "AllinFicha_IrComponente" 125 22
        Ensure-Button $fp "btnFichaPrevAplicar" "Aplicar filtros" "J36" "AllinFicha_ActualizarPadron" 105 22
        Ensure-Button $fp "btnFichaPrevLimpiar" "Limpiar filtros" "L36" "AllinFicha_LimpiarFiltros" 105 22
        try { $excel.Run("'" + $wb.Name + "'!AllinFicha_ActualizarPadron") } catch {
            throw "No se pudo construir la Ficha Preventivo: $($_.Exception.Message)"
        }

        $pend = $wb.Worksheets.Item("Pendientes de Clasificar")
        foreach ($lo in $pend.ListObjects) {
            for ($i = $lo.ListColumns.Count; $i -ge 1; $i--) {
                if (([string]$lo.ListColumns.Item($i).Name).Trim().ToUpperInvariant() -eq "PADRONES") {
                    $lo.ListColumns.Item($i).Delete()
                }
            }
        }
        }

        if ($scope -in @("COMPLETO", "ANALISIS")) {
        $ag = $wb.Worksheets.Item("Analisis General")
        $ac = $wb.Worksheets.Item("Analisis Componentes")
        $sr = $wb.Worksheets.Item("Salidas Repetidas")
        Set-ACComponentSelector $wb
        Delete-ShapeIfExists $ac "btnV5ACFicha"

        AutoFit-VisibleSheets $wb

        $ac.Range("A2").ClearContents() | Out-Null
        $ac.Range("A:W").EntireColumn.Hidden = $false
        $ac.Range("X:AC").EntireColumn.Hidden = $true
        try {
            $ac.Activate() | Out-Null
            $excel.ActiveWindow.FreezePanes = $false
            $excel.ActiveWindow.SplitRow = 0
            $excel.ActiveWindow.SplitColumn = 0
        } catch {}
        Delete-ShapeIfExists $ac "btnV5ACRec"
        Delete-ShapeIfExists $ac "btnV5ACRecFull"

        Ensure-Button $sr "btnV5SRAplicar" "Actualizar" "J1" "AllinSalidasRepetidas_AplicarFiltros"
        Ensure-Button $sr "btnV5SRLimpiar" "Limpiar filtros" "L1" "AllinSalidasRepetidas_LimpiarFiltros"
        Ensure-Button $sr "btnV5SRCompleto" "Ver completo" "N1" "AllinSalidasRepetidas_VerCompleto"
        $sr.Range("A:P").EntireColumn.Hidden = $false
        $sr.Range("Q:U").EntireColumn.Hidden = $true
        $sr.Columns.Item(1).ColumnWidth = 9; $sr.Columns.Item(2).ColumnWidth = 25; $sr.Columns.Item(3).ColumnWidth = 22
        $sr.Columns.Item(4).ColumnWidth = 23; $sr.Columns.Item(5).ColumnWidth = 24; $sr.Columns.Item(6).ColumnWidth = 20
        $sr.Columns.Item(7).ColumnWidth = 14; $sr.Columns.Item(8).ColumnWidth = 20; $sr.Columns.Item(9).ColumnWidth = 38
        $sr.Columns.Item(10).ColumnWidth = 16; $sr.Columns.Item(11).ColumnWidth = 18; $sr.Columns.Item(12).ColumnWidth = 22
        $sr.Columns.Item(13).ColumnWidth = 18; $sr.Columns.Item(14).ColumnWidth = 30; $sr.Columns.Item(15).ColumnWidth = 15
        $sr.Columns.Item(16).ColumnWidth = 44
        try {
            $sr.Activate() | Out-Null
            $excel.ActiveWindow.FreezePanes = $false
            $excel.ActiveWindow.SplitRow = 0
            $excel.ActiveWindow.SplitColumn = 0
        } catch {}
        if (-not ([string]$sr.Range("A10").Value2).Trim()) {
            try { $excel.Run("'" + $wb.Name + "'!AllinSalidasRepetidas_AplicarFiltros") } catch {
                throw "No se pudo construir Salidas Repetidas: $($_.Exception.Message)"
            }
        }
        Set-AllinAnalysisButtons $wb
        }

        if ($scope -in @("COMPLETO", "FICHA")) {
        Style-FichaComponente $wb
        $fc = $wb.Worksheets.Item("Ficha Componente")
        Ensure-Button $fc "btnFichaCompActualizar" "Actualizar ficha" "O3" "AllinFichaComponente_Actualizar" 108 22
        Ensure-Button $fc "btnFichaCompLimpiar" "Limpiar filtros" "Q3" "AllinFichaComponente_Limpiar" 94 22
        # La ficha por componente solo se inicializa cuando existe una seleccion.
        # Ejecutarla vacia abre un MsgBox informativo y bloquea automatizaciones.
        if (-not [string]::IsNullOrWhiteSpace([string]$fc.Range("B5").Value2)) {
            try { $excel.Run("'" + $wb.Name + "'!AllinFichaComponente_Actualizar") } catch {
                throw "No se pudo construir la Ficha Componente: $($_.Exception.Message)"
            }
        }
        }

        if ($scope -in @("COMPLETO", "PROYECCION")) {
        Style-ProjectionSheets $wb
        Style-ProjectionDashboard $wb $excel
        try { $excel.Run("'" + $wb.Name + "'!AllinProyeccion_Actualizar") } catch {
            throw "No se pudo construir Consulta Proyeccion: $($_.Exception.Message)"
        }
        }

        if ($scope -eq "PREVENTIVOS") {
            Style-PreventiveTrackingProfile $wb $excel
        }

        if ($scope -eq "COMPLETO") {
            foreach ($visualProfile in @("FICHA", "ANALISIS", "PREVENTIVOS", "PROYECCION")) {
                Apply-AllinVisualLayer -Workbook $wb -Excel $excel -Profile $visualProfile -SkipVisibility -SkipActiveSheet
            }
        } else {
            Apply-AllinVisualLayer -Workbook $wb -Excel $excel -Profile $scope
        }

        $activeSheet = switch ($scope) {
            "ANALISIS" { "Analisis General" }
            "PREVENTIVOS" { "Resumen Preventivos" }
            "PROYECCION" { "Consulta Proyeccion" }
            default { "Ficha Preventivo" }
        }
        $wb.Worksheets.Item($activeSheet).Activate() | Out-Null
        if ($scope -eq "FICHA" -or $scope -eq "COMPLETO") { $excel.ActiveWindow.Zoom = 65 }
        try { $wb.ForceFullCalculation = $false } catch {}
        try { $wb.FullCalculationOnLoad = $false } catch {}
        try { $wb.CalculateBeforeSave = $false } catch {}
        try { $excel.Calculation = -4105 } catch {}
        $wb.Save()
        $wb.Close($false)
        $wb = $null
    } finally {
        if ($wb -ne $null) { try { $wb.Close($false) | Out-Null } catch {} }
        if ($excel -ne $null) {
            try { $excel.Quit() } catch {}
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) } catch {}
        }
        [GC]::Collect()
        [GC]::WaitForPendingFinalizers()
        Stop-OwnExcelProcess $excelProcessId
    }
}

if ($env:ALLIN_FINAL_POLISH_ONLY -eq "1") {
    try {
        Write-Step "Aplicando solamente ajustes finales"
        Apply-FinalPolish $target
        Write-Host ""
        Write-Host "OK. Ajustes finales aplicados:"
        Write-Host $target
        exit 0
    } catch {
        Write-Host ""
        Write-Host "ERROR aplicando ajustes finales:"
        Write-Host $_.Exception.Message
        Write-Host $_.InvocationInfo.PositionMessage
        Write-Host $_.ScriptStackTrace
        exit 1
    }
}

if ($env:ALLIN_PROFILE_ONLY_SOURCE -and $env:ALLIN_PROFILE_ONLY_TARGET -and $env:ALLIN_PROFILE_ONLY_NAME) {
    try {
        Copy-Item -LiteralPath $env:ALLIN_PROFILE_ONLY_SOURCE -Destination $env:ALLIN_PROFILE_ONLY_TARGET -Force
        $profileOutputName = if ($env:ALLIN_PROFILE_ONLY_OUTPUT_NAME) { $env:ALLIN_PROFILE_ONLY_OUTPUT_NAME } else { [System.IO.Path]::GetFileName($env:ALLIN_PROFILE_ONLY_TARGET) }
        Set-WorkbookProfile $env:ALLIN_PROFILE_ONLY_TARGET $env:ALLIN_PROFILE_ONLY_NAME $profileOutputName
        Write-Host "OK. Perfil creado: $env:ALLIN_PROFILE_ONLY_TARGET"
        exit 0
    } catch {
        Write-Host "ERROR creando perfil: $($_.Exception.Message)"
        Write-Host $_.InvocationInfo.PositionMessage
        Write-Host $_.ScriptStackTrace
        exit 1
    }
}

try {
    if (-not (Test-Path -LiteralPath $basePath)) { throw "No existe la carpeta de bases: $basePath" }
    if (-not (Test-Path -LiteralPath $generator)) { throw "No existe el generador: $generator" }
    if (-not (Test-Path -LiteralPath $applyV5)) { throw "No existe el aplicador V5: $applyV5" }

    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    Remove-Item -LiteralPath $tempXlsx, $tempXlsm, $tempFullXlsm, $tempFichaXlsm, $tempAnalisisXlsm, $tempPreventivosXlsm, $tempProyeccionXlsm -Force -ErrorAction SilentlyContinue

    $env:ALLIN_RUN_VERSION = if ($env:ALLIN_RUN_VERSION) { $env:ALLIN_RUN_VERSION } else { "ALLIN-" + (Get-Date -Format "yyyyMMdd-HHmmss") }
    $env:ALLIN_RUN_TIMESTAMP = if ($env:ALLIN_RUN_TIMESTAMP) { $env:ALLIN_RUN_TIMESTAMP } else { (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss") }
    $env:ALLIN_BUILD_SCOPE = $Modo
    Add-Content -LiteralPath $trace -Value ((Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "`tModo solicitado`tINICIO`t0`t" + $Modo) -Encoding UTF8

    if ($isPartialMode) {
        $totalTimer = [System.Diagnostics.Stopwatch]::StartNew()
        $config = $modeConfig[$Modo]
        $selectedTarget = [string]$config.Target
        $selectedTemp = [string]$config.Temp
        Assert-TargetAvailable $selectedTarget

        Write-Step "1/6 Cargando fuentes y calculando solamente $Modo"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        if ($env:ALLIN_PREBUILT_XLSX -and (Test-Path -LiteralPath $env:ALLIN_PREBUILT_XLSX)) {
            Copy-Item -LiteralPath $env:ALLIN_PREBUILT_XLSX -Destination $tempXlsx -Force
            Write-Step "Datos parciales preconstruidos reutilizados para QA"
        } else {
            $python = Get-PythonExe
            $env:ALLIN_BASE_PATH = $basePath
            $env:ALLIN_OUTPUT_XLSX = $tempXlsx
            $env:ALLIN_TRACE_PATH = $trace
            & $python $generator
            if ($LASTEXITCODE -ne 0) { throw "Fallo el generador Python para el modo $Modo." }
        }
        Write-Performance "Calculo parcial $Modo" $stepTimer

        Write-Step "2/6 Preparando XLSM del perfil"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        Convert-XlsxToXlsm $tempXlsx $tempXlsm
        Write-Performance "Conversion XLSX a XLSM" $stepTimer

        Write-Step "3/6 Aplicando VBA, diseno e inicializacion en una sesion de Excel"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        if ($Modo -eq "ANALISIS") {
            $env:ALLIN_SOURCE_XLSM = $tempXlsm
            $env:ALLIN_TARGET_XLSM = $selectedTemp
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $applyV5
            if ($LASTEXITCODE -ne 0) { throw "Fallo el aplicador V5 para ANALISIS." }
        } else {
            Copy-Item -LiteralPath $tempXlsm -Destination $selectedTemp -Force
            Apply-FinalPolish $selectedTemp $Modo ([System.IO.Path]::GetFileName($selectedTarget))
        }
        Write-Performance "Excel VBA y diseno $Modo" $stepTimer

        Write-Step "4/6 Validando paquete macro-enabled"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        Assert-XlsmPackage $selectedTemp
        Write-Performance "Validacion $Modo" $stepTimer

        Write-Step "5/6 Respaldando y publicando solamente $([System.IO.Path]::GetFileName($selectedTarget))"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        $backupDir = Join-Path $system ("Respaldos\" + $Modo + "_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
        Backup-ExistingTarget $selectedTarget $backupDir
        Move-Item -LiteralPath $selectedTemp -Destination $selectedTarget -Force
        Write-Performance "Publicacion $Modo" $stepTimer

        Write-Step "6/6 Limpiando temporales del modo"
        Remove-Item -LiteralPath $tempXlsx, $tempXlsm -Force -ErrorAction SilentlyContinue
        Write-Performance "Tiempo total $Modo" $totalTimer
        Write-Host ""
        Write-Host "OK. Se actualizo unicamente:"
        Write-Host $selectedTarget
        Write-Host "Los otros tres archivos no fueron modificados."
        Write-Host "Log: $trace"
        exit 0
    }

    $stepTotal = if ($splitMode) { 7 } else { 5 }
    Write-Step "1/$stepTotal Leyendo bases una sola vez y recalculando datos"
    $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
    if ($env:ALLIN_PREBUILT_XLSX -and (Test-Path -LiteralPath $env:ALLIN_PREBUILT_XLSX)) {
        Copy-Item -LiteralPath $env:ALLIN_PREBUILT_XLSX -Destination $tempXlsx -Force
        Write-Step "Datos recalculados reutilizados para validacion"
    } else {
        $python = Get-PythonExe
        $env:ALLIN_BASE_PATH = $basePath
        $env:ALLIN_OUTPUT_XLSX = $tempXlsx
        $env:ALLIN_TRACE_PATH = $trace
        & $python $generator
        if ($LASTEXITCODE -ne 0) { throw "Fallo el generador Python." }
    }
    Write-Performance "Generador Python" $stepTimer

    Write-Step "2/$stepTotal Preparando archivo macro-enabled comun"
    $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
    Convert-XlsxToXlsm $tempXlsx $tempXlsm
    Write-Performance "Conversion XLSX a XLSM" $stepTimer

    if ($splitMode) {
        Write-Step "3/7 Aplicando estructura visual comun"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        $env:ALLIN_SOURCE_XLSM = $tempXlsm
        $env:ALLIN_TARGET_XLSM = $tempFullXlsm
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $applyV5
        if ($LASTEXITCODE -ne 0) { throw "Fallo el aplicador V5." }
        Write-Performance "Aplicador visual V5" $stepTimer

        Write-Step "4/7 Aplicando ajustes finales comunes"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        Apply-FinalPolish $tempFullXlsm
        Write-Performance "Ajustes finales comunes" $stepTimer

        Write-Step "5/7 Creando perfiles Ficha, Analisis, Seguimiento y Proyeccion"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        New-WorkbookProfileIsolated $tempFullXlsm $tempFichaXlsm "FICHA_REPUESTOS" ([System.IO.Path]::GetFileName($fichaTarget))
        New-WorkbookProfileIsolated $tempFullXlsm $tempAnalisisXlsm "ANALISIS_REPUESTOS" ([System.IO.Path]::GetFileName($analisisTarget))
        New-WorkbookProfileIsolated $tempFullXlsm $tempPreventivosXlsm "SEGUIMIENTO_PREVENTIVOS" ([System.IO.Path]::GetFileName($preventivosTarget))
        New-WorkbookProfileIsolated $tempFullXlsm $tempProyeccionXlsm "PROYECCION_REPUESTOS" ([System.IO.Path]::GetFileName($proyeccionTarget))
        Write-Performance "Creacion de cuatro perfiles" $stepTimer

        Write-Step "6/7 Publicando los cuatro archivos con la misma version"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        Assert-TargetAvailable $fichaTarget
        Assert-TargetAvailable $analisisTarget
        Assert-TargetAvailable $preventivosTarget
        Assert-TargetAvailable $proyeccionTarget
        $backupDir = Join-Path $system ("Respaldos\Perfiles_Allin_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
        Backup-ExistingTarget $fichaTarget $backupDir
        Backup-ExistingTarget $analisisTarget $backupDir
        Backup-ExistingTarget $preventivosTarget $backupDir
        Backup-ExistingTarget $proyeccionTarget $backupDir
        Move-Item -LiteralPath $tempFichaXlsm -Destination $fichaTarget -Force
        Move-Item -LiteralPath $tempAnalisisXlsm -Destination $analisisTarget -Force
        Move-Item -LiteralPath $tempPreventivosXlsm -Destination $preventivosTarget -Force
        Move-Item -LiteralPath $tempProyeccionXlsm -Destination $proyeccionTarget -Force
        Write-Performance "Publicacion de perfiles" $stepTimer

        Write-Step "7/7 Limpiando temporales"
        Remove-Item -LiteralPath $tempXlsx, $tempXlsm, $tempFullXlsm -Force -ErrorAction SilentlyContinue
    } else {
        Write-Step "3/5 Aplicando estructura visual V5"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        $env:ALLIN_SOURCE_XLSM = $tempXlsm
        $env:ALLIN_TARGET_XLSM = $target
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $applyV5
        if ($LASTEXITCODE -ne 0) { throw "Fallo el aplicador V5." }
        Write-Performance "Aplicador visual V5" $stepTimer

        Write-Step "4/5 Aplicando ajustes finales"
        $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()
        Apply-FinalPolish $target
        Write-Performance "Ajustes finales" $stepTimer

        Write-Step "5/5 Limpiando temporales"
        Remove-Item -LiteralPath $tempXlsx, $tempXlsm -Force -ErrorAction SilentlyContinue
    }

    Get-CimInstance Win32_Process -Filter "name='EXCEL.EXE'" |
        Where-Object { $_.CommandLine -like "*-Embedding*" -and $_.CreationDate -ge $runStarted.AddMinutes(-1) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

    Write-Host ""
    if ($splitMode) {
        Write-Host "OK. Archivos actualizados con version $env:ALLIN_RUN_VERSION`:"
        Write-Host $fichaTarget
        Write-Host $analisisTarget
        Write-Host $preventivosTarget
        Write-Host $proyeccionTarget
    } else {
        Write-Host "OK. Ficha actualizada:"
        Write-Host $target
    }
    Write-Host "Log:"
    Write-Host $trace
    exit 0
} catch {
    Write-Host ""
    Write-Host "ERROR actualizando la ficha:"
    Write-Host $_.Exception.Message
    Write-Host $_.InvocationInfo.PositionMessage
    Write-Host $_.ScriptStackTrace
    Write-Host ""
    Write-Host "Cierra Excel si el archivo esta abierto y vuelve a intentar."
    exit 1
}

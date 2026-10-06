param(
    [Parameter(Mandatory = $true)][string]$Ficha,
    [Parameter(Mandatory = $true)][string]$Analisis,
    [Parameter(Mandatory = $true)][string]$Preventivos,
    [Parameter(Mandatory = $true)][string]$Proyeccion
)

$ErrorActionPreference = "Stop"

if (-not ("AllinValidationNative" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class AllinValidationNative {
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
}
"@
}

$profiles = @(
    @{
        Path = $Ficha
        Type = "FICHA_REPUESTOS"
        Visible = @("Ficha Preventivo", "Ficha Componente", "Salidas", "Pendientes de Clasificar")
        Macros = @("AllinFicha_ActualizarPadron", "AllinFichaComponente_Actualizar")
    },
    @{
        Path = $Analisis
        Type = "ANALISIS_REPUESTOS"
        Visible = @("Analisis General", "Analisis Componentes", "Salidas Repetidas")
        Macros = @("AllinGeneral_AplicarFiltros", "AllinComponentes_AplicarFiltros", "AllinSalidasRepetidas_AplicarFiltros")
    },
    @{
        Path = $Preventivos
        Type = "SEGUIMIENTO_PREVENTIVOS"
        Visible = @("Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia", "Historial Preventivos", "Pendientes Verificacion")
        Macros = @()
    },
    @{
        Path = $Proyeccion
        Type = "PROYECCION_REPUESTOS"
        Visible = @("Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia")
        Macros = @()
    }
)

$excel = $null
$excelProcessId = 0
$errors = New-Object System.Collections.Generic.List[string]
$versions = New-Object System.Collections.Generic.List[string]
$cutoffs = New-Object System.Collections.Generic.List[string]
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.AskToUpdateLinks = $false
    $excel.AutomationSecurity = 1
    [uint32]$nativeProcessId = 0
    [void][AllinValidationNative]::GetWindowThreadProcessId([IntPtr]$excel.Hwnd, [ref]$nativeProcessId)
    $excelProcessId = [int]$nativeProcessId

    foreach ($profile in $profiles) {
        if (-not (Test-Path -LiteralPath $profile.Path)) {
            $errors.Add("No existe: $($profile.Path)")
            continue
        }
        $profilePath = (Resolve-Path -LiteralPath $profile.Path).Path
        $wb = $null
        try {
            $wb = $excel.Workbooks.Open($profilePath, 0, $true)
            $visible = @($wb.Worksheets | Where-Object { $_.Visible -eq -1 } | ForEach-Object { $_.Name })
            $missingVisible = @($profile.Visible | Where-Object { $visible -notcontains $_ })
            $unexpectedVisible = @($visible | Where-Object { $profile.Visible -notcontains $_ })
            if ($missingVisible.Count) { $errors.Add("$($wb.Name): faltan visibles $($missingVisible -join ', ')") }
            if ($unexpectedVisible.Count) { $errors.Add("$($wb.Name): visibles inesperadas $($unexpectedVisible -join ', ')") }

            $control = $wb.Worksheets.Item("Control Actualizacion").ListObjects.Item("tblControlActualizacion")
            $typeValue = ""
            $versionValue = ""
            $cutoffValue = ""
            foreach ($row in $control.DataBodyRange.Rows) {
                $field = ([string]$row.Cells.Item(1, 1).Value2).Trim().ToUpperInvariant()
                $value = [string]$row.Cells.Item(1, 2).Value2
                if ($field -eq "TIPO_ARCHIVO") { $typeValue = $value }
                elseif ($field -eq "VERSION_ACTUALIZACION") { $versionValue = $value }
                elseif ($field -eq "FECHA_CORTE") { $cutoffValue = $value }
                }
            if ($typeValue -ne $profile.Type) { $errors.Add("$($wb.Name): TIPO_ARCHIVO=$typeValue") }
            $versions.Add($versionValue)
            $cutoffs.Add($cutoffValue)

            $tableErrors = 0
            foreach ($ws in $wb.Worksheets) {
                if ($ws.ScrollArea) { $errors.Add("$($wb.Name)/$($ws.Name): ScrollArea no vacio") }
                foreach ($lo in $ws.ListObjects) {
                    if ($null -eq $lo.DataBodyRange) { continue }
                    foreach ($spec in @(@(-4123, 16), @(2, 16))) {
                        $found = $null
                        try { $found = $lo.DataBodyRange.SpecialCells($spec[0], $spec[1]) } catch {}
                        if ($null -ne $found) { $tableErrors += $found.Cells.Count }
                    }
                }
            }
            if ($tableErrors) { $errors.Add("$($wb.Name): $tableErrors errores en tablas") }

            foreach ($macro in $profile.Macros) {
                try {
                    $excel.Run("'" + $wb.Name + "'!" + $macro)
                    Write-Output ("MACRO|" + $wb.Name + "|" + $macro + "|OK")
                } catch {
                    $errors.Add("$($wb.Name): macro $macro fallo: $($_.Exception.Message)")
                }
            }

            Write-Output ("LIBRO|" + $wb.Name + "|TIPO=" + $typeValue + "|VERSION=" + $versionValue + "|CORTE=" + $cutoffValue + "|VISIBLES=" + ($visible -join ",") + "|TABLAS_ERROR=" + $tableErrors)
        } finally {
            if ($null -ne $wb) {
                try { $wb.Close($false) | Out-Null } catch {}
                try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($wb) } catch {}
            }
        }
    }
} finally {
    if ($null -ne $excel) {
        try { $excel.Quit() } catch {}
        try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel) } catch {}
    }
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
    if ($excelProcessId -gt 0 -and (Get-Process -Id $excelProcessId -ErrorAction SilentlyContinue)) {
        Stop-Process -Id $excelProcessId -Force -ErrorAction SilentlyContinue
    }
}

if (@($versions | Select-Object -Unique).Count -ne 1) { $errors.Add("Los perfiles no comparten la misma version: $($versions -join ', ')") }
if (@($cutoffs | Select-Object -Unique).Count -ne 1) { $errors.Add("Los perfiles no comparten la misma fecha de corte: $($cutoffs -join ', ')") }

if ($errors.Count) {
    foreach ($error in $errors) { Write-Output ("ERROR|" + $error) }
    exit 1
}
Write-Output "VALIDACION_PERFILES|OK"

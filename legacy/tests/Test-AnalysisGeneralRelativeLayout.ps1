param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $ProjectRoot 'Analisis Repuestos.xlsm'
$qaFile = Join-Path ([IO.Path]::GetTempPath()) ('allin-ag-layout-' + [guid]::NewGuid().ToString('N') + '.xlsm')
$resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$resolvedQa = [IO.Path]::GetFullPath($qaFile)

if (-not $resolvedQa.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
    throw "El archivo QA no pertenece al directorio temporal: $resolvedQa"
}

function Assert-Contained {
    param($Object, $Target, [string]$Name)
    $epsilon = 0.75
    $inside = ($Object.Left -ge ($Target.Left - $epsilon)) -and
              ($Object.Top -ge ($Target.Top - $epsilon)) -and
              (($Object.Left + $Object.Width) -le ($Target.Left + $Target.Width + $epsilon)) -and
              (($Object.Top + $Object.Height) -le ($Target.Top + $Target.Height + $epsilon))
    if (-not $inside) { throw "$Name quedo fuera de su rango relativo." }
}

function Assert-NoOverlap {
    param($First, $Second, [string]$Names)
    $overlap = ($First.Left -lt ($Second.Left + $Second.Width)) -and
               (($First.Left + $First.Width) -gt $Second.Left) -and
               ($First.Top -lt ($Second.Top + $Second.Height)) -and
               (($First.Top + $First.Height) -gt $Second.Top)
    if ($overlap) { throw "Se detecto superposicion: $Names" }
}

function Assert-Button {
    param($Worksheet, [string]$ShapeName, [string]$TargetAddress)
    $shape = $Worksheet.Shapes.Item($ShapeName)
    $target = $Worksheet.Range($TargetAddress)
    try {
        if ($shape.Placement -ne 2) { throw "$ShapeName no usa xlMove. Placement=$($shape.Placement)" }
        Assert-Contained $shape $target $ShapeName
    }
    finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($target)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shape)
    }
}

function Assert-ChartAndButtons {
    param($Worksheet, [string]$ChartName, [string]$ChartTarget, [string[]]$ButtonNames, [string[]]$ButtonTargets)
    $chart = $Worksheet.ChartObjects($ChartName)
    $target = $Worksheet.Range($ChartTarget)
    try {
        if ($chart.Placement -ne 1) { throw "$ChartName no usa xlMoveAndSize. Placement=$($chart.Placement)" }
        Assert-Contained $chart $target $ChartName
        for ($i = 0; $i -lt $ButtonNames.Count; $i++) {
            Assert-Button $Worksheet $ButtonNames[$i] $ButtonTargets[$i]
            $button = $Worksheet.Shapes.Item($ButtonNames[$i])
            try { Assert-NoOverlap $button $chart "$($ButtonNames[$i]) / $ChartName" }
            finally { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($button) }
        }
    }
    finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($target)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($chart)
    }
}

$excel = $null
try {
    Copy-Item -LiteralPath $source -Destination $resolvedQa
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.ScreenUpdating = $false
    $originalSecurity = $excel.AutomationSecurity
    $excel.AutomationSecurity = 1
    $wb = $excel.Workbooks.Open($resolvedQa, 0, $true)
    try {
        $ws = $wb.Worksheets.Item('Analisis General')
        $ws.Activate()
        $excel.Run("'$($wb.Name)'!Visual_Analisis_Apply")

        $tests = @(
            @{ Macro = 'Visual_AG_ActualizarEvolucion'; Chart = 'chtV5AGEvolucion'; ChartTarget = 'F20:W36'; Buttons = @('btnV5AGEvo', 'btnV5AGEvoFull'); Targets = @('S18:U19', 'V18:W19') },
            @{ Macro = 'Visual_AG_ActualizarRanking'; Chart = 'chtV5AGRanking'; ChartTarget = 'J43:W58'; Buttons = @('btnV5AGRank'); Targets = @('U41:W42') },
            @{ Macro = 'Visual_AG_ActualizarPareto'; Chart = 'chtV5AGPareto'; ChartTarget = 'J66:W81'; Buttons = @('btnV5AGPareto'); Targets = @('U64:W65') }
        )

        foreach ($test in $tests) {
            $ws.Activate()
            $excel.Run("'$($wb.Name)'!$($test.Macro)")
            if ($excel.ActiveSheet.Name -ne 'Analisis General') { throw "$($test.Macro) cambio la hoja activa." }
            Assert-ChartAndButtons $ws $test.Chart $test.ChartTarget $test.Buttons $test.Targets
            Write-Output "OK: $($test.Macro)"
        }

        $ws.Activate()
        $excel.Run("'$($wb.Name)'!Visual_AG_ActualizarMatriz")
        if ($excel.ActiveSheet.Name -ne 'Analisis General') { throw 'Visual_AG_ActualizarMatriz cambio la hoja activa.' }
        Assert-Button $ws 'btnV5AGMatriz' 'U87:W88'
        Assert-Button $ws 'btnV5AGAplicar' 'L1:N2'
        Assert-Button $ws 'btnV5AGLimpiar' 'P1:R2'
        Assert-Button $ws 'btnV5AGComp' 'T1:W2'
        Write-Output 'OK: Visual_AG_ActualizarMatriz'
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($ws)
    }
    finally {
        $wb.Close($false)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }
}
finally {
    if ($null -ne $excel) {
        try { $excel.AutomationSecurity = $originalSecurity } catch {}
        try { $excel.Quit() } catch {}
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    if (Test-Path -LiteralPath $resolvedQa) { Remove-Item -LiteralPath $resolvedQa -Force }
}

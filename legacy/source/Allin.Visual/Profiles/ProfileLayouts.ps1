function Set-AllinVisualWindow($Worksheet, [int]$Zoom) {
    $Worksheet.Activate() | Out-Null
    $window = $Worksheet.Application.ActiveWindow
    $window.DisplayGridlines = $false
    $window.FreezePanes = $false
    $window.SplitRow = 0
    $window.SplitColumn = 0
    $window.Zoom = $Zoom
}

function Set-AllinVisualTitle($Worksheet, [string]$Address) {
    $range = $Worksheet.Range($Address)
    $range.Font.Name = 'Aptos Display'
    $range.Font.Size = 18
    $range.Font.Bold = $true
    $range.Font.Color = Get-AllinOleColor '#B42D1C'
}

function Set-AllinVisualButton($Worksheet, [string]$Name, [string]$Text, [string]$Anchor, [string]$Macro, [int]$Width, [int]$Height) {
    $cell = $Worksheet.Range($Anchor)
    $shape = $null
    try { $shape = $Worksheet.Shapes.Item($Name) } catch {}
    if ($null -eq $shape) {
        $shape = $Worksheet.Shapes.AddShape(5, $cell.Left, $cell.Top, $Width, $Height)
        $shape.Name = $Name
    }
    $shape.Left = $cell.Left
    $shape.Top = $cell.Top
    $shape.Width = $Width
    $shape.Height = $Height
    $shape.LockAspectRatio = 0
    $shape.Fill.ForeColor.RGB = Get-AllinOleColor '#C55427'
    $shape.Line.ForeColor.RGB = Get-AllinOleColor '#B42D1C'
    $shape.TextFrame2.TextRange.Text = $Text
    $shape.TextFrame2.TextRange.Font.Name = 'Aptos'
    $shape.TextFrame2.TextRange.Font.Size = 9
    $shape.TextFrame2.TextRange.Font.Bold = $true
    $shape.TextFrame2.TextRange.Font.Fill.ForeColor.RGB = Get-AllinOleColor '#FFFFFF'
    $shape.TextFrame2.MarginLeft = 4
    $shape.TextFrame2.MarginRight = 4
    $shape.Placement = 3
    $shape.OnAction = $Macro
}

function Apply-AllinFichaPresentation($Workbook) {
    $fp = $Workbook.Worksheets.Item('Ficha Preventivo')
    $fc = $Workbook.Worksheets.Item('Ficha Componente')
    foreach ($sheet in @($fp, $fc)) { Set-AllinVisualWindow $sheet 65; Set-AllinVisualTitle $sheet 'A1' }
    Set-AllinVisualButton $fp 'btnFichaPrevActualizar' 'Actualizar ficha' 'E4' 'AllinFicha_ActualizarPadron' 110 22
    Set-AllinVisualButton $fp 'btnFichaPrevComponente' 'Ver por componente' 'G4' 'AllinFicha_IrComponente' 125 22
    Set-AllinVisualButton $fp 'btnFichaPrevAplicar' 'Aplicar filtros' 'J36' 'AllinFicha_ActualizarPadron' 105 22
    Set-AllinVisualButton $fp 'btnFichaPrevLimpiar' 'Limpiar filtros' 'L36' 'AllinFicha_LimpiarFiltros' 105 22
    Set-AllinVisualButton $fc 'btnFichaCompActualizar' 'Actualizar ficha' 'O3' 'AllinFichaComponente_Actualizar' 108 22
    Set-AllinVisualButton $fc 'btnFichaCompLimpiar' 'Limpiar filtros' 'Q3' 'AllinFichaComponente_Limpiar' 94 22
}

function Apply-AllinAnalisisPresentation($Workbook) {
    $stage = 'hojas'
    try {
        $ag = $Workbook.Worksheets.Item('Analisis General')
        $ac = $Workbook.Worksheets.Item('Analisis Componentes')
        $sr = $Workbook.Worksheets.Item('Salidas Repetidas')
        $stage = 'ventanas y titulos'
        foreach ($sheet in @($ag, $ac, $sr)) { Set-AllinVisualWindow $sheet 100; Set-AllinVisualTitle $sheet 'A1' }
        $stage = 'lienzos'
        $ag.Range('A1:X15').Interior.Color = Get-AllinOleColor '#F8F9F5'
        $ac.Range('A1:W12').Interior.Color = Get-AllinOleColor '#F8F9F5'
        $stage = 'anchos'
        foreach ($index in 1..23) { $ag.Columns.Item($index).ColumnWidth = 8.5; $ac.Columns.Item($index).ColumnWidth = 8.5 }
        $stage = 'entradas general'
        foreach ($address in @('A5:D6','F5:I6','K5:N6','P5:S6','U5:X6')) { $ag.Range($address).Interior.Color = Get-AllinOleColor '#FFFFFF' }
        $stage = 'entradas componentes'
        foreach ($address in @('A5:C6','E5:G6','I5:K6','M5:O6','Q5:S6','U5:W6')) { $ac.Range($address).Interior.Color = Get-AllinOleColor '#FFFFFF' }
    $buttons = @(
        @($ag,'btnV5AGAplicar','Actualizar todo','L1','Visual_AG_AplicarFiltros',132,26),
        @($ag,'btnV5AGLimpiar','Limpiar filtros','P1','Visual_AG_LimpiarFiltros',132,26),
        @($ag,'btnV5AGComp','Ver componente','T1','AllinGeneral_VerComponente',132,26),
        @($ac,'btnV5ACAplicar','Actualizar todo','J1','AllinComponentes_AplicarFiltros',132,26),
        @($ac,'btnV5ACLimpiar','Limpiar filtros','N1','AllinComponentes_LimpiarFiltros',132,26),
        @($sr,'btnV5SRAplicar','Actualizar','J1','AllinSalidasRepetidas_AplicarFiltros',112,22),
        @($sr,'btnV5SRLimpiar','Limpiar filtros','L1','AllinSalidasRepetidas_LimpiarFiltros',112,22),
        @($sr,'btnV5SRCompleto','Ver completo','N1','AllinSalidasRepetidas_VerCompleto',112,22)
    )
        $stage = 'botones'
        foreach ($button in $buttons) { Set-AllinVisualButton $button[0] $button[1] $button[2] $button[3] $button[4] $button[5] $button[6] }
    } catch {
        throw "Fallo presentacion de Analisis en '$stage': $($_.Exception.Message)"
    }
}

function Apply-AllinPreventivosPresentation($Workbook) {
    foreach ($name in @('Resumen Preventivos','Seguimiento Padron','Seguimiento Familia','Historial Preventivos','Pendientes Verificacion')) {
        $sheet = $Workbook.Worksheets.Item($name)
        Set-AllinVisualWindow $sheet 85
        Set-AllinVisualTitle $sheet 'A1'
    }
}

function Apply-AllinProyeccionPresentation($Workbook) {
    foreach ($name in @('Consulta Proyeccion','Demanda Componentes','Detalle Codigos','Preventivos Proyectados','Demanda Historica','Calidad y Exclusiones','Metodologia')) {
        $sheet = $Workbook.Worksheets.Item($name)
        Set-AllinVisualWindow $sheet 90
        Set-AllinVisualTitle $sheet 'A1'
    }
}

function Apply-AllinProfilePresentation($Workbook, [string]$Profile) {
    switch ($Profile.ToUpperInvariant()) {
        'FICHA' { Apply-AllinFichaPresentation $Workbook }
        'ANALISIS' { Apply-AllinAnalisisPresentation $Workbook }
        'PREVENTIVOS' { Apply-AllinPreventivosPresentation $Workbook }
        'PROYECCION' { Apply-AllinProyeccionPresentation $Workbook }
        default { throw "Perfil visual no soportado: $Profile" }
    }
}

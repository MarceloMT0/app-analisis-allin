Attribute VB_Name = "modAllinVisualAnalisis"
Option Explicit

Public Sub Visual_Analisis_Apply()
    Dim ag As Worksheet, ac As Worksheet, sr As Worksheet, i As Long
    Set ag = ThisWorkbook.Worksheets("Analisis General")
    Set ac = ThisWorkbook.Worksheets("Analisis Componentes")
    Set sr = ThisWorkbook.Worksheets("Salidas Repetidas")

    Visual_ApplyCanvas ag, "A1:X15"
    Visual_ApplyCanvas ac, "A1:W190"
    Visual_ApplyTitle ag, "A1"
    Visual_ApplyTitle ac, "A1"
    Visual_ApplyTitle sr, "A1"
    For i = 1 To 24
        ag.Columns(i).ColumnWidth = 8.5
    Next i
    Visual_ApplyGeneralHeader ag
    Visual_ApplyGeneralEvolutionLayout ag
    Visual_ApplyComponentLayout ac

    Visual_MoveShape sr, "btnV5SRAplicar", "J1", 112, 22
    Visual_MoveShape sr, "btnV5SRLimpiar", "L1", 112, 22
    Visual_MoveShape sr, "btnV5SRCompleto", "N1", 112, 22
    Visual_ApplyTables ag
    Visual_ApplyTables ac
    Visual_ApplyTables sr
    Visual_ApplyGeneralEvolutionTable ag
    Visual_MoveComponentChartRelative ag, "chtV5AGEvolucion", "F20:W36"
    Visual_MoveComponentChartRelative ag, "chtV5AGRanking", "J43:W58"
    Visual_MoveComponentChartRelative ag, "chtV5AGPareto", "J66:W81"
    Visual_FormatComponentChart ag, "chtV5AGEvolucion"
    Visual_AnchorFixedButton ag, "btnV5AGAplicar", "L1:N2", ag.Range("L1:N2").Width, ag.Range("L1:N2").Height
    Visual_AnchorFixedButton ag, "btnV5AGLimpiar", "P1:R2", ag.Range("P1:R2").Width, ag.Range("P1:R2").Height
    Visual_AnchorFixedButton ag, "btnV5AGComp", "T1:W2", ag.Range("T1:W2").Width, ag.Range("T1:W2").Height
    Visual_AnchorComponentButton ag, "btnV5AGEvo", "S18:U19", 26
    Visual_AnchorComponentButton ag, "btnV5AGEvoFull", "V18:W19", 26
    Visual_AnchorFixedButton ag, "btnV5AGRank", "U41:W42", 112, 22
    Visual_AnchorFixedButton ag, "btnV5AGPareto", "U64:W65", 112, 22
    Visual_AnchorFixedButton ag, "btnV5AGMatriz", "U87:W88", 112, 22
    Visual_SetShapeAction ag, "btnV5AGAplicar", "Visual_AG_AplicarFiltros"
    Visual_SetShapeAction ag, "btnV5AGLimpiar", "Visual_AG_LimpiarFiltros"
    Visual_SetShapeAction ag, "btnV5AGEvo", "Visual_AG_ActualizarEvolucion"
    Visual_SetShapeAction ag, "btnV5AGRank", "Visual_AG_ActualizarRanking"
    Visual_SetShapeAction ag, "btnV5AGPareto", "Visual_AG_ActualizarPareto"
    Visual_SetShapeAction ag, "btnV5AGMatriz", "Visual_AG_ActualizarMatriz"
    Visual_ApplyComponentTables ac
    Visual_MoveComponentChartRelative ac, "chtV5ACConsumo", "F17:W34"
    Visual_MoveComponentChartRelative ac, "chtV5ACRanking", "I40:W56"
    Visual_MoveComponentChartRelative ac, "chtV5ACDesempeno", "J67:W82"
    Visual_FormatComponentCharts ac
    Visual_AnchorComponentButton ac, "btnV5ACAplicar", "P1:S2", 26
    Visual_AnchorComponentButton ac, "btnV5ACLimpiar", "U1:W2", 26
    Visual_AnchorComponentButton ac, "btnV5ACConsumo", "S15:U16", 26
    Visual_AnchorComponentButton ac, "btnV5ACConsumoFull", "V15:W16", 26
    Visual_AnchorComponentButton ac, "btnV5ACRanking", "S38:U39", 26
    Visual_AnchorComponentButton ac, "btnV5ACRankingFull", "V38:W39", 26
    Visual_AnchorComponentButton ac, "btnV5ACDetalle", "S90:U92", 26
    Visual_AnchorComponentButton ac, "btnV5ACDetalleFull", "V90:W92", 26
    Visual_ApplyView ag, 100
    Visual_ApplyView ac, 100
End Sub

Private Sub Visual_ApplyGeneralEvolutionLayout(ByVal ws As Worksheet)
    Visual_ApplyComponentPanel ws, "A16:W36", 16
    Visual_FormatComponentControl ws, "B17:C17", "B18:C19"
    Visual_FormatComponentControl ws, "D17:E17", "D18:E19"
    Visual_FormatComponentControl ws, "F17:G17", "F18:G19"
    Visual_FormatComponentMiniCard ws.Range("I18:J19")
    Visual_FormatComponentMiniCard ws.Range("K18:L19")
    Visual_FormatComponentMiniCard ws.Range("M18:N19")

    ws.Rows(16).RowHeight = 24
    ws.Rows("17:19").RowHeight = 18
    ws.Rows(20).RowHeight = 22
    ws.Rows("21:36").RowHeight = 18
End Sub

Private Sub Visual_ApplyGeneralEvolutionTable(ByVal ws As Worksheet)
    Dim lo As ListObject
    Set lo = Visual_ComponentTable(ws, "tblV5AGEvolucion")
    If lo Is Nothing Then Exit Sub
    lo.HeaderRowRange.WrapText = True
    Visual_SetComponentColumnFormat lo, "SALIDAS", "#,##0"
    Visual_SetComponentColumnFormat lo, "CANTIDAD", "#,##0.##"
    Visual_SetComponentColumnFormat lo, "COSTO", "#,##0.00"
End Sub

Private Sub Visual_ApplyComponentLayout(ByVal ws As Worksheet)
    Dim i As Long

    For i = 1 To 9
        ws.Columns(i).ColumnWidth = 9
    Next i
    For i = 10 To 21
        ws.Columns(i).ColumnWidth = 7.5
    Next i
    ws.Columns(22).ColumnWidth = 10
    ws.Columns(23).ColumnWidth = 10

    Visual_ApplyComponentHeader ws
    Visual_ApplyComponentPanel ws, "A13:W34", 13
    Visual_ApplyComponentPanel ws, "A36:W56", 36
    Visual_ApplyComponentPanel ws, "A58:W85", 58
    Visual_ApplyComponentControls ws
    Visual_ApplyComponentDynamicPanels ws
    Visual_ApplyComponentRowHeights ws
End Sub

Private Sub Visual_ApplyComponentHeader(ByVal ws As Worksheet)
    Dim titleText As Variant
    Dim labels As Variant, inputRanges As Variant, labelRanges As Variant
    Dim kpiRanges As Variant, i As Long

    titleText = ws.Range("A1").Value
    labels = Array("Componente", "Condicion", "Padron", "Familia", "Fecha inicio", "Fecha fin")
    labelRanges = Array("A4:C4", "E4:G4", "I4:K4", "M4:O4", "Q4:S4", "U4:W4")
    inputRanges = Array("A5:C6", "E5:G6", "I5:K6", "M5:O6", "Q5:S6", "U5:W6")
    kpiRanges = Array("A8:B10", "D8:E10", "G8:H10", "J8:K10", "M8:N10", "P8:Q10", "S8:T10", "V8:W10")

    With ws.Range("A1:W12")
        .Interior.Color = RGB(248, 249, 245)
        .Borders.LineStyle = xlNone
        .Font.Name = "Aptos"
        .Font.Color = RGB(35, 44, 43)
    End With

    Visual_MergeComponentRange ws.Range("A1:H2"), titleText
    With ws.Range("A1:H2")
        .HorizontalAlignment = xlLeft
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos Display"
        .Font.Size = 18
        .Font.Bold = True
        .Font.Color = RGB(180, 45, 28)
    End With

    For i = LBound(labelRanges) To UBound(labelRanges)
        Visual_MergeComponentRange ws.Range(CStr(labelRanges(i))), labels(i)
        With ws.Range(CStr(labelRanges(i)))
            .HorizontalAlignment = xlLeft
            .VerticalAlignment = xlBottom
            .Font.Name = "Aptos"
            .Font.Size = 8.5
            .Font.Color = RGB(102, 112, 111)
        End With
        Visual_FormatComponentInput ws.Range(CStr(inputRanges(i)))
    Next i

    For i = LBound(kpiRanges) To UBound(kpiRanges)
        Visual_FormatComponentCard ws.Range(CStr(kpiRanges(i))), False
    Next i
End Sub

Private Sub Visual_MergeComponentRange(ByVal target As Range, ByVal valueText As Variant)
    target.UnMerge
    target.Merge
    target.Value = valueText
End Sub

Private Sub Visual_FormatComponentInput(ByVal target As Range)
    Dim valueText As Variant
    valueText = target.Cells(1, 1).Value
    Visual_MergeComponentRange target, valueText
    With target
        .Interior.Color = RGB(255, 255, 255)
        .HorizontalAlignment = xlLeft
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos"
        .Font.Size = 9
        .Font.Bold = True
        .Font.Color = RGB(35, 44, 43)
        .Borders.LineStyle = xlContinuous
        .Borders.Color = RGB(198, 208, 207)
        .Borders.Weight = xlThin
    End With
End Sub

Private Sub Visual_FormatComponentCard(ByVal target As Range, ByVal compactCard As Boolean)
    Dim labelText As Variant, valueText As Variant
    Dim labelRange As Range, valueRange As Range

    labelText = target.Cells(1, 1).Value
    valueText = target.Cells(target.Rows.Count, 1).Value
    target.UnMerge
    Set labelRange = target.Rows(1).Resize(target.Rows.Count - 1, target.Columns.Count)
    Set valueRange = target.Rows(target.Rows.Count).Resize(1, target.Columns.Count)
    labelRange.Merge
    valueRange.Merge

    With target
        .Interior.Color = RGB(255, 255, 255)
        .Borders.LineStyle = xlContinuous
        .Borders.Color = RGB(217, 222, 218)
        .Borders.Weight = xlThin
    End With
    With target.Borders(xlEdgeTop)
        .LineStyle = xlContinuous
        .Color = RGB(215, 118, 44)
        .Weight = xlMedium
    End With
    With labelRange
        .Value = labelText
        .HorizontalAlignment = xlCenter
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos"
        .Font.Size = IIf(compactCard, 8, 8.5)
        .Font.Bold = False
        .Font.Color = RGB(102, 112, 111)
    End With
    With valueRange
        .Value = valueText
        .HorizontalAlignment = xlCenter
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos Display"
        .Font.Size = IIf(compactCard, 11, 13)
        .Font.Bold = True
        .Font.Color = RGB(35, 44, 43)
    End With
End Sub

Private Sub Visual_ApplyComponentPanel(ByVal ws As Worksheet, ByVal panelAddress As String, ByVal titleRow As Long)
    Dim panel As Range, edge As Variant
    Set panel = ws.Range(panelAddress)
    With panel
        .Interior.Color = RGB(255, 255, 255)
        .Font.Name = "Aptos"
    End With
    For Each edge In Array(xlEdgeLeft, xlEdgeTop, xlEdgeBottom, xlEdgeRight)
        With panel.Borders(edge)
            .LineStyle = xlContinuous
            .Color = RGB(217, 222, 218)
            .Weight = xlThin
        End With
    Next edge
    With ws.Range("A" & CStr(titleRow) & ":W" & CStr(titleRow))
        .Interior.Color = RGB(255, 255, 255)
        .Font.Name = "Aptos Display"
        .Font.Size = 12
        .Font.Bold = True
        .Font.Color = RGB(180, 45, 28)
    End With
    With ws.Range("A" & CStr(titleRow) & ":W" & CStr(titleRow)).Borders(xlEdgeBottom)
        .LineStyle = xlContinuous
        .Color = RGB(215, 118, 44)
        .Weight = xlThin
    End With
End Sub

Private Sub Visual_ApplyComponentControls(ByVal ws As Worksheet)
    Visual_FormatComponentControl ws, "B14:C14", "B15:C16"
    Visual_FormatComponentControl ws, "D14:E14", "D15:E16"
    Visual_FormatComponentControl ws, "F14:G14", "F15:G16"
    Visual_FormatComponentMiniCard ws.Range("I15:J16")
    Visual_FormatComponentMiniCard ws.Range("K15:L16")
    Visual_FormatComponentMiniCard ws.Range("M15:N16")

    Visual_FormatComponentControl ws, "B37:C37", "B38:C39"
    Visual_FormatComponentControl ws, "D37:E37", "D38:E39"
    Visual_FormatComponentControl ws, "F37:G37", "F38:G39"
    Visual_FormatComponentMiniCard ws.Range("I38:J39")
    Visual_FormatComponentMiniCard ws.Range("K38:L39")
    Visual_FormatComponentMiniCard ws.Range("M38:N39")

    Visual_FormatComponentCard ws.Range("A61:E63"), True
    Visual_FormatComponentCard ws.Range("G61:K63"), True
    Visual_FormatComponentCard ws.Range("M61:Q63"), True
    Visual_FormatComponentCard ws.Range("S61:W63"), True

    Visual_FormatComponentCard ws.Range("A90:E92"), True
    Visual_FormatComponentCard ws.Range("G90:K92"), True
    Visual_FormatComponentCard ws.Range("M90:Q92"), True
End Sub

Private Sub Visual_FormatComponentControl(ByVal ws As Worksheet, ByVal labelAddress As String, ByVal inputAddress As String)
    Dim labelText As Variant, valueText As Variant
    labelText = ws.Range(labelAddress).Cells(1, 1).Value
    valueText = ws.Range(inputAddress).Cells(1, 1).Value
    Visual_MergeComponentRange ws.Range(labelAddress), labelText
    Visual_MergeComponentRange ws.Range(inputAddress), valueText
    With ws.Range(labelAddress)
        .Interior.Color = RGB(255, 255, 255)
        .HorizontalAlignment = xlLeft
        .VerticalAlignment = xlBottom
        .Font.Name = "Aptos"
        .Font.Size = 8
        .Font.Color = RGB(102, 112, 111)
        .Borders.LineStyle = xlNone
    End With
    With ws.Range(inputAddress)
        .Interior.Color = RGB(248, 249, 245)
        .HorizontalAlignment = xlLeft
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos"
        .Font.Size = 9
        .Font.Bold = True
        .Font.Color = RGB(35, 44, 43)
        .Borders.LineStyle = xlContinuous
        .Borders.Color = RGB(198, 208, 207)
        .Borders.Weight = xlThin
    End With
End Sub

Private Sub Visual_FormatComponentMiniCard(ByVal target As Range)
    Dim labelRange As Range, valueRange As Range
    Set labelRange = target.Rows(1)
    Set valueRange = target.Rows(2)
    With target
        .Interior.Color = RGB(248, 249, 245)
        .Borders.LineStyle = xlContinuous
        .Borders.Color = RGB(217, 222, 218)
        .Borders.Weight = xlThin
        .HorizontalAlignment = xlCenter
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos"
    End With
    With labelRange
        .Font.Size = 7.5
        .Font.Bold = False
        .Font.Color = RGB(102, 112, 111)
    End With
    With valueRange
        .Font.Size = 9
        .Font.Bold = True
        .Font.Color = RGB(35, 44, 43)
    End With
End Sub

Private Sub Visual_ApplyComponentDynamicPanels(ByVal ws As Worksheet)
    Dim detailTable As ListObject, alertTable As ListObject
    Dim detailEndRow As Long, alertTitleRow As Long, alertCardRow As Long, alertEndRow As Long

    Set detailTable = Visual_ComponentTable(ws, "tblV5ACDetalle")
    If Not detailTable Is Nothing Then
        detailEndRow = detailTable.Range.Row + detailTable.Range.Rows.Count - 1
        Visual_ApplyComponentPanel ws, "A88:W" & CStr(detailEndRow + 1), 88
    End If

    Set alertTable = Visual_ComponentTable(ws, "tblV5ACAlertas")
    If Not alertTable Is Nothing Then
        alertTitleRow = alertTable.HeaderRowRange.Row - 6
        alertCardRow = alertTitleRow + 2
        alertEndRow = alertTable.Range.Row + alertTable.Range.Rows.Count
        Visual_ApplyComponentPanel ws, "A" & CStr(alertTitleRow) & ":W" & CStr(alertEndRow), alertTitleRow
        Visual_FormatComponentCard ws.Range("A" & CStr(alertCardRow) & ":E" & CStr(alertCardRow + 2)), True
        Visual_FormatComponentCard ws.Range("G" & CStr(alertCardRow) & ":K" & CStr(alertCardRow + 2)), True
        Visual_FormatComponentCard ws.Range("M" & CStr(alertCardRow) & ":Q" & CStr(alertCardRow + 2)), True
        ws.Rows(alertTitleRow).RowHeight = 24
        ws.Range("A" & CStr(alertCardRow) & ":W" & CStr(alertCardRow + 2)).RowHeight = 18
    End If
End Sub

Private Function Visual_ComponentTable(ByVal ws As Worksheet, ByVal tableName As String) As ListObject
    On Error Resume Next
    Set Visual_ComponentTable = ws.ListObjects(tableName)
    On Error GoTo 0
End Function

Private Sub Visual_ApplyComponentRowHeights(ByVal ws As Worksheet)
    ws.Rows("1:2").RowHeight = 18.75
    ws.Rows(3).RowHeight = 10
    ws.Rows(4).RowHeight = 16.5
    ws.Rows("5:6").RowHeight = 18
    ws.Rows(7).RowHeight = 9
    ws.Rows("8:10").RowHeight = 18
    ws.Rows("11:12").RowHeight = 9
    ws.Rows(13).RowHeight = 24
    ws.Rows("14:16").RowHeight = 18
    ws.Rows(36).RowHeight = 24
    ws.Rows("37:39").RowHeight = 18
    ws.Rows(58).RowHeight = 24
    ws.Rows("61:63").RowHeight = 18
    ws.Rows(88).RowHeight = 24
    ws.Rows("90:92").RowHeight = 18
End Sub

Private Sub Visual_FitComponentButton(ByVal ws As Worksheet, ByVal shapeName As String, ByVal targetAddress As String, ByVal heightValue As Double)
    Dim target As Range, buttonWidth As Double, buttonHeight As Double
    Set target = ws.Range(targetAddress)
    buttonWidth = target.Width - 6
    If buttonWidth < 72 Then buttonWidth = target.Width
    buttonHeight = heightValue
    If buttonHeight > target.Height - 4 Then buttonHeight = target.Height - 4
    Visual_CenterShapeInRange ws, shapeName, targetAddress, buttonWidth, buttonHeight
End Sub

Private Sub Visual_AnchorComponentButton(ByVal ws As Worksheet, ByVal shapeName As String, ByVal targetAddress As String, ByVal heightValue As Double)
    Dim shp As Shape

    Visual_FitComponentButton ws, shapeName, targetAddress, heightValue
    On Error Resume Next
    Set shp = ws.Shapes(shapeName)
    If Not shp Is Nothing Then shp.Placement = xlMove
    On Error GoTo 0
End Sub

Private Sub Visual_AnchorFixedButton(ByVal ws As Worksheet, ByVal shapeName As String, ByVal targetAddress As String, ByVal widthValue As Double, ByVal heightValue As Double)
    Dim shp As Shape

    Visual_CenterShapeInRange ws, shapeName, targetAddress, widthValue, heightValue
    On Error Resume Next
    Set shp = ws.Shapes(shapeName)
    If Not shp Is Nothing Then shp.Placement = xlMove
    On Error GoTo 0
End Sub

Private Sub Visual_MoveComponentChartRelative(ByVal ws As Worksheet, ByVal chartName As String, ByVal targetAddress As String)
    Dim co As ChartObject

    Visual_MoveChart ws, chartName, targetAddress
    On Error Resume Next
    Set co = ws.ChartObjects(chartName)
    If Not co Is Nothing Then co.Placement = xlMoveAndSize
    On Error GoTo 0
End Sub

Private Sub Visual_ApplyComponentTables(ByVal ws As Worksheet)
    Dim tableName As Variant, lo As ListObject
    For Each tableName In Array("tblV5ACConsumo", "tblV5ACRanking", "tblV5ACDesempeno", "tblV5ACDetalle", "tblV5ACAlertas")
        Set lo = Visual_ComponentTable(ws, CStr(tableName))
        If Not lo Is Nothing Then
            lo.HeaderRowRange.WrapText = True
            Select Case CStr(tableName)
                Case "tblV5ACDesempeno", "tblV5ACDetalle", "tblV5ACAlertas"
                    lo.HeaderRowRange.RowHeight = 30
                Case Else
                    lo.HeaderRowRange.RowHeight = 22
            End Select
            If Not lo.DataBodyRange Is Nothing Then
                lo.DataBodyRange.RowHeight = IIf(CStr(tableName) = "tblV5ACAlertas", 24, 18)
            End If
        End If
        Set lo = Nothing
    Next tableName

    Set lo = Visual_ComponentTable(ws, "tblV5ACConsumo")
    If Not lo Is Nothing Then
        Visual_SetComponentColumnFormat lo, "SALIDAS", "#,##0"
        Visual_SetComponentColumnFormat lo, "CANTIDAD", "#,##0.##"
        Visual_SetComponentColumnFormat lo, "COSTO", "#,##0.00"
    End If
    Set lo = Visual_ComponentTable(ws, "tblV5ACRanking")
    If Not lo Is Nothing Then
        Visual_SetComponentColumnFormat lo, "SALIDAS", "#,##0"
        Visual_SetComponentColumnFormat lo, "CANTIDAD", "#,##0.##"
        Visual_SetComponentColumnFormat lo, "COSTO", "#,##0.00"
        Visual_SetComponentColumnFormat lo, "ULTIMA_SALIDA", "dd/mm/yyyy"
    End If

    Set lo = Visual_ComponentTable(ws, "tblV5ACDetalle")
    If Not lo Is Nothing Then
        On Error Resume Next
        lo.ListColumns("DESCRIPCION").Range.WrapText = True
        lo.ListColumns("FECHA").DataBodyRange.NumberFormat = "dd/mm/yyyy"
        lo.ListColumns("CANTIDAD").DataBodyRange.NumberFormat = "#,##0.##"
        lo.ListColumns("COSTO").DataBodyRange.NumberFormat = "#,##0.00"
        lo.ListColumns("KM_SALIDA").DataBodyRange.NumberFormat = "#,##0.0"
        On Error GoTo 0
    End If
    Set lo = Visual_ComponentTable(ws, "tblV5ACAlertas")
    If Not lo Is Nothing Then
        On Error Resume Next
        lo.ListColumns("DETALLE").Range.WrapText = True
        On Error GoTo 0
    End If
End Sub

Private Sub Visual_SetComponentColumnFormat(ByVal lo As ListObject, ByVal columnName As String, ByVal formatCode As String)
    On Error Resume Next
    If Not lo.ListColumns(columnName).DataBodyRange Is Nothing Then
        lo.ListColumns(columnName).DataBodyRange.NumberFormat = formatCode
    End If
    On Error GoTo 0
End Sub

Private Sub Visual_FormatComponentCharts(ByVal ws As Worksheet)
    Visual_FormatComponentChart ws, "chtV5ACConsumo"
    Visual_FormatComponentChart ws, "chtV5ACRanking"
    Visual_FormatComponentChart ws, "chtV5ACDesempeno"
End Sub

Private Sub Visual_FormatComponentChart(ByVal ws As Worksheet, ByVal chartName As String)
    Dim co As ChartObject
    On Error Resume Next
    Set co = ws.ChartObjects(chartName)
    If co Is Nothing Then Exit Sub
    With co.Chart
        .ChartArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
        .ChartArea.Format.Line.ForeColor.RGB = RGB(217, 222, 218)
        .PlotArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
        .ChartArea.Font.Name = "Aptos"
        If .HasTitle Then
            .ChartTitle.Format.TextFrame2.TextRange.Font.Name = "Aptos Display"
            .ChartTitle.Format.TextFrame2.TextRange.Font.Size = 12
            .ChartTitle.Format.TextFrame2.TextRange.Font.Bold = msoTrue
        End If
        .Axes(xlCategory).TickLabels.Font.Name = "Aptos"
        .Axes(xlCategory).TickLabels.Font.Size = 8
        .Axes(xlValue).TickLabels.Font.Name = "Aptos"
        .Axes(xlValue).TickLabels.Font.Size = 8
    End With
    On Error GoTo 0
End Sub

Private Sub Visual_ApplyGeneralHeader(ByVal ws As Worksheet)
    Dim filterValues As Variant, labels As Variant, values As Variant
    Dim inputRanges As Variant, firstCards As Variant, secondCards As Variant
    Dim rowHeights As Variant, i As Long

    filterValues = Array(ws.Range("A5").Value, ws.Range("F5").Value, ws.Range("K5").Value, ws.Range("P5").Value, ws.Range("U5").Value)
    labels = Array(Visual_FirstValue(ws, "A7", "A8"), Visual_FirstValue(ws, "F7", "F8"), Visual_FirstValue(ws, "K7", "K8"), _
                   Visual_FirstValue(ws, "P7", "P8"), Visual_FirstValue(ws, "U7", "U8"), _
                   Visual_FirstValue(ws, "A11", "A12"), Visual_FirstValue(ws, "G11", "G12"), _
                   Visual_FirstValue(ws, "M11", "M12"), Visual_FirstValue(ws, "S11", "S12"))
    values = Array(ws.Range("A9").Value, ws.Range("F9").Value, ws.Range("K9").Value, ws.Range("P9").Value, ws.Range("U9").Value, _
                   ws.Range("A13").Value, ws.Range("G13").Value, ws.Range("M13").Value, ws.Range("S13").Value)

    With ws.Range("A1:X15")
        .UnMerge
        .Interior.Color = RGB(248, 249, 245)
        .Borders.LineStyle = xlNone
        .Font.Name = "Aptos"
        .Font.Color = RGB(35, 44, 43)
    End With
    ws.Range("A7,F7,K7,P7,U7,A11,G11,M11,S11").ClearContents

    With ws.Range("A1:H2")
        .Merge
        .Value = "Analisis General"
        .HorizontalAlignment = xlLeft
        .VerticalAlignment = xlCenter
        .Font.Name = "Aptos Display"
        .Font.Size = 18
        .Font.Bold = True
        .Font.Color = RGB(180, 45, 28)
    End With

    ws.Range("A4").Value = "Fecha inicio"
    ws.Range("F4").Value = "Fecha fin"
    ws.Range("K4").Value = "Familia"
    ws.Range("P4").Value = "Sistema"
    ws.Range("U4").Value = "Padron"
    With ws.Range("A4,F4,K4,P4,U4")
        .Font.Name = "Aptos"
        .Font.Size = 9
        .Font.Color = RGB(102, 112, 111)
    End With

    inputRanges = Array("A5:D6", "F5:I6", "K5:N6", "P5:S6", "U5:X6")
    For i = LBound(inputRanges) To UBound(inputRanges)
        Visual_FormatGeneralInput ws.Range(CStr(inputRanges(i))), filterValues(i)
    Next i

    firstCards = Array("A8:D10", "F8:I10", "K8:N10", "P8:S10", "U8:X10")
    secondCards = Array("A12:E14", "G12:K14", "M12:Q14", "S12:W14")
    For i = LBound(firstCards) To UBound(firstCards)
        Visual_FormatGeneralCard ws.Range(CStr(firstCards(i))), labels(i), values(i), False, Visual_KpiFormat(i)
    Next i
    For i = LBound(secondCards) To UBound(secondCards)
        Visual_FormatGeneralCard ws.Range(CStr(secondCards(i))), labels(i + 5), values(i + 5), True, "#,##0"
    Next i

    rowHeights = Array(21, 21, 10, 18, 22, 22, 8, 20, 22, 22, 8, 20, 22, 22, 8, 28)
    For i = LBound(rowHeights) To UBound(rowHeights)
        ws.Rows(i + 1).RowHeight = rowHeights(i)
    Next i
End Sub

Private Function Visual_FirstValue(ByVal ws As Worksheet, ByVal primaryAddress As String, ByVal alternateAddress As String) As Variant
    If Len(Trim$(CStr(ws.Range(primaryAddress).Value))) > 0 Then
        Visual_FirstValue = ws.Range(primaryAddress).Value
    Else
        Visual_FirstValue = ws.Range(alternateAddress).Value
    End If
End Function

Private Function Visual_KpiFormat(ByVal index As Long) As String
    Select Case index
        Case 0, 3: Visual_KpiFormat = "#,##0"
        Case 1, 2: Visual_KpiFormat = "#,##0.00"
        Case 4: Visual_KpiFormat = "dd/mm/yyyy"
        Case Else: Visual_KpiFormat = "General"
    End Select
End Function

Private Sub Visual_FormatGeneralInput(ByVal target As Range, ByVal valueText As Variant)
    target.Merge
    target.Value = valueText
    target.Interior.Color = RGB(255, 255, 255)
    target.HorizontalAlignment = xlLeft
    target.VerticalAlignment = xlCenter
    target.Font.Name = "Aptos"
    target.Font.Size = 9
    target.Font.Bold = True
    target.Font.Color = RGB(35, 44, 43)
    target.Borders.LineStyle = xlContinuous
    target.Borders.Color = RGB(198, 208, 207)
    target.Borders.Weight = xlThin
End Sub

Private Sub Visual_FormatGeneralCard(ByVal target As Range, ByVal labelText As Variant, ByVal valueText As Variant, ByVal secondaryCard As Boolean, ByVal numberFormatCode As String)
    Dim labelRange As Range, valueRange As Range
    target.UnMerge
    Set labelRange = target.Rows(1).Resize(1, target.Columns.Count)
    Set valueRange = target.Rows(2).Resize(target.Rows.Count - 1, target.Columns.Count)
    labelRange.Merge
    valueRange.Merge
    target.Interior.Color = RGB(255, 255, 255)
    target.Borders.LineStyle = xlContinuous
    target.Borders.Color = RGB(217, 222, 218)
    target.Borders.Weight = xlThin
    With labelRange.Borders(xlEdgeLeft)
        .LineStyle = xlContinuous
        .Color = RGB(215, 118, 44)
        .Weight = xlMedium
    End With
    labelRange.Value = labelText
    labelRange.HorizontalAlignment = xlLeft
    labelRange.VerticalAlignment = xlCenter
    labelRange.Font.Name = "Aptos"
    labelRange.Font.Size = IIf(secondaryCard, 8.5, 9)
    labelRange.Font.Bold = secondaryCard
    If secondaryCard Then
        labelRange.Interior.Color = RGB(245, 229, 220)
        labelRange.Font.Color = RGB(180, 45, 28)
    Else
        labelRange.Interior.Color = RGB(255, 255, 255)
        labelRange.Font.Color = RGB(102, 112, 111)
    End If
    With labelRange.Borders(xlEdgeBottom)
        .LineStyle = xlContinuous
        .Color = RGB(217, 222, 218)
        .Weight = xlThin
    End With
    If numberFormatCode <> "General" And IsNumeric(valueText) Then
        valueRange.Value = CDbl(valueText)
    Else
        valueRange.Value = valueText
    End If
    valueRange.HorizontalAlignment = xlCenter
    valueRange.VerticalAlignment = xlCenter
    valueRange.Font.Name = "Aptos Display"
    valueRange.Font.Size = IIf(secondaryCard, 13, 15)
    valueRange.Font.Bold = True
    valueRange.Font.Color = RGB(35, 44, 43)
    valueRange.NumberFormat = numberFormatCode
End Sub

Public Sub Visual_AG_AplicarFiltros()
    AllinGeneral_AplicarFiltros
End Sub

Public Sub Visual_AG_LimpiarFiltros()
    AllinGeneral_LimpiarFiltros
End Sub

Public Sub Visual_AG_ActualizarEvolucion()
    AllinGeneral_ActualizarEvolucion
End Sub

Public Sub Visual_AG_ActualizarRanking()
    AllinGeneral_ActualizarRanking
End Sub

Public Sub Visual_AG_ActualizarPareto()
    AllinGeneral_ActualizarPareto
End Sub

Public Sub Visual_AG_ActualizarMatriz()
    AllinGeneral_ActualizarMatriz
End Sub

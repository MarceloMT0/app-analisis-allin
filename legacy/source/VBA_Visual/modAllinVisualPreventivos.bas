Attribute VB_Name = "modAllinVisualPreventivos"
Option Explicit

Public Sub Visual_Preventivos_Apply()
    Dim names As Variant, item As Variant, ws As Worksheet
    names = Array("Resumen Preventivos", "Seguimiento Padron", "Seguimiento Familia", "Historial Preventivos", "Pendientes Verificacion")
    For Each item In names
        Set ws = ThisWorkbook.Worksheets(CStr(item))
        Visual_ApplyTitle ws, "A1"
        Visual_ApplyTables ws
        Visual_ApplyView ws, 85
    Next item
    Set ws = ThisWorkbook.Worksheets("Resumen Preventivos")
    Visual_Preventivos_FormatSummary ws
    Set ws = ThisWorkbook.Worksheets("Seguimiento Padron")
    Visual_Preventivos_FormatLastChange ws
    Visual_MoveShape ws, "btnPrevFiltrarPadron", "D3", 110, 22
    Visual_MoveShape ws, "btnPrevTodosPadrones", "F3", 110, 22
    Visual_ApplyView ThisWorkbook.Worksheets("Resumen Preventivos"), 85
End Sub

Private Sub Visual_Preventivos_FormatSummary(ByVal ws As Worksheet)
    Dim lo As ListObject

    On Error Resume Next
    Set lo = ws.ListObjects("tblPrevResumen")
    On Error GoTo 0
    If lo Is Nothing Then Exit Sub

    Visual_Preventivos_SetColumnVisible lo, "STATUS", False
    Visual_Preventivos_SetColumnVisible lo, "FECHA_ULTIMO_KM", False
    Visual_Preventivos_SetColumnVisible lo, "NO_CAMBIADOS", False
    Visual_Preventivos_SetColumnVisible lo, "ADICIONALES", False
    Visual_Preventivos_SetColumnVisible lo, "OT_ANCLA_ENGRASE", False
    Visual_Preventivos_SetColumnVisible lo, "KM_ANCLA_ENGRASE", False
    Visual_Preventivos_SetColumnVisible lo, "ESTADO_EVIDENCIA_ENGRASE", False
    Visual_Preventivos_SetColumnVisible lo, "OBSERVACION_ENGRASE_ERP", False

    Visual_Preventivos_SetColumnWidth lo, "PADRON", 10
    Visual_Preventivos_SetColumnWidth lo, "FAMILIA_BUS", 22
    Visual_Preventivos_SetColumnWidth lo, "KM_ACTUAL", 14
    Visual_Preventivos_SetColumnWidth lo, "ULTIMO_MP", 11
    Visual_Preventivos_SetColumnWidth lo, "FECHA_ULTIMO_MP", 14
    Visual_Preventivos_SetColumnWidth lo, "OT_ULTIMO_MP", 14
    Visual_Preventivos_SetColumnWidth lo, "KM_ULTIMO_MP", 14
    Visual_Preventivos_SetColumnWidth lo, "VERIFICACION_ULTIMO_MP", 24
    Visual_Preventivos_SetColumnWidth lo, "ESPERADOS", 11
    Visual_Preventivos_SetColumnWidth lo, "CAMBIADOS", 11
    Visual_Preventivos_SetColumnWidth lo, "PARCIALES", 11
    Visual_Preventivos_SetColumnWidth lo, "CUMPLIMIENTO_PCT", 14
    Visual_Preventivos_SetColumnWidth lo, "SIGUIENTE_MP", 12
    Visual_Preventivos_SetColumnWidth lo, "KM_OBJETIVO_MP", 15
    Visual_Preventivos_SetColumnWidth lo, "KM_RESTANTE_MP", 15
    Visual_Preventivos_SetColumnWidth lo, "DIAS_PARA_ATRASO", 14
    Visual_Preventivos_SetColumnWidth lo, "FECHA_OBJETIVO_CRUCE", 15
    Visual_Preventivos_SetColumnWidth lo, "ESTADO_MP", 15
    Visual_Preventivos_SetColumnWidth lo, "FRECUENCIA_ENGRASE_KM", 16
    Visual_Preventivos_SetColumnWidth lo, "KM_RESTANTE_ENGRASE", 16
    Visual_Preventivos_SetColumnWidth lo, "ESTADO_ENGRASE", 15
    Visual_Preventivos_SetColumnWidth lo, "ALERTA", 34
    Visual_Preventivos_SetColumnWidth lo, "FECHA_ANCLA_ENGRASE", 16
    Visual_Preventivos_SetColumnWidth lo, "FUENTE_ANCLA_ENGRASE", 24

    Visual_Preventivos_FormatSummaryCards ws

    On Error Resume Next
    lo.ListColumns("KM_ACTUAL").DataBodyRange.NumberFormat = "#,##0.0"
    lo.ListColumns("KM_ULTIMO_MP").DataBodyRange.NumberFormat = "#,##0.0"
    lo.ListColumns("KM_OBJETIVO_MP").DataBodyRange.NumberFormat = "#,##0.0"
    lo.ListColumns("KM_RESTANTE_MP").DataBodyRange.NumberFormat = "#,##0.0"
    lo.ListColumns("FRECUENCIA_ENGRASE_KM").DataBodyRange.NumberFormat = "#,##0.0"
    lo.ListColumns("KM_RESTANTE_ENGRASE").DataBodyRange.NumberFormat = "#,##0.0"
    lo.ListColumns("CUMPLIMIENTO_PCT").DataBodyRange.NumberFormat = "0.0""%"""
    lo.ListColumns("ALERTA").DataBodyRange.WrapText = True
    lo.ListColumns("FUENTE_ANCLA_ENGRASE").DataBodyRange.WrapText = True
    On Error GoTo 0

    Visual_Preventivos_ClearGroupBands ws, lo
    Visual_Preventivos_GroupBand ws, lo, "PADRON", "KM_ACTUAL", "Identificacion y kilometraje"
    Visual_Preventivos_GroupBand ws, lo, "ULTIMO_MP", "VERIFICACION_ULTIMO_MP", "Ultimo preventivo"
    Visual_Preventivos_GroupBand ws, lo, "ESPERADOS", "CUMPLIMIENTO_PCT", "Cumplimiento del ultimo MP"
    Visual_Preventivos_GroupBand ws, lo, "SIGUIENTE_MP", "ESTADO_MP", "Proximo MP"
    Visual_Preventivos_GroupBand ws, lo, "FRECUENCIA_ENGRASE_KM", "FUENTE_ANCLA_ENGRASE", "Engrase"
    Visual_Preventivos_GroupBand ws, lo, "ALERTA", "ALERTA", "Alertas"

    Visual_Preventivos_GroupDivider lo, "KM_ACTUAL"
    Visual_Preventivos_GroupDivider lo, "VERIFICACION_ULTIMO_MP"
    Visual_Preventivos_GroupDivider lo, "CUMPLIMIENTO_PCT"
    Visual_Preventivos_GroupDivider lo, "ESTADO_MP"
    Visual_Preventivos_GroupDivider lo, "FUENTE_ANCLA_ENGRASE"
    Visual_Preventivos_GroupDivider lo, "ALERTA"
End Sub

Private Sub Visual_Preventivos_FormatSummaryCards(ByVal ws As Worksheet)
    Dim labels As Variant, targets As Variant, colors As Variant, values() As Variant
    Dim sourceCell As Range, block As Range, labelRange As Range, valueRange As Range
    Dim columns As Variant, i As Long

    labels = Array( _
        "Buses al dia", "Proximos", "Vencidos", "Preventivos evaluados", _
        "Cumplimiento promedio", "Pendientes verificar" _
    )
    targets = Array("A:D", "F:I", "J:M", "P:S", "T:W", "X:AA")
    colors = Array( _
        RGB(79, 143, 89), RGB(215, 118, 44), RGB(180, 45, 28), _
        RGB(120, 151, 162), RGB(80, 88, 88), RGB(102, 112, 111) _
    )
    ReDim values(LBound(labels) To UBound(labels))

    For Each sourceCell In ws.Range("A4:AA4").Cells
        For i = LBound(labels) To UBound(labels)
            If StrComp(Trim$(CStr(sourceCell.Value2)), CStr(labels(i)), vbTextCompare) = 0 Then
                values(i) = sourceCell.Offset(1, 0).Value2
                Exit For
            End If
        Next i
    Next sourceCell

    On Error Resume Next
    ws.Range("A4:AA6").UnMerge
    On Error GoTo 0
    With ws.Range("A4:AA6")
        .ClearContents
        .Interior.Color = RGB(248, 249, 245)
        .Borders.LineStyle = xlNone
    End With

    For i = LBound(labels) To UBound(labels)
        columns = Split(CStr(targets(i)), ":")
        Set block = ws.Range(CStr(columns(0)) & "4:" & CStr(columns(1)) & "6")
        Set labelRange = ws.Range(CStr(columns(0)) & "4:" & CStr(columns(1)) & "4")
        Set valueRange = ws.Range(CStr(columns(0)) & "5:" & CStr(columns(1)) & "5")

        With block
            .Interior.Color = RGB(255, 255, 255)
            .WrapText = False
            .Borders.LineStyle = xlNone
        End With
        With block.Borders(xlEdgeTop)
            .LineStyle = xlContinuous
            .Weight = xlMedium
            .Color = RGB(197, 84, 39)
        End With
        With block.Borders(xlEdgeBottom)
            .LineStyle = xlContinuous
            .Weight = xlThin
            .Color = RGB(217, 222, 218)
        End With
        With block.Borders(xlEdgeLeft)
            .LineStyle = xlContinuous
            .Weight = xlThin
            .Color = RGB(217, 222, 218)
        End With
        With block.Borders(xlEdgeRight)
            .LineStyle = xlContinuous
            .Weight = xlThin
            .Color = RGB(217, 222, 218)
        End With

        labelRange.Cells(1, 1).Value2 = labels(i)
        labelRange.HorizontalAlignment = xlCenterAcrossSelection
        labelRange.VerticalAlignment = xlCenter
        labelRange.Font.Name = "Aptos"
        labelRange.Font.Size = 9
        labelRange.Font.Bold = True
        labelRange.Font.Color = RGB(80, 88, 88)

        valueRange.Cells(1, 1).Value2 = values(i)
        valueRange.HorizontalAlignment = xlCenterAcrossSelection
        valueRange.VerticalAlignment = xlCenter
        valueRange.Font.Name = "Aptos Display"
        valueRange.Font.Size = 15
        valueRange.Font.Bold = True
        valueRange.Font.Color = CLng(colors(i))
    Next i

    ws.Rows(4).RowHeight = 19
    ws.Rows(5).RowHeight = 24
    ws.Rows(6).RowHeight = 7
End Sub

Private Sub Visual_Preventivos_SetColumnVisible(ByVal lo As ListObject, ByVal headerName As String, ByVal visible As Boolean)
    On Error Resume Next
    lo.ListColumns(headerName).Range.EntireColumn.Hidden = Not visible
    On Error GoTo 0
End Sub

Private Sub Visual_Preventivos_SetColumnWidth(ByVal lo As ListObject, ByVal headerName As String, ByVal width As Double)
    On Error Resume Next
    lo.ListColumns(headerName).Range.EntireColumn.ColumnWidth = width
    On Error GoTo 0
End Sub

Private Sub Visual_Preventivos_ClearGroupBands(ByVal ws As Worksheet, ByVal lo As ListObject)
    Dim firstColumn As Long, lastColumn As Long, band As Range
    firstColumn = lo.Range.Column
    lastColumn = firstColumn + lo.ListColumns.Count - 1
    Set band = ws.Range(ws.Cells(8, firstColumn), ws.Cells(9, lastColumn))
    On Error Resume Next
    band.UnMerge
    On Error GoTo 0
    band.ClearContents
    band.Interior.Color = RGB(248, 249, 245)
    band.Borders.LineStyle = xlNone
    ws.Rows(8).RowHeight = 7
    ws.Rows(9).RowHeight = 21
End Sub

Private Sub Visual_Preventivos_GroupBand(ByVal ws As Worksheet, ByVal lo As ListObject, ByVal firstHeader As String, ByVal lastHeader As String, ByVal title As String)
    Dim firstColumn As Long, lastColumn As Long, block As Range, titleRange As Range

    On Error GoTo SafeExit
    firstColumn = lo.ListColumns(firstHeader).Range.Column
    lastColumn = lo.ListColumns(lastHeader).Range.Column
    Set block = ws.Range(ws.Cells(8, firstColumn), ws.Cells(9, lastColumn))
    Set titleRange = ws.Range(ws.Cells(9, firstColumn), ws.Cells(9, lastColumn))

    block.Interior.Color = RGB(255, 247, 242)
    With block.Borders(xlEdgeTop)
        .LineStyle = xlContinuous
        .Weight = xlMedium
        .Color = RGB(197, 84, 39)
    End With
    With block.Borders(xlEdgeBottom)
        .LineStyle = xlContinuous
        .Weight = xlThin
        .Color = RGB(217, 222, 218)
    End With
    With block.Borders(xlEdgeLeft)
        .LineStyle = xlContinuous
        .Weight = xlMedium
        .Color = RGB(197, 84, 39)
    End With
    With block.Borders(xlEdgeRight)
        .LineStyle = xlContinuous
        .Weight = xlMedium
        .Color = RGB(197, 84, 39)
    End With

    titleRange.ClearContents
    titleRange.Cells(1, 1).Value = title
    titleRange.HorizontalAlignment = xlCenterAcrossSelection
    titleRange.VerticalAlignment = xlCenter
    titleRange.Font.Name = "Aptos Display"
    titleRange.Font.Size = 10
    titleRange.Font.Bold = True
    titleRange.Font.Color = RGB(180, 45, 28)
SafeExit:
End Sub

Private Sub Visual_Preventivos_GroupDivider(ByVal lo As ListObject, ByVal lastHeader As String)
    Dim headerCell As Range, dataRange As Range

    On Error GoTo SafeExit
    Set headerCell = lo.ListColumns(lastHeader).Range.Cells(1, 1)
    With headerCell.Borders(xlEdgeRight)
        .LineStyle = xlContinuous
        .Weight = xlMedium
        .Color = RGB(248, 249, 245)
    End With

    Set dataRange = lo.ListColumns(lastHeader).DataBodyRange
    If Not dataRange Is Nothing Then
        With dataRange.Borders(xlEdgeRight)
            .LineStyle = xlContinuous
            .Weight = xlMedium
            .Color = RGB(198, 208, 207)
        End With
    End If
SafeExit:
End Sub

Private Sub Visual_Preventivos_FormatLastChange(ByVal ws As Worksheet)
    Dim lo As ListObject, dataRange As Range

    On Error Resume Next
    Set lo = ws.ListObjects("tblPrevProximoDetalle")
    If lo Is Nothing Then Exit Sub

    Visual_Preventivos_SetColumnVisible lo, "ACTIVO_EN_FICHA", False
    lo.ListColumns("FECHA_ULTIMO_CAMBIO").Range.ColumnWidth = 13
    lo.ListColumns("OT_ULTIMO_CAMBIO").Range.ColumnWidth = 15
    lo.ListColumns("CODIGO_ULTIMO_CAMBIO").Range.ColumnWidth = 22
    lo.ListColumns("CONDICION_ULTIMO_CAMBIO").Range.ColumnWidth = 20
    lo.ListColumns("RESOLUCION_ULTIMO_CAMBIO").Range.ColumnWidth = 22
    lo.ListColumns("KM_ULTIMO_CAMBIO").Range.ColumnWidth = 17
    lo.ListColumns("KM_DESDE_ULTIMO_CAMBIO").Range.ColumnWidth = 19
    lo.ListColumns("FRECUENCIA_EVALUADA").Range.ColumnWidth = 19
    lo.ListColumns("FUENTE_FRECUENCIA").Range.ColumnWidth = 30
    lo.ListColumns("VIDA_PROYECTADA_MP_PCT").Range.ColumnWidth = 19
    lo.ListColumns("RECOMENDACION_CAMBIO").Range.ColumnWidth = 25

    If Not lo.DataBodyRange Is Nothing Then
        lo.ListColumns("KM_ULTIMO_CAMBIO").DataBodyRange.NumberFormat = "#,##0.0"
        lo.ListColumns("KM_DESDE_ULTIMO_CAMBIO").DataBodyRange.NumberFormat = "#,##0.0"
        lo.ListColumns("FRECUENCIA_EVALUADA").DataBodyRange.NumberFormat = "#,##0.0"
        lo.ListColumns("VIDA_PROYECTADA_MP_PCT").DataBodyRange.NumberFormat = "0.0""%"""
        lo.ListColumns("FUENTE_FRECUENCIA").DataBodyRange.WrapText = True
        lo.ListColumns("RECOMENDACION_CAMBIO").DataBodyRange.WrapText = True

        Set dataRange = lo.ListColumns("RECOMENDACION_CAMBIO").DataBodyRange
        dataRange.FormatConditions.Delete
        With dataRange.FormatConditions.Add(Type:=xlTextString, String:="Corresponde cambiar", TextOperator:=xlContains)
            .Interior.Color = RGB(255, 232, 226)
            .Font.Color = RGB(140, 37, 24)
            .Font.Bold = True
        End With
        With dataRange.FormatConditions.Add(Type:=xlTextString, String:="Revisar necesidad", TextOperator:=xlContains)
            .Interior.Color = RGB(255, 242, 204)
            .Font.Color = RGB(127, 96, 0)
        End With
        With dataRange.FormatConditions.Add(Type:=xlTextString, String:="Cambio reciente", TextOperator:=xlContains)
            .Interior.Color = RGB(226, 239, 218)
            .Font.Color = RGB(53, 102, 60)
        End With
    End If
    On Error GoTo 0
End Sub

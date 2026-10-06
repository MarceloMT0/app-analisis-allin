Attribute VB_Name = "modAllinVisualShared"
Option Explicit

Public Sub Visual_ApplyView(ByVal ws As Worksheet, ByVal zoomValue As Long)
    Dim previousSheet As Object

    On Error Resume Next
    Set previousSheet = ActiveSheet
    ws.Activate
    ActiveWindow.DisplayGridlines = False
    ActiveWindow.FreezePanes = False
    ActiveWindow.SplitRow = 0
    ActiveWindow.SplitColumn = 0
    ActiveWindow.Zoom = zoomValue
    If Not previousSheet Is Nothing Then previousSheet.Activate
    On Error GoTo 0
End Sub

Public Sub Visual_ApplyTitle(ByVal ws As Worksheet, ByVal address As String)
    With ws.Range(address).Font
        .Name = "Aptos Display"
        .Size = 18
        .Bold = True
        .Color = RGB(180, 45, 28)
    End With
End Sub

Public Sub Visual_ApplyTable(ByVal lo As ListObject)
    On Error Resume Next
    lo.ShowTableStyleRowStripes = False
    lo.Range.Font.Name = "Aptos"
    lo.Range.Font.Size = 8
    lo.HeaderRowRange.Interior.Color = RGB(197, 84, 39)
    lo.HeaderRowRange.Font.Color = RGB(255, 255, 255)
    lo.HeaderRowRange.Font.Bold = True
    lo.HeaderRowRange.Borders.Color = RGB(217, 222, 218)
    If Not lo.DataBodyRange Is Nothing Then
        lo.DataBodyRange.Interior.Color = RGB(255, 255, 255)
        lo.DataBodyRange.Borders.Color = RGB(217, 222, 218)
    End If
    On Error GoTo 0
End Sub

Public Sub Visual_ApplyTables(ByVal ws As Worksheet)
    Dim lo As ListObject
    For Each lo In ws.ListObjects
        Visual_ApplyTable lo
    Next lo
End Sub

Public Sub Visual_MoveShape(ByVal ws As Worksheet, ByVal shapeName As String, ByVal anchor As String, ByVal widthValue As Double, ByVal heightValue As Double)
    Dim shp As Shape, cell As Range
    On Error Resume Next
    Set shp = ws.Shapes(shapeName)
    Set cell = ws.Range(anchor)
    If Not shp Is Nothing Then
        shp.Left = cell.Left
        shp.Top = cell.Top
        shp.Width = widthValue
        shp.Height = heightValue
        shp.Placement = xlFreeFloating
        shp.Fill.ForeColor.RGB = RGB(197, 84, 39)
        shp.Line.ForeColor.RGB = RGB(180, 45, 28)
        shp.TextFrame2.TextRange.Font.Name = "Aptos"
        shp.TextFrame2.TextRange.Font.Size = 9
        shp.TextFrame2.TextRange.Font.Bold = msoTrue
        shp.TextFrame2.TextRange.Font.Fill.ForeColor.RGB = RGB(255, 255, 255)
        ' Excel expone estos valores COM como 2=centrado horizontal y
        ' 3=centrado vertical para las autoformas de los botones.
        shp.TextFrame2.TextRange.ParagraphFormat.Alignment = 2
        shp.TextFrame2.VerticalAnchor = 3
        shp.TextFrame2.MarginLeft = 4
        shp.TextFrame2.MarginRight = 4
        shp.TextFrame2.MarginTop = 2
        shp.TextFrame2.MarginBottom = 2
    End If
    On Error GoTo 0
End Sub

Public Sub Visual_CenterShapeInRange(ByVal ws As Worksheet, ByVal shapeName As String, ByVal targetAddress As String, ByVal widthValue As Double, ByVal heightValue As Double)
    Dim shp As Shape, target As Range
    On Error Resume Next
    Set shp = ws.Shapes(shapeName)
    Set target = ws.Range(targetAddress)
    If Not shp Is Nothing And Not target Is Nothing Then
        shp.Left = target.Left + ((target.Width - widthValue) / 2)
        shp.Top = target.Top + ((target.Height - heightValue) / 2)
        shp.Width = widthValue
        shp.Height = heightValue
        shp.Placement = xlFreeFloating
        shp.Fill.ForeColor.RGB = RGB(197, 84, 39)
        shp.Line.ForeColor.RGB = RGB(180, 45, 28)
        shp.TextFrame2.TextRange.Font.Name = "Aptos"
        shp.TextFrame2.TextRange.Font.Size = 9
        shp.TextFrame2.TextRange.Font.Bold = msoTrue
        shp.TextFrame2.TextRange.Font.Fill.ForeColor.RGB = RGB(255, 255, 255)
    End If
    On Error GoTo 0
End Sub

Public Sub Visual_SetShapeAction(ByVal ws As Worksheet, ByVal shapeName As String, ByVal macroName As String)
    On Error Resume Next
    ws.Shapes(shapeName).OnAction = macroName
    On Error GoTo 0
End Sub

Public Sub Visual_MoveChart(ByVal ws As Worksheet, ByVal chartName As String, ByVal targetAddress As String)
    Dim co As ChartObject, target As Range
    On Error Resume Next
    Set co = ws.ChartObjects(chartName)
    Set target = ws.Range(targetAddress)
    If Not co Is Nothing Then
        co.Left = target.Left
        co.Top = target.Top
        co.Width = target.Width
        co.Height = target.Height
        co.Placement = xlFreeFloating
        With co.Chart.ChartArea.Format
            .Fill.ForeColor.RGB = RGB(255, 255, 255)
            .Line.ForeColor.RGB = RGB(217, 222, 218)
        End With
        co.Chart.ChartArea.Font.Name = "Aptos"
    End If
    On Error GoTo 0
End Sub

Public Sub Visual_ApplyCanvas(ByVal ws As Worksheet, ByVal targetAddress As String)
    With ws.Range(targetAddress)
        .Interior.Color = RGB(248, 249, 245)
        .Font.Name = "Aptos"
        .Font.Color = RGB(35, 44, 43)
    End With
End Sub

Attribute VB_Name = "modAllinVisualProyeccion"
Option Explicit

Public Sub Visual_Proyeccion_Apply()
    Dim names As Variant, item As Variant, ws As Worksheet
    names = Array("Consulta Proyeccion", "Demanda Componentes", "Detalle Codigos", "Preventivos Proyectados", "Demanda Historica", "Calidad y Exclusiones", "Metodologia")
    For Each item In names
        Set ws = ThisWorkbook.Worksheets(CStr(item))
        Visual_ApplyTitle ws, "A1"
        Visual_ApplyTables ws
        Visual_ApplyView ws, 90
    Next item
    Set ws = ThisWorkbook.Worksheets("Consulta Proyeccion")
    Visual_MoveShape ws, "btnProyActualizar", "M1", 105, 22
    Visual_MoveShape ws, "btnProyLimpiar", "P1", 110, 22
    Visual_MoveShape ws, "btnProyDemanda", "M3", 105, 22
    Visual_MoveShape ws, "btnProyPreventivos", "P3", 110, 22
    Visual_MoveShape ws, "btnProyCodigos", "M5", 105, 22
    Visual_MoveShape ws, "btnProyCalidad", "P5", 110, 22
    Visual_MoveChart ws, "chtV5PRMes", "A16:H31"
    Visual_MoveChart ws, "chtV5PRComponentes", "K16:P31"
    Visual_MoveChart ws, "chtV5PRSistemas", "A39:H54"
    Visual_MoveChart ws, "chtV5PRFamilias", "K39:P54"
    Visual_MoveChart ws, "chtV5PRSemanal", "A62:M76"
    Visual_ApplyView ws, 90
End Sub

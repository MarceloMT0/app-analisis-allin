Attribute VB_Name = "modAllinVisualFicha"
Option Explicit

Public Sub Visual_Ficha_Apply()
    Dim fp As Worksheet, fc As Worksheet
    Set fp = ThisWorkbook.Worksheets("Ficha Preventivo")
    Set fc = ThisWorkbook.Worksheets("Ficha Componente")
    Visual_ApplyTitle fp, "A1"
    Visual_ApplyTitle fc, "A1"
    Visual_MoveShape fp, "btnFichaPrevActualizar", "E4", 110, 22
    Visual_MoveShape fp, "btnFichaPrevComponente", "G4", 125, 22
    Visual_MoveShape fp, "btnFichaPrevAplicar", "J36", 105, 22
    Visual_MoveShape fp, "btnFichaPrevLimpiar", "L36", 105, 22
    Visual_MoveShape fc, "btnFichaCompActualizar", "O3", 108, 22
    Visual_MoveShape fc, "btnFichaCompLimpiar", "Q3", 94, 22
    Visual_MoveChart fp, "chtFPDistribucion", "A21:D32"
    Visual_MoveChart fp, "chtFPRanking", "J21:R32"
    Visual_ApplyTables fp
    Visual_ApplyTables fc
    Visual_ApplyView fp, 65
End Sub

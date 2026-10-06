Attribute VB_Name = "modAllinV5Final"
Option Explicit

Private Const C_BG As Long = &HF5F9F8
Private Const C_RED As Long = &H1C2DB4
Private Const C_ORANGE As Long = &H2C76D7
Private Const C_HEADER As Long = &H2754C5
Private Const C_GRID As Long = &HD0C6C6
Private Const C_SOFT As Long = &H75A0E0

Private gAGTarget As String
Private gACTarget As String
Private gDetalleReturnSheet As String
Private Const SR_HEADER_ROW As Long = 10
Private Const SR_FIRST_DATA_ROW As Long = 11
Private gFichaSilent As Boolean
Private gFichaLastError As String

Public Sub AllinGeneral()
    AllinGeneral_ActualizarTodo
End Sub

Public Sub AllinComponentes()
    AllinComponentes_ActualizarTodo
End Sub

Public Sub AllinGeneral_ActualizarTodo()
    gAGTarget = "TODO"
    AllinGeneral_AplicarFiltros
End Sub

Public Sub AllinGeneral_ActualizarEvolucion()
    gAGTarget = "EVOLUCION"
    AllinGeneral_AplicarFiltros
End Sub

Public Sub AllinGeneral_ActualizarRanking()
    gAGTarget = "RANKING"
    AllinGeneral_AplicarFiltros
End Sub

Public Sub AllinGeneral_ActualizarPareto()
    gAGTarget = "PARETO"
    AllinGeneral_AplicarFiltros
End Sub

Public Sub AllinGeneral_ActualizarMatriz()
    gAGTarget = "MATRIZ"
    AllinGeneral_AplicarFiltros
End Sub

Public Sub AllinComponentes_ActualizarTodo()
    gACTarget = "TODO"
    AllinComponentes_AplicarFiltros
End Sub

Public Sub AllinComponentes_ActualizarConsumo()
    gACTarget = "CONSUMO"
    AllinComponentes_AplicarFiltros
End Sub

Public Sub AllinComponentes_ActualizarRanking()
    gACTarget = "RANKING"
    AllinComponentes_AplicarFiltros
End Sub

Public Sub AllinComponentes_ActualizarDetalle()
    gACTarget = "DETALLE"
    AllinComponentes_AplicarFiltros
End Sub

Public Sub AllinGeneral_VerCompletoEvolucion()
    ShowTimeDetail "Analisis General", False
End Sub

Public Sub AllinComponentes_VerCompletoConsumo()
    ShowTimeDetail "Analisis Componentes", True
End Sub

Public Sub AllinComponentes_VerCompletoRanking()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Analisis Componentes")
    ShowCurrentTableDetail "Analisis Componentes", "tblV5ACRanking", "Ranking completo - " & CleanText(UiRange(ws, "uiACComponente", "B5").Value), "GRUPO", MetricOutputName(DefaultText(UiRange(ws, "uiACMetricaRanking", "D38").Value, "SALIDAS")), "A9", "G9"
End Sub

Public Sub AllinComponentes_VerCompletoDetalle()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Analisis Componentes")
    ShowCurrentTableDetail "Analisis Componentes", "tblV5ACDetalle", "Detalle completo - " & CleanText(UiRange(ws, "uiACComponente", "A5").Value), "", "", "A9", ""
End Sub

Public Sub AllinSalidasRepetidas()
    AllinSalidasRepetidas_AplicarFiltros
End Sub

Public Sub AllinSalidasRepetidas_AplicarFiltros()
    Dim ws As Worksheet, src As ListObject, detailSrc As ListObject, matches As Collection
    Dim data As Variant, pads As Object, i As Long, r As Long, critical As Long
    Dim idxPad As Long, idxSeverity As Long, failNumber As Long, failDescription As String
    Dim lastRow As Long

    On Error GoTo Fail
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Salidas Repetidas")
    DeleteObjectsByPrefix ws, "tblV5SR", "chtV5SR"
    lastRow = ws.Cells(ws.Rows.Count, "A").End(xlUp).Row
    If lastRow < SR_HEADER_ROW Then lastRow = SR_HEADER_ROW
    On Error Resume Next
    If ws.AutoFilterMode Then ws.AutoFilterMode = False
    ws.Cells.ClearOutline
    On Error GoTo Fail
    ws.Range("A" & SR_HEADER_ROW & ":Q" & lastRow).Clear
    ws.Range("J3:Q8").UnMerge
    ws.Range("J3:Q8").Clear
    PaintSRCriteria ws

    Set src = FindBestTable(Array("tblSRVistaCasos"))
    Set detailSrc = FindBestTable(Array("tblSRVistaDetalle"))
    If src Is Nothing Or src.DataBodyRange Is Nothing Then
        PaintMessage ws, "A13", "No se encontraron casos calculados", "Regenera el archivo para crear el cache jerarquico de salidas repetidas."
        GoTo Done
    End If
    Set matches = CollectSRVistaMatches(src, ws)
    data = src.DataBodyRange.Value
    idxPad = ColumnIndex(src, "PADRON")
    idxSeverity = ColumnIndex(src, "SEVERIDAD")
    Set pads = CreateObject("Scripting.Dictionary")
    For i = 1 To matches.Count
        r = CLng(matches(i))
        If CleanKey(GetCell(data, r, idxSeverity)) = "CRITICO" Then critical = critical + 1
        AddUnique pads, CleanKey(GetCell(data, r, idxPad))
    Next i
    PaintSRVistaCards ws, pads.Count, matches.Count, critical
    WriteSRHierarchy ws, src, detailSrc, matches, 200
Done:
    ApplyVisualProfileSafe "ANALISIS"
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    failNumber = Err.Number
    failDescription = Err.Description
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    On Error Resume Next
    ThisWorkbook.Worksheets("Salidas Repetidas").Range("R12").Value = "ERROR " & failNumber & ": " & failDescription
    On Error GoTo 0
    If Application.Visible Then MsgBox "No se pudo actualizar Salidas Repetidas." & vbCrLf & failDescription, vbExclamation, "Allin V5"
End Sub

Public Sub AllinSalidasRepetidas_LimpiarFiltros()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Salidas Repetidas")
    ws.Range("B3,D3,F3,H3").ClearContents
    ws.Range("B3,D3").Value = "TODOS"
    AllinSalidasRepetidas_AplicarFiltros
End Sub

Public Sub AllinSalidasRepetidas_VerCompleto()
    Dim ws As Worksheet, dst As Worksheet, src As ListObject, detailSrc As ListObject, matches As Collection
    On Error GoTo Fail
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Salidas Repetidas")
    Set src = FindBestTable(Array("tblSRVistaCasos"))
    Set detailSrc = FindBestTable(Array("tblSRVistaDetalle"))
    If src Is Nothing Or src.DataBodyRange Is Nothing Then Err.Raise 5, , "Falta tblSRVistaCasos"
    If detailSrc Is Nothing Then Err.Raise 5, , "Falta tblSRVistaDetalle"
    Set matches = CollectSRVistaMatches(src, ws)
    Set dst = GetOrCreateDetailSheet()
    gDetalleReturnSheet = "Salidas Repetidas"
    PrepareDetailSheet dst, "Salidas repetidas - movimientos completos", "Salidas Repetidas", "CASOS", "SALIDAS REPETIDAS", matches.Count
    WriteSRFullDetail dst, src, detailSrc, matches, "A9", "tblV5DetalleAnalisis"
    dst.Activate
Done:
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    MsgBox "No se pudo abrir el detalle completo." & vbCrLf & Err.Description, vbExclamation, "Allin V5"
End Sub

Private Sub AllinProyeccion()
    AllinProyeccion_Actualizar
End Sub

Public Sub AllinProyeccion_Actualizar()
    Dim ws As Worksheet, loPrev As ListObject, loHist As ListObject, loQuality As ListObject
    Dim prev As Variant, hist As Variant, qualityData As Variant, oldCalculation As XlCalculation
    Dim fIni As Double, fFin As Double, horizon As String, fam As String, sis As String, comp As String, unitFilter As String
    Dim sourceFilter As String, metricMode As String, metricLabel As String, days As Long, i As Long
    Dim monthly As Object, weekly As Object, systems As Object, families As Object, components As Object
    Dim pads As Object, mpEvents As Object, immediateEvents As Object, componentSet As Object, needs As Object, attention As Object
    Dim idxDate As Long, idxFam As Long, idxSis As Long, idxComp As Long, idxUnit As Long, idxQty As Long
    Dim idxPad As Long, idxMp As Long, idxOcc As Long, idxState As Long, idxPrevCost As Long
    Dim idxSuggested As Long, idxSuggestionSource As Long, idxSuggestionState As Long
    Dim idxDaily As Long, idxHistSource As Long, idxConfidence As Long, idxProjectedEvents90 As Long
    Dim idxMedianQty As Long, idxHistCostDaily As Long, idxType As Long, idxQFam As Long, idxQSis As Long, idxQComp As Long
    Dim qty As Double, estimatedCost As Double, dailyEvents As Double, projectedEvents As Double, dailyCost As Double
    Dim totalPrevQty As Double, totalHistQty As Double, totalPrevEvents As Double, totalHistEvents As Double
    Dim totalPrevCost As Double, totalHistCost As Double, pricedEvents As Double, unpricedEvents As Double, costCoverage As Double
    Dim noEstimate As Long, pendingCodes As Object, k As String, eventDate As Double, includeImmediate As Boolean
    Dim startDate As Date, endDate As Date, bucketStart As Date, bucketEnd As Date, overlapStart As Date, overlapEnd As Date, bucketDays As Long
    Dim quantityComparable As Boolean, failNumber As Long, failDescription As String
    On Error GoTo Fail
    oldCalculation = Application.Calculation
    Application.Calculation = xlCalculationManual
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Consulta Proyeccion")
    DeleteObjectsByPrefix ws, "tblV5PR", "chtV5PR"
    ClearOutputRange ws, "A6:V12"
    ClearOutputRange ws, "A14:V130"
    ClearOutputRange ws, "W1:AT800"

    horizon = DefaultText(ws.Range("B3").Value, "90 DIAS")
    fIni = DateNumber(ws.Range("D3").Value)
    If fIni <= 0 Then fIni = DateNumber(GetProyMethodValue("FECHA_CORTE", Date))
    If horizon <> "PERSONALIZADO" Then
        days = CLng(Val(horizon)): If days <= 0 Then days = 90
        fFin = fIni + days - 1
    Else
        fFin = DateNumber(ws.Range("D4").Value)
        If fFin < fIni Then fFin = fIni + 89
        days = CLng(fFin - fIni + 1)
        If days > 730 Then days = 730: fFin = fIni + 729
    End If
    ws.Range("D3").Value = CDate(fIni): ws.Range("D4").Value = CDate(fFin)
    ws.Range("D3:D4").NumberFormatLocal = "dd/mm/aaaa"
    fam = CleanKey(ws.Range("F3").Value): sis = CleanKey(ws.Range("H3").Value)
    comp = CleanKey(ws.Range("J3").Value): unitFilter = CleanKey(ws.Range("L3").Value)
    sourceFilter = CleanKey(ws.Range("B5").Value): metricMode = CleanKey(ws.Range("D5").Value)
    If metricMode <> "EVENTOS" And metricMode <> "CANTIDAD" Then metricMode = "COSTO"
    quantityComparable = Not (metricMode = "CANTIDAD" And (unitFilter = "" Or unitFilter = "TODOS"))
    metricLabel = IIf(metricMode = "COSTO", "costo estimado", IIf(metricMode = "EVENTOS", "eventos", "cantidad"))

    Set monthly = CreateObject("Scripting.Dictionary"): Set weekly = CreateObject("Scripting.Dictionary")
    Set systems = CreateObject("Scripting.Dictionary"): Set families = CreateObject("Scripting.Dictionary")
    Set components = CreateObject("Scripting.Dictionary"): Set pads = CreateObject("Scripting.Dictionary")
    Set mpEvents = CreateObject("Scripting.Dictionary"): Set immediateEvents = CreateObject("Scripting.Dictionary")
    Set componentSet = CreateObject("Scripting.Dictionary"): Set needs = CreateObject("Scripting.Dictionary")
    Set attention = CreateObject("Scripting.Dictionary"): Set pendingCodes = CreateObject("Scripting.Dictionary")

    Set loPrev = FindBestTable(Array("tblProyPreventivos"))
    If Not loPrev Is Nothing Then
        If Not loPrev.DataBodyRange Is Nothing And (sourceFilter = "" Or sourceFilter = "TODOS" Or sourceFilter = "PREVENTIVA") Then
            prev = loPrev.DataBodyRange.Value
            idxDate = ColumnIndex(loPrev, "FECHA_PROYECTADA"): idxFam = ColumnIndex(loPrev, "FAMILIA")
            idxSis = ColumnIndex(loPrev, "SISTEMA"): idxComp = ColumnIndex(loPrev, "COMPONENTE")
            idxUnit = ColumnIndex(loPrev, "UNIDAD"): idxQty = ColumnIndex(loPrev, "CANTIDAD")
            idxPad = ColumnIndex(loPrev, "PADRON"): idxMp = ColumnIndex(loPrev, "MP_PROYECTADO")
            idxOcc = ColumnIndex(loPrev, "OCURRENCIA"): idxState = ColumnIndex(loPrev, "ESTADO")
            idxPrevCost = ColumnIndex(loPrev, "COSTO_ESTIMADO")
            idxSuggested = ColumnIndex(loPrev, "CODIGO_NUEVO_SUGERIDO")
            idxSuggestionSource = ColumnIndex(loPrev, "FUENTE_CODIGO_SUGERIDO")
            idxSuggestionState = ColumnIndex(loPrev, "ESTADO_CODIGO_SUGERIDO")
            For i = 1 To UBound(prev, 1)
                eventDate = DateNumber(GetCell(prev, i, idxDate))
                includeImmediate = (CleanKey(GetCell(prev, i, idxState)) = "INMEDIATO")
                If (includeImmediate Or (eventDate >= fIni And eventDate <= fFin)) And _
                   PassProjectionFilters(prev, i, idxFam, fam, idxSis, sis, idxComp, comp, idxUnit, unitFilter) Then
                    qty = NumVal(GetCell(prev, i, idxQty)): estimatedCost = NumVal(GetCell(prev, i, idxPrevCost))
                    totalPrevQty = totalPrevQty + qty: totalPrevEvents = totalPrevEvents + 1
                    If estimatedCost > 0 Then totalPrevCost = totalPrevCost + estimatedCost: pricedEvents = pricedEvents + 1 Else unpricedEvents = unpricedEvents + 1
                    AddUnique pads, CleanKey(GetCell(prev, i, idxPad)): AddUnique componentSet, CleanKey(GetCell(prev, i, idxComp))
                    k = CleanText(GetCell(prev, i, idxPad)) & "|" & CleanText(GetCell(prev, i, idxMp)) & "|" & CleanText(GetCell(prev, i, idxOcc))
                    AddUnique mpEvents, k: If includeImmediate Then AddUnique immediateEvents, k
                    If CleanKey(GetCell(prev, i, idxSuggestionState)) <> "RESUELTO" Then AddUnique pendingCodes, CleanText(GetCell(prev, i, idxPad)) & "|" & CleanText(GetCell(prev, i, idxComp))
                    AddProyMetric components, CleanText(GetCell(prev, i, idxComp)), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric systems, CleanText(GetCell(prev, i, idxSis)), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric families, CleanText(GetCell(prev, i, idxFam)), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric monthly, Format$(CDate(eventDate), "yyyy-mm"), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric weekly, ProyWeekKey(CDate(eventDate)), qty, 0, 1, 0, estimatedCost, 0
                    k = Format$(CDate(eventDate), "yyyymmdd") & "|" & CleanText(GetCell(prev, i, idxComp)) & "|" & _
                        CleanText(GetCell(prev, i, idxSuggested)) & "|" & CleanText(GetCell(prev, i, idxUnit)) & "|" & _
                        CleanText(GetCell(prev, i, idxMp)) & "|" & CleanText(GetCell(prev, i, idxState))
                    AddProjectionNeed needs, k, eventDate, GetCell(prev, i, idxComp), GetCell(prev, i, idxSuggested), qty, _
                        GetCell(prev, i, idxUnit), GetCell(prev, i, idxPad), GetCell(prev, i, idxMp), _
                        GetCell(prev, i, idxSuggestionSource), estimatedCost, GetCell(prev, i, idxState)
                End If
            Next i
        End If
    End If

    Set loHist = FindBestTable(Array("tblProyHistorica"))
    If Not loHist Is Nothing Then
        If Not loHist.DataBodyRange Is Nothing And (sourceFilter = "" Or sourceFilter = "TODOS" Or sourceFilter = "HISTORICA") Then
            hist = loHist.DataBodyRange.Value
            idxFam = ColumnIndex(loHist, "FAMILIA"): idxSis = ColumnIndex(loHist, "SISTEMA")
            idxComp = ColumnIndex(loHist, "COMPONENTE"): idxUnit = ColumnIndex(loHist, "UNIDAD")
            idxDaily = ColumnIndex(loHist, "DEMANDA_DIARIA"): idxHistSource = ColumnIndex(loHist, "FUENTE")
            idxConfidence = ColumnIndex(loHist, "CONFIANZA"): idxProjectedEvents90 = ColumnIndex(loHist, "EVENTOS_PROYECTADOS_90D")
            idxMedianQty = ColumnIndex(loHist, "MEDIANA_CANTIDAD"): idxHistCostDaily = ColumnIndex(loHist, "COSTO_DIARIO")
            For i = 1 To UBound(hist, 1)
                If PassProjectionFilters(hist, i, idxFam, fam, idxSis, sis, idxComp, comp, idxUnit, unitFilter) Then
                    If CleanKey(GetCell(hist, i, idxConfidence)) = "SIN ESTIMACION" Then
                        noEstimate = noEstimate + 1
                    Else
                        qty = NumVal(GetCell(hist, i, idxDaily)) * days
                        dailyEvents = NumVal(GetCell(hist, i, idxProjectedEvents90)) / 90
                        If dailyEvents <= 0 And NumVal(GetCell(hist, i, idxMedianQty)) > 0 Then dailyEvents = NumVal(GetCell(hist, i, idxDaily)) / NumVal(GetCell(hist, i, idxMedianQty))
                        projectedEvents = dailyEvents * days: dailyCost = NumVal(GetCell(hist, i, idxHistCostDaily))
                        estimatedCost = dailyCost * days
                        totalHistQty = totalHistQty + qty: totalHistEvents = totalHistEvents + projectedEvents
                        If estimatedCost > 0 Then totalHistCost = totalHistCost + estimatedCost: pricedEvents = pricedEvents + projectedEvents Else unpricedEvents = unpricedEvents + projectedEvents
                        AddUnique componentSet, CleanKey(GetCell(hist, i, idxComp))
                        AddProyMetric components, CleanText(GetCell(hist, i, idxComp)), 0, qty, 0, projectedEvents, 0, estimatedCost
                        AddProyMetric systems, CleanText(GetCell(hist, i, idxSis)), 0, qty, 0, projectedEvents, 0, estimatedCost
                        AddProyMetric families, CleanText(GetCell(hist, i, idxFam)), 0, qty, 0, projectedEvents, 0, estimatedCost
                        startDate = CDate(fIni): endDate = CDate(fFin)
                        bucketStart = DateSerial(Year(startDate), Month(startDate), 1)
                        Do While bucketStart <= endDate
                            bucketEnd = DateSerial(Year(bucketStart), Month(bucketStart) + 1, 0)
                            If bucketStart < startDate Then overlapStart = startDate Else overlapStart = bucketStart
                            If bucketEnd > endDate Then overlapEnd = endDate Else overlapEnd = bucketEnd
                            bucketDays = DateDiff("d", overlapStart, overlapEnd) + 1
                            If bucketDays > 0 Then AddProyMetric monthly, Format$(bucketStart, "yyyy-mm"), 0, NumVal(GetCell(hist, i, idxDaily)) * bucketDays, 0, dailyEvents * bucketDays, 0, dailyCost * bucketDays
                            bucketStart = DateAdd("m", 1, bucketStart)
                        Loop
                        bucketStart = startDate - Weekday(startDate, vbMonday) + 1
                        Do While bucketStart <= endDate
                            bucketEnd = DateAdd("d", 6, bucketStart)
                            If bucketStart < startDate Then overlapStart = startDate Else overlapStart = bucketStart
                            If bucketEnd > endDate Then overlapEnd = endDate Else overlapEnd = bucketEnd
                            bucketDays = DateDiff("d", overlapStart, overlapEnd) + 1
                            If bucketDays > 0 Then AddProyMetric weekly, Format$(bucketStart, "yyyy-mm-dd"), 0, NumVal(GetCell(hist, i, idxDaily)) * bucketDays, 0, dailyEvents * bucketDays, 0, dailyCost * bucketDays
                            bucketStart = DateAdd("d", 7, bucketStart)
                        Loop
                    End If
                End If
            Next i
        End If
    End If

    Set loQuality = FindBestTable(Array("tblProyCalidad"))
    If Not loQuality Is Nothing Then
        If Not loQuality.DataBodyRange Is Nothing Then
            qualityData = loQuality.DataBodyRange.Value
            idxType = ColumnIndex(loQuality, "TIPO"): idxQFam = ColumnIndex(loQuality, "FAMILIA")
            idxQSis = ColumnIndex(loQuality, "SISTEMA"): idxQComp = ColumnIndex(loQuality, "COMPONENTE")
            For i = 1 To UBound(qualityData, 1)
                If PassProjectionQualityFilters(qualityData, i, idxQFam, fam, idxQSis, sis, idxQComp, comp) Then
                    k = CleanKey(GetCell(qualityData, i, idxType))
                    Select Case k
                        Case "CODIGO_MAESTRO_AMBIGUO", "CODIGO_NUEVO_NO_RESUELTO", "CODIGO_NUEVO_SIN_PRECIO", _
                             "SALIDA_NUEVA_INCOMPLETA", "MP_SIN_PAQUETE_COMPONENTES", "BUS_SIN_PROMEDIO", _
                             "UNIDAD_NO_RESUELTA", "FAMILIA_SIN_SECUENCIA_MP", "BUS_SIN_ULTIMO_MP", _
                             "KM_ANCLA_ULTIMO_MP_INVALIDO", "ASOCIACION_MP_AMBIGUA", "HISTORIAL_INSUFICIENTE"
                            AddCount attention, k
                    End Select
                End If
            Next i
        End If
    End If

    If pricedEvents + unpricedEvents > 0 Then costCoverage = pricedEvents / (pricedEvents + unpricedEvents)
    If metricMode = "COSTO" Then
        PaintCards ws, Array("Costo total (PEN)", "Costo preventivo", "Costo historico", "Cobertura de precios", "Padrones", "MPs proyectados", "Necesidades inmediatas", "Codigos nuevos pendientes"), _
            Array(totalPrevCost + totalHistCost, totalPrevCost, totalHistCost, costCoverage, pads.Count, mpEvents.Count, immediateEvents.Count, pendingCodes.Count), 4, 2
        ws.Range("A7,E7,I7").NumberFormat = """S/ ""#,##0.00": ws.Range("M7").NumberFormat = "0.0%"
    ElseIf metricMode = "EVENTOS" Then
        PaintCards ws, Array("Eventos totales", "Preventivos", "Historicos", "Padrones", "Componentes", "MPs", "Inmediatos", "Sin estimacion"), _
            Array(totalPrevEvents + totalHistEvents, totalPrevEvents, totalHistEvents, pads.Count, componentSet.Count, mpEvents.Count, immediateEvents.Count, noEstimate), 4, 2
    ElseIf quantityComparable Then
        PaintCards ws, Array("Cantidad total", "Preventiva", "Historica", "Componentes", "Padrones", "MPs", "Inmediatos", "Registros sin precio"), _
            Array(totalPrevQty + totalHistQty, totalPrevQty, totalHistQty, componentSet.Count, pads.Count, mpEvents.Count, immediateEvents.Count, unpricedEvents), 4, 2
    Else
        PaintCards ws, Array("Cantidad", "Preventiva", "Historica", "Componentes", "Padrones", "MPs", "Inmediatos", "Registros sin precio"), _
            Array("Seleccione una unidad", "", "", componentSet.Count, pads.Count, mpEvents.Count, immediateEvents.Count, unpricedEvents), 4, 2
        PaintMessage ws, "A12", "Seleccione una unidad para comparar cantidades", "No se suman KG, GL, UN, UND u otras unidades incompatibles."
    End If
    PaintProyMethodCard ws, days

    If quantityComparable Or metricMode <> "CANTIDAD" Then
        SectionTitle ws, "A14", "Demanda por mes: preventiva e historica"
        WriteProyMetricTable ws, monthly, 999, "W2", "tblV5PRMes", "PERIODO", True, metricMode
        AddProyTwoSeriesChart ws, "chtV5PRMes", "tblV5PRMes", "PERIODO", "A16", "Demanda mensual por " & metricLabel, xlColumnClustered, 620, 220
        SectionTitle ws, "K14", "Top componentes por " & metricLabel
        WriteProyMetricTable ws, components, 10, "AB2", "tblV5PRComponentes", "COMPONENTE", False, metricMode
        AddProyTotalChart ws, "chtV5PRComponentes", "tblV5PRComponentes", "COMPONENTE", "K16", "Top componentes por " & metricLabel, xlBarClustered, 470, 220
        SectionTitle ws, "A37", "Demanda por sistema"
        WriteProyMetricTable ws, systems, 12, "AL2", "tblV5PRSistemas", "SISTEMA", False, metricMode
        AddProyTotalChart ws, "chtV5PRSistemas", "tblV5PRSistemas", "SISTEMA", "A39", "Demanda por sistema - " & metricLabel, xlBarClustered, 620, 220
        SectionTitle ws, "K37", "Demanda por familia"
        WriteProyMetricTable ws, families, 12, "AG2", "tblV5PRFamilias", "FAMILIA", False, metricMode
        AddProyTotalChart ws, "chtV5PRFamilias", "tblV5PRFamilias", "FAMILIA", "K39", "Demanda por familia - " & metricLabel, xlBarClustered, 470, 220
        SectionTitle ws, "A60", "Necesidades por semana"
        WriteProyMetricTable ws, weekly, 999, "AQ2", "tblV5PRSemanal", "SEMANA_INICIO", True, metricMode
        AddProyTwoSeriesChart ws, "chtV5PRSemanal", "tblV5PRSemanal", "SEMANA_INICIO", "A62", "Necesidades semanales por " & metricLabel, xlColumnClustered, 1090, 210
        If metricMode = "COSTO" Then FormatProjectionCostCharts ws
    End If
    SectionTitle ws, "A84", "Proximas necesidades preventivas"
    WriteProjectionNeeds ws, needs, "A87", "tblV5PRNecesidades", 40
    SectionTitle ws, "L84", "Atencion requerida"
    WriteProjectionAttention ws, attention, "L87", "tblV5PRAtencion"
    ws.Columns("W:AT").Hidden = True
Done:
    ApplyVisualProfileSafe "PROYECCION"
    Application.Calculation = oldCalculation
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    failNumber = Err.Number: failDescription = Err.Description
    Application.Calculation = oldCalculation
    Application.EnableEvents = True: Application.ScreenUpdating = True
    If Application.Visible Then MsgBox "No se pudo actualizar Consulta Proyeccion." & vbCrLf & failDescription, vbExclamation, "Allin V5"
    Err.Raise failNumber, "AllinProyeccion_Actualizar", failDescription
End Sub

Public Sub AllinProyeccion_Limpiar()
    Dim ws As Worksheet, cutoff As Variant
    Set ws = ThisWorkbook.Worksheets("Consulta Proyeccion")
    cutoff = GetProyMethodValue("FECHA_CORTE", Date)
    ws.Range("B3").Value = "90 DIAS": ws.Range("D3").Value = cutoff: ws.Range("D4").Value = CDate(cutoff) + 89
    ws.Range("F3").Value = "TODOS": ws.Range("H3").Value = "TODOS": ws.Range("J3").Value = "TODOS"
    ws.Range("L3").Value = "TODOS": ws.Range("B5").Value = "TODOS": ws.Range("D5").Value = "COSTO"
    AllinProyeccion_Actualizar
End Sub

Public Sub AllinProyeccion_VerDemanda(): ThisWorkbook.Worksheets("Demanda Componentes").Activate: End Sub
Public Sub AllinProyeccion_VerPreventivos(): ThisWorkbook.Worksheets("Preventivos Proyectados").Activate: End Sub
Public Sub AllinProyeccion_VerCodigos(): ThisWorkbook.Worksheets("Detalle Codigos").Activate: End Sub
Public Sub AllinProyeccion_VerCalidad(): ThisWorkbook.Worksheets("Calidad y Exclusiones").Activate: End Sub

Private Function PassProjectionFilters(ByRef data As Variant, ByVal rowIndex As Long, ByVal idxFamily As Long, ByVal familyFilter As String, _
                                       ByVal idxSystem As Long, ByVal systemFilter As String, ByVal idxComponent As Long, ByVal componentFilter As String, _
                                       ByVal idxUnit As Long, ByVal unitFilter As String) As Boolean
    If Len(familyFilter) > 0 And familyFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxFamily)) <> familyFilter Then Exit Function
    If Len(systemFilter) > 0 And systemFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxSystem)) <> systemFilter Then Exit Function
    If Len(componentFilter) > 0 And componentFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxComponent)) <> componentFilter Then Exit Function
    If Len(unitFilter) > 0 And unitFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxUnit)) <> unitFilter Then Exit Function
    PassProjectionFilters = True
End Function

Private Function PassProjectionQualityFilters(ByRef data As Variant, ByVal rowIndex As Long, ByVal idxFamily As Long, ByVal familyFilter As String, _
                                              ByVal idxSystem As Long, ByVal systemFilter As String, ByVal idxComponent As Long, ByVal componentFilter As String) As Boolean
    If Len(familyFilter) > 0 And familyFilter <> "TODOS" And idxFamily > 0 Then If Len(CleanKey(GetCell(data, rowIndex, idxFamily))) > 0 And CleanKey(GetCell(data, rowIndex, idxFamily)) <> familyFilter Then Exit Function
    If Len(systemFilter) > 0 And systemFilter <> "TODOS" And idxSystem > 0 Then If Len(CleanKey(GetCell(data, rowIndex, idxSystem))) > 0 And CleanKey(GetCell(data, rowIndex, idxSystem)) <> systemFilter Then Exit Function
    If Len(componentFilter) > 0 And componentFilter <> "TODOS" And idxComponent > 0 Then If Len(CleanKey(GetCell(data, rowIndex, idxComponent))) > 0 And CleanKey(GetCell(data, rowIndex, idxComponent)) <> componentFilter Then Exit Function
    PassProjectionQualityFilters = True
End Function

Private Function ProyWeekKey(ByVal d As Date) As String
    ProyWeekKey = Format$(d - Weekday(d, vbMonday) + 1, "yyyy-mm-dd")
End Function

Private Sub AddCount(ByVal d As Object, ByVal keyText As String)
    If Len(keyText) = 0 Then Exit Sub
    If d.Exists(keyText) Then d(keyText) = CLng(d(keyText)) + 1 Else d.Add keyText, 1
End Sub

Private Sub AddProjectionNeed(ByVal d As Object, ByVal needKey As String, ByVal requiredDate As Double, ByVal componentValue As Variant, _
                              ByVal codeValue As Variant, ByVal qty As Double, ByVal unitValue As Variant, ByVal padronValue As Variant, _
                              ByVal mpValue As Variant, ByVal sourceValue As Variant, ByVal costValue As Double, ByVal stateValue As Variant)
    Dim a As Variant
    If d.Exists(needKey) Then a = d(needKey) Else a = Array(requiredDate, CleanText(componentValue), CleanText(codeValue), 0#, CleanText(unitValue), "", "", CleanText(sourceValue), 0#, CleanText(stateValue))
    a(3) = CDbl(a(3)) + qty: a(5) = AppendUniqueProy(CStr(a(5)), padronValue): a(6) = AppendUniqueProy(CStr(a(6)), mpValue): a(8) = CDbl(a(8)) + costValue
    d(needKey) = a
End Sub

Private Sub WriteProjectionNeeds(ByVal ws As Worksheet, ByVal d As Object, ByVal addr As String, ByVal tableName As String, ByVal maxRows As Long)
    Dim keys As Variant, out As Variant, rows As Long, i As Long, j As Long, tmp As Variant, a As Variant, ai As Variant, aj As Variant, dst As Range, lo As ListObject
    If d.Count = 0 Then Exit Sub
    keys = d.keys
    For i = LBound(keys) To UBound(keys) - 1
        For j = i + 1 To UBound(keys)
            ai = d(keys(i)): aj = d(keys(j))
            If CDbl(aj(0)) < CDbl(ai(0)) Then tmp = keys(i): keys(i) = keys(j): keys(j) = tmp
        Next j
    Next i
    rows = WorksheetFunction.Min(maxRows, d.Count): ReDim out(1 To rows + 1, 1 To 10)
    out(1, 1) = "FECHA": out(1, 2) = "COMPONENTE": out(1, 3) = "CODIGO_SUGERIDO": out(1, 4) = "CANTIDAD": out(1, 5) = "UNIDAD"
    out(1, 6) = "PADRONES": out(1, 7) = "MP": out(1, 8) = "FUENTE": out(1, 9) = "COSTO": out(1, 10) = "ESTADO"
    For i = 1 To rows
        a = d(keys(i - 1)): out(i + 1, 1) = CDate(a(0)): out(i + 1, 2) = a(1): out(i + 1, 3) = a(2): out(i + 1, 4) = a(3): out(i + 1, 5) = a(4)
        out(i + 1, 6) = Replace(CStr(a(5)), "|", ", "): out(i + 1, 7) = Replace(CStr(a(6)), "|", ", "): out(i + 1, 8) = a(7): out(i + 1, 9) = a(8): out(i + 1, 10) = a(9)
    Next i
    Set dst = ws.Range(addr).Resize(rows + 1, 10): dst.Value = out
    Set lo = ws.ListObjects.Add(xlSrcRange, dst, , xlYes): lo.Name = tableName: StyleTable lo
    lo.ListColumns("FECHA").Range.NumberFormat = "dd/mm/yyyy": lo.ListColumns("COSTO").Range.NumberFormat = """S/ ""#,##0.00"
End Sub

Private Sub WriteProjectionAttention(ByVal ws As Worksheet, ByVal d As Object, ByVal addr As String, ByVal tableName As String)
    Dim labels As Object, order As Variant, out As Variant, i As Long, rows As Long, k As Variant, dst As Range, lo As ListObject
    Set labels = CreateObject("Scripting.Dictionary")
    labels("CODIGO_MAESTRO_AMBIGUO") = "Codigo ambiguo en maestro"
    labels("CODIGO_NUEVO_NO_RESUELTO") = "Reposicion nueva no resuelta"
    labels("CODIGO_NUEVO_SIN_PRECIO") = "Codigo nuevo sin precio"
    labels("SALIDA_NUEVA_INCOMPLETA") = "Salida nueva incompleta"
    labels("MP_SIN_PAQUETE_COMPONENTES") = "MP sin paquete de componentes"
    labels("BUS_SIN_PROMEDIO") = "Bus sin promedio"
    labels("UNIDAD_NO_RESUELTA") = "Unidad no resuelta"
    labels("FAMILIA_SIN_SECUENCIA_MP") = "Familia sin secuencia MP"
    labels("BUS_SIN_ULTIMO_MP") = "Bus sin ultimo MP"
    labels("KM_ANCLA_ULTIMO_MP_INVALIDO") = "Km ancla del ultimo MP invalido"
    labels("ASOCIACION_MP_AMBIGUA") = "Asociacion preventiva ambigua"
    labels("HISTORIAL_INSUFICIENTE") = "Historial insuficiente"
    order = labels.keys: rows = UBound(order) - LBound(order) + 1: ReDim out(1 To rows + 1, 1 To 2)
    out(1, 1) = "TIPO": out(1, 2) = "CASOS"
    For i = 1 To rows
        k = order(i - 1): out(i + 1, 1) = labels(k): If d.Exists(k) Then out(i + 1, 2) = d(k) Else out(i + 1, 2) = 0
    Next i
    Set dst = ws.Range(addr).Resize(rows + 1, 2): dst.Value = out
    Set lo = ws.ListObjects.Add(xlSrcRange, dst, , xlYes): lo.Name = tableName: StyleTable lo
End Sub

Private Sub AllinProyeccion_Actualizar_Legacy()
    Dim ws As Worksheet, loPrev As ListObject, loHist As ListObject, prev As Variant, hist As Variant
    Dim fIni As Double, fFin As Double, horizon As String, fam As String, sis As String, comp As String
    Dim sourceFilter As String, metricMode As String, metricLabel As String, days As Long, i As Long
    Dim detail As Object, monthly As Object, systems As Object, families As Object, components As Object, confidences As Object
    Dim pads As Object, mpEvents As Object, immediateEvents As Object, componentSet As Object, k As String, a As Variant, qty As Double, totalPrev As Double, totalHist As Double
    Dim immediate As Long, noEstimate As Long, idxDate As Long, idxFam As Long, idxSis As Long, idxComp As Long
    Dim idxCond As Long, idxUnit As Long, idxQty As Long, idxPad As Long, idxMp As Long, idxOcc As Long, idxState As Long
    Dim idxDaily As Long, idxSource As Long, idxConfidence As Long, idxEvents As Long, idxKm As Long, idxRate As Long
    Dim idxProjectedEvents90 As Long, idxMedianQty As Long, projectedEvents As Double, dailyEvents As Double
    Dim idxPrevCost As Long, idxHistCostDaily As Long, estimatedCost As Double, dailyCost As Double
    Dim totalPrevEvents As Double, totalHistEvents As Double, totalPrevCost As Double, totalHistCost As Double
    Dim pricedPrevEvents As Double, pricedHistEvents As Double, unpricedPrevEvents As Double, unpricedHistEvents As Double, costCoverage As Double
    Dim startDate As Date, endDate As Date, mStart As Date, mEnd As Date, overlapStart As Date, overlapEnd As Date, monthDays As Long
    Dim failNumber As Long, failDescription As String
    Dim oldCalculation As XlCalculation
    On Error GoTo Fail
    oldCalculation = Application.Calculation
    Application.Calculation = xlCalculationManual
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Resumen Proyeccion")
    DeleteObjectsByPrefix ws, "tblV5PR", "chtV5PR"
    DeleteProjectionTopCharts ws
    With ws.Range("A3:V13")
        .Interior.Color = C_BG
        .Borders.LineStyle = xlNone
    End With
    ClearOutputRange ws, "A6:V11"
    ClearOutputRange ws, "A14:V80"
    ClearOutputRange ws, "A84:V128"
    ClearOutputRange ws, "W1:Z200"

    horizon = DefaultText(ws.Range("B3").Value, "90 DIAS")
    fIni = DateNumber(ws.Range("D3").Value)
    If fIni <= 0 Then fIni = DateNumber(GetProyMethodValue("FECHA_CORTE", Date))
    If horizon <> "PERSONALIZADO" Then
        days = CLng(Val(horizon))
        If days <= 0 Then days = 90
        fFin = fIni + days
        ws.Range("D3").Value = CDate(fIni)
        ws.Range("D4").Value = CDate(fFin)
    Else
        fFin = DateNumber(ws.Range("D4").Value)
        If fFin <= fIni Then fFin = fIni + 90
        days = CLng(fFin - fIni)
        If days > 730 Then
            days = 730: fFin = fIni + days: ws.Range("D4").Value = CDate(fFin)
        End If
    End If
    ws.Range("D3:D4").NumberFormatLocal = "dd/mm/aaaa"
    fam = CleanKey(ws.Range("F3").Value): sis = CleanKey(ws.Range("H3").Value)
    comp = CleanKey(ws.Range("J3").Value)
    sourceFilter = CleanKey(ws.Range("B5").Value)
    metricMode = CleanKey(ws.Range("D5").Value)
    If metricMode <> "EVENTOS" And metricMode <> "COSTO" Then metricMode = "CANTIDAD"
    If metricMode = "EVENTOS" Then
        metricLabel = "eventos"
    ElseIf metricMode = "COSTO" Then
        metricLabel = "costo estimado"
    Else
        metricLabel = "cantidad"
    End If
    Set detail = CreateObject("Scripting.Dictionary"): Set monthly = CreateObject("Scripting.Dictionary")
    Set systems = CreateObject("Scripting.Dictionary"): Set families = CreateObject("Scripting.Dictionary")
    Set components = CreateObject("Scripting.Dictionary"): Set confidences = CreateObject("Scripting.Dictionary")
    Set pads = CreateObject("Scripting.Dictionary"): Set mpEvents = CreateObject("Scripting.Dictionary")
    Set immediateEvents = CreateObject("Scripting.Dictionary"): Set componentSet = CreateObject("Scripting.Dictionary")

    Set loPrev = FindBestTable(Array("tblProyPreventivos"))
    If Not loPrev Is Nothing Then
        If Not loPrev.DataBodyRange Is Nothing And (sourceFilter = "" Or sourceFilter = "TODOS" Or sourceFilter = "PREVENTIVA") Then
            prev = loPrev.DataBodyRange.Value
            idxDate = ColumnIndex(loPrev, "FECHA_PROYECTADA"): idxFam = ColumnIndex(loPrev, "FAMILIA")
            idxSis = ColumnIndex(loPrev, "SISTEMA"): idxComp = ColumnIndex(loPrev, "COMPONENTE")
            idxCond = ColumnIndex(loPrev, "CONDICION"): idxUnit = ColumnIndex(loPrev, "UNIDAD")
            idxQty = ColumnIndex(loPrev, "CANTIDAD"): idxPad = ColumnIndex(loPrev, "PADRON")
            idxMp = ColumnIndex(loPrev, "MP_PROYECTADO"): idxOcc = ColumnIndex(loPrev, "OCURRENCIA")
            idxState = ColumnIndex(loPrev, "ESTADO"): idxPrevCost = ColumnIndex(loPrev, "COSTO_ESTIMADO")
            For i = 1 To UBound(prev, 1)
                If PassProyRow(prev, i, idxDate, fIni, fFin, idxFam, fam, idxSis, sis, idxComp, comp, idxCond, "") Then
                    qty = NumVal(GetCell(prev, i, idxQty)): estimatedCost = NumVal(GetCell(prev, i, idxPrevCost))
                    totalPrev = totalPrev + qty
                    totalPrevEvents = totalPrevEvents + 1
                    If estimatedCost > 0 Then
                        totalPrevCost = totalPrevCost + estimatedCost: pricedPrevEvents = pricedPrevEvents + 1
                    Else
                        unpricedPrevEvents = unpricedPrevEvents + 1
                    End If
                    AddUnique pads, CleanKey(GetCell(prev, i, idxPad))
                    k = CleanText(GetCell(prev, i, idxPad)) & "|" & CleanText(GetCell(prev, i, idxMp)) & "|" & CleanText(GetCell(prev, i, idxOcc))
                    AddUnique mpEvents, k
                    If CleanKey(GetCell(prev, i, idxState)) = "INMEDIATO" Then AddUnique immediateEvents, k
                    AddUnique componentSet, CleanKey(GetCell(prev, i, idxComp))
                    k = ProyDetailKey(GetCell(prev, i, idxFam), GetCell(prev, i, idxSis), GetCell(prev, i, idxComp), GetCell(prev, i, idxCond), GetCell(prev, i, idxUnit))
                    AddProyDetail detail, k, qty, 0, GetCell(prev, i, idxPad), GetCell(prev, i, idxMp), DateNumber(GetCell(prev, i, idxDate)), "", 0, 0, "Planificada", 1, 0, estimatedCost, 0
                    AddProyMetric components, CleanText(GetCell(prev, i, idxComp)), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric systems, CleanText(GetCell(prev, i, idxSis)), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric families, CleanText(GetCell(prev, i, idxFam)), qty, 0, 1, 0, estimatedCost, 0
                    AddProyMetric monthly, Format$(CDate(DateNumber(GetCell(prev, i, idxDate))), "yyyy-mm"), qty, 0, 1, 0, estimatedCost, 0
                End If
            Next i
        End If
    End If

    Set loHist = FindBestTable(Array("tblProyHistorica"))
    If Not loHist Is Nothing Then
        If Not loHist.DataBodyRange Is Nothing And (sourceFilter = "" Or sourceFilter = "TODOS" Or sourceFilter = "HISTORICA") Then
            hist = loHist.DataBodyRange.Value
            idxFam = ColumnIndex(loHist, "FAMILIA"): idxSis = ColumnIndex(loHist, "SISTEMA")
            idxComp = ColumnIndex(loHist, "COMPONENTE"): idxCond = ColumnIndex(loHist, "CONDICION")
            idxUnit = ColumnIndex(loHist, "UNIDAD"): idxDaily = ColumnIndex(loHist, "DEMANDA_DIARIA")
            idxSource = ColumnIndex(loHist, "FUENTE"): idxConfidence = ColumnIndex(loHist, "CONFIANZA")
            idxEvents = ColumnIndex(loHist, "EVENTOS_VALIDOS"): idxKm = ColumnIndex(loHist, "KM_HISTORICOS")
            idxRate = ColumnIndex(loHist, "TASA_EVENTOS_100K")
            idxProjectedEvents90 = ColumnIndex(loHist, "EVENTOS_PROYECTADOS_90D")
            idxMedianQty = ColumnIndex(loHist, "MEDIANA_CANTIDAD")
            idxHistCostDaily = ColumnIndex(loHist, "COSTO_DIARIO")
            For i = 1 To UBound(hist, 1)
                If PassProyDimension(hist, i, idxFam, fam, idxSis, sis, idxComp, comp, idxCond, "") Then
                    qty = NumVal(GetCell(hist, i, idxDaily)) * days
                    dailyEvents = NumVal(GetCell(hist, i, idxProjectedEvents90)) / 90
                    If dailyEvents <= 0 And NumVal(GetCell(hist, i, idxMedianQty)) > 0 Then dailyEvents = NumVal(GetCell(hist, i, idxDaily)) / NumVal(GetCell(hist, i, idxMedianQty))
                    projectedEvents = dailyEvents * days
                    dailyCost = NumVal(GetCell(hist, i, idxHistCostDaily)): estimatedCost = dailyCost * days
                    If CleanKey(GetCell(hist, i, idxConfidence)) = "SIN ESTIMACION" Then
                        noEstimate = noEstimate + 1
                    Else
                        totalHist = totalHist + qty
                        totalHistEvents = totalHistEvents + projectedEvents
                        If estimatedCost > 0 Then
                            totalHistCost = totalHistCost + estimatedCost: pricedHistEvents = pricedHistEvents + projectedEvents
                        Else
                            unpricedHistEvents = unpricedHistEvents + projectedEvents
                        End If
                    End If
                    k = ProyDetailKey(GetCell(hist, i, idxFam), GetCell(hist, i, idxSis), GetCell(hist, i, idxComp), GetCell(hist, i, idxCond), GetCell(hist, i, idxUnit))
                    AddProyDetail detail, k, 0, qty, "", "", 0, GetCell(hist, i, idxSource), NumVal(GetCell(hist, i, idxEvents)), NumVal(GetCell(hist, i, idxKm)), GetCell(hist, i, idxConfidence), 0, projectedEvents, 0, estimatedCost
                    AddUnique componentSet, CleanKey(GetCell(hist, i, idxComp))
                    AddProyMetric components, CleanText(GetCell(hist, i, idxComp)), 0, qty, 0, projectedEvents, 0, estimatedCost
                    AddProyMetric systems, CleanText(GetCell(hist, i, idxSis)), 0, qty, 0, projectedEvents, 0, estimatedCost
                    AddProyMetric families, CleanText(GetCell(hist, i, idxFam)), 0, qty, 0, projectedEvents, 0, estimatedCost
                    AddProyMetric confidences, CleanText(GetCell(hist, i, idxConfidence)), 0, qty, 0, projectedEvents, 0, estimatedCost
                    startDate = CDate(fIni): endDate = CDate(fFin): mStart = DateSerial(Year(startDate), Month(startDate), 1)
                    Do While mStart <= endDate
                        mEnd = DateSerial(Year(mStart), Month(mStart) + 1, 0)
                        If mStart < startDate Then overlapStart = startDate Else overlapStart = mStart
                        If mEnd >= endDate Then overlapEnd = endDate Else overlapEnd = DateAdd("d", 1, mEnd)
                        monthDays = DateDiff("d", overlapStart, overlapEnd)
                        If monthDays > 0 Then AddProyMetric monthly, Format$(mStart, "yyyy-mm"), 0, NumVal(GetCell(hist, i, idxDaily)) * monthDays, 0, dailyEvents * monthDays, 0, dailyCost * monthDays
                        mStart = DateAdd("m", 1, mStart)
                    Loop
                End If
            Next i
        End If
    End If

    If metricMode = "COSTO" Then
        If pricedPrevEvents + pricedHistEvents + unpricedPrevEvents + unpricedHistEvents > 0 Then _
            costCoverage = (pricedPrevEvents + pricedHistEvents) / (pricedPrevEvents + pricedHistEvents + unpricedPrevEvents + unpricedHistEvents)
        PaintCards ws, Array("Costo estimado (PEN)", "Costo preventivo", "Costo historico", "Cobertura costo", "Sin precio", "Padrones", "Componentes", "MPs proyectados"), _
            Array(Round(totalPrevCost, 2) + Round(totalHistCost, 2), Round(totalPrevCost, 2), Round(totalHistCost, 2), costCoverage, Round(unpricedPrevEvents + unpricedHistEvents, 1), pads.Count, componentSet.Count, mpEvents.Count), 4, 2
        ws.Range("A7,E7,I7").NumberFormat = """S/ ""#,##0.00"
        ws.Range("M7").NumberFormat = "0.0%"
    ElseIf metricMode = "EVENTOS" Then
        PaintCards ws, Array("Eventos proyectados", "Eventos preventivos", "Eventos historicos", "MPs proyectados", "Padrones", "Componentes", "Necesidades inmediatas", "Sin estimacion"), _
            Array(Round(totalPrevEvents + totalHistEvents, 1), Round(totalPrevEvents, 1), Round(totalHistEvents, 1), mpEvents.Count, pads.Count, componentSet.Count, immediateEvents.Count, noEstimate), 4, 2
    Else
        PaintCards ws, Array("Demanda total", "Preventiva", "Historica adicional", "MPs proyectados", "Padrones", "Componentes", "Necesidades inmediatas", "Sin estimacion"), _
            Array(Round(totalPrev + totalHist, 1), Round(totalPrev, 1), Round(totalHist, 1), mpEvents.Count, pads.Count, componentSet.Count, immediateEvents.Count, noEstimate), 4, 2
    End If
    PaintProyMethodCard ws, days
    If metricMode = "COSTO" Then
        SectionTitle ws, "A14", "Costo mensual preventivo e historico"
    Else
        SectionTitle ws, "A14", IIf(metricMode = "EVENTOS", "Eventos mensuales preventivos e historicos", "Demanda mensual preventiva e historica")
    End If
    WriteProyMetricTable ws, monthly, 999, "W2", "tblV5PRMes", "PERIODO", True, metricMode
    If metricMode = "COSTO" Then
        AddProyTwoSeriesChart ws, "chtV5PRMes", "tblV5PRMes", "PERIODO", "A16", "Costo mensual estimado (PEN)", xlColumnClustered, 620, 230
    Else
        AddProyTwoSeriesChart ws, "chtV5PRMes", "tblV5PRMes", "PERIODO", "A16", IIf(metricMode = "EVENTOS", "Eventos mensuales", "Demanda mensual por cantidad"), xlColumnClustered, 620, 230
    End If
    SectionTitle ws, "K14", "Top componentes por " & metricLabel
    WriteProyMetricTable ws, components, 10, "W35", "tblV5PRComponentes", "COMPONENTE", False, metricMode
    AddProyTotalChart ws, "chtV5PRComponentes", "tblV5PRComponentes", "COMPONENTE", "K16", "Top componentes por " & metricLabel, xlBarClustered, 470, 230
    SectionTitle ws, "A37", IIf(metricMode = "COSTO", "Costo estimado por sistema", IIf(metricMode = "EVENTOS", "Eventos por sistema", "Demanda por sistema"))
    WriteProyMetricTable ws, systems, 12, "W55", "tblV5PRSistemas", "SISTEMA", False, metricMode
    AddProyTotalChart ws, "chtV5PRSistemas", "tblV5PRSistemas", "SISTEMA", "A39", IIf(metricMode = "COSTO", "Costo estimado por sistema", IIf(metricMode = "EVENTOS", "Eventos por sistema", "Cantidad por sistema")), xlBarClustered, 620, 230
    SectionTitle ws, "K37", IIf(metricMode = "COSTO", "Costo estimado por familia", IIf(metricMode = "EVENTOS", "Eventos por familia", "Demanda por familia"))
    WriteProyMetricTable ws, families, 12, "W75", "tblV5PRFamilias", "FAMILIA", False, metricMode
    AddProyTotalChart ws, "chtV5PRFamilias", "tblV5PRFamilias", "FAMILIA", "K39", IIf(metricMode = "COSTO", "Costo estimado por familia", IIf(metricMode = "EVENTOS", "Eventos por familia", "Cantidad por familia")), xlBarClustered, 470, 230
    SectionTitle ws, "A60", "Distribucion historica por confianza - " & metricLabel
    WriteProyMetricTable ws, confidences, 10, "W95", "tblV5PRConfianza", "CONFIANZA", False, metricMode
    AddChartFromTable ws, "chtV5PRConfianza", "tblV5PRConfianza", "CONFIANZA", "HISTORICA", "A62", IIf(metricMode = "COSTO", "Costo historico por confianza", IIf(metricMode = "EVENTOS", "Eventos historicos por confianza", "Cantidad historica por confianza")), xlBarClustered, 620, 220
    If metricMode = "COSTO" Then FormatProjectionCostCharts ws
    SectionTitle ws, "A84", "Detalle resumido"
    WriteProyDetail ws, detail, "A87", "tblV5PRDetalle", 40, metricMode
    ws.Columns("W:Z").Hidden = True
Done:
    Application.Calculation = oldCalculation
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    failNumber = Err.Number: failDescription = Err.Description
    On Error Resume Next: ws.Range("Z200").Value = failNumber & " | " & failDescription: On Error GoTo 0
    Application.Calculation = oldCalculation
    Application.EnableEvents = True: Application.ScreenUpdating = True
    If Application.Visible Then MsgBox "No se pudo actualizar Proyeccion de Repuestos." & vbCrLf & failDescription, vbExclamation, "Allin V5"
    Err.Raise failNumber, "AllinProyeccion_Actualizar", failDescription
End Sub

Private Sub AllinProyeccion_Limpiar_Legacy()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Resumen Proyeccion")
    ws.Range("B3").Value = "90 DIAS"
    ws.Range("D3").Value = GetProyMethodValue("FECHA_CORTE", Date)
    ws.Range("D4").ClearContents
    ws.Range("F3").Value = "TODOS": ws.Range("H3").Value = "TODOS"
    ws.Range("J3").Value = "TODOS": ws.Range("B5").Value = "TODOS"
    ws.Range("D5").Value = "CANTIDAD"
    AllinProyeccion_Actualizar
End Sub

Private Sub DeleteProjectionTopCharts(ByVal ws As Worksheet)
    Dim i As Long, topLimit As Double
    topLimit = ws.Range("A14").Top
    On Error Resume Next
    For i = ws.ChartObjects.Count To 1 Step -1
        If ws.ChartObjects(i).Top < topLimit Then ws.ChartObjects(i).Delete
    Next i
    On Error GoTo 0
End Sub

Private Function GetProyMethodValue(ByVal parameterName As String, ByVal fallback As Variant) As Variant
    Dim lo As ListObject, data As Variant, i As Long, idxParameter As Long, idxValue As Long
    GetProyMethodValue = fallback
    Set lo = FindBestTable(Array("tblProyMetodologia"))
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Function
    idxParameter = ColumnIndex(lo, "PARAMETRO"): idxValue = ColumnIndex(lo, "VALOR")
    If idxParameter = 0 Or idxValue = 0 Then Exit Function
    data = lo.DataBodyRange.Value
    For i = 1 To UBound(data, 1)
        If CleanKey(data(i, idxParameter)) = CleanKey(parameterName) Then
            GetProyMethodValue = data(i, idxValue)
            Exit Function
        End If
    Next i
End Function

Private Function PassProyRow(ByRef data As Variant, ByVal rowIndex As Long, ByVal idxDate As Long, _
                             ByVal dateFrom As Double, ByVal dateTo As Double, ByVal idxFamily As Long, _
                             ByVal familyFilter As String, ByVal idxSystem As Long, ByVal systemFilter As String, _
                             ByVal idxComponent As Long, ByVal componentFilter As String, ByVal idxCondition As Long, _
                             ByVal conditionFilter As String) As Boolean
    Dim d As Double
    d = DateNumber(GetCell(data, rowIndex, idxDate))
    If d < dateFrom Or d > dateTo Then Exit Function
    PassProyRow = PassProyDimension(data, rowIndex, idxFamily, familyFilter, idxSystem, systemFilter, idxComponent, componentFilter, idxCondition, conditionFilter)
End Function

Private Function PassProyDimension(ByRef data As Variant, ByVal rowIndex As Long, ByVal idxFamily As Long, _
                                   ByVal familyFilter As String, ByVal idxSystem As Long, ByVal systemFilter As String, _
                                   ByVal idxComponent As Long, ByVal componentFilter As String, ByVal idxCondition As Long, _
                                   ByVal conditionFilter As String) As Boolean
    If Len(familyFilter) > 0 And familyFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxFamily)) <> familyFilter Then Exit Function
    If Len(systemFilter) > 0 And systemFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxSystem)) <> systemFilter Then Exit Function
    If Len(componentFilter) > 0 And componentFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxComponent)) <> componentFilter Then Exit Function
    If Len(conditionFilter) > 0 And conditionFilter <> "TODOS" Then If CleanKey(GetCell(data, rowIndex, idxCondition)) <> conditionFilter Then Exit Function
    PassProyDimension = True
End Function

Private Function ProyDetailKey(ByVal familyValue As Variant, ByVal systemValue As Variant, ByVal componentValue As Variant, _
                               ByVal conditionValue As Variant, ByVal unitValue As Variant) As String
    ProyDetailKey = CleanText(familyValue) & "|" & CleanText(systemValue) & "|" & CleanText(componentValue) & "|" & CleanText(conditionValue) & "|" & CleanText(unitValue)
End Function

Private Function AppendUniqueProy(ByVal currentText As String, ByVal newValue As Variant) As String
    Dim valueText As String
    valueText = CleanText(newValue)
    If Len(valueText) = 0 Then AppendUniqueProy = currentText: Exit Function
    If InStr(1, "|" & currentText & "|", "|" & valueText & "|", vbTextCompare) > 0 Then AppendUniqueProy = currentText: Exit Function
    If Len(currentText) = 0 Then AppendUniqueProy = valueText Else AppendUniqueProy = currentText & "|" & valueText
End Function

Private Sub AddProyMetric(ByVal d As Object, ByVal metricKey As String, ByVal preventiveQty As Double, ByVal historicalQty As Double, _
                          Optional ByVal preventiveEvents As Double = 0, Optional ByVal historicalEvents As Double = 0, _
                          Optional ByVal preventiveCost As Double = 0, Optional ByVal historicalCost As Double = 0)
    Dim a As Variant
    If Len(metricKey) = 0 Then metricKey = "SIN CLASIFICAR"
    If d.Exists(metricKey) Then a = d(metricKey) Else a = Array(0#, 0#, 0#, 0#, 0#, 0#)
    a(0) = CDbl(a(0)) + preventiveQty
    a(1) = CDbl(a(1)) + historicalQty
    a(2) = CDbl(a(2)) + preventiveEvents
    a(3) = CDbl(a(3)) + historicalEvents
    a(4) = CDbl(a(4)) + preventiveCost
    a(5) = CDbl(a(5)) + historicalCost
    d(metricKey) = a
End Sub

Private Sub AddProyDetail(ByVal d As Object, ByVal detailKey As String, ByVal preventiveQty As Double, ByVal historicalQty As Double, _
                          ByVal padron As Variant, ByVal mp As Variant, ByVal requiredDate As Double, ByVal historicalSource As Variant, _
                          ByVal eventsCount As Double, ByVal historicalKm As Double, ByVal confidence As Variant, _
                          Optional ByVal preventiveProjectedEvents As Double = 0, Optional ByVal historicalProjectedEvents As Double = 0, _
                          Optional ByVal preventiveCost As Double = 0, Optional ByVal historicalCost As Double = 0)
    Dim a As Variant
    If d.Exists(detailKey) Then
        a = d(detailKey)
    Else
        a = Array(0#, 0#, "", "", 0#, "", 0#, 0#, "", 0#, 0#, 0#, 0#)
    End If
    a(0) = CDbl(a(0)) + preventiveQty
    a(1) = CDbl(a(1)) + historicalQty
    a(2) = AppendUniqueProy(CStr(a(2)), padron)
    a(3) = AppendUniqueProy(CStr(a(3)), mp)
    If requiredDate > 0 Then If CDbl(a(4)) = 0 Or requiredDate < CDbl(a(4)) Then a(4) = requiredDate
    a(5) = AppendUniqueProy(CStr(a(5)), historicalSource)
    a(6) = CDbl(a(6)) + eventsCount
    a(7) = CDbl(a(7)) + historicalKm
    a(8) = AppendUniqueProy(CStr(a(8)), confidence)
    a(9) = CDbl(a(9)) + preventiveProjectedEvents
    a(10) = CDbl(a(10)) + historicalProjectedEvents
    a(11) = CDbl(a(11)) + preventiveCost
    a(12) = CDbl(a(12)) + historicalCost
    d(detailKey) = a
End Sub

Private Function ProyPrepareQuantity(ByVal totalQty As Double, ByVal unitText As String) As Double
    Select Case CleanKey(unitText)
        Case "UND", "UNID", "UNIDAD", "UNIDADES", "PZA", "PZ", "EA"
            ProyPrepareQuantity = WorksheetFunction.RoundUp(totalQty, 0)
        Case Else
            ProyPrepareQuantity = WorksheetFunction.Round(totalQty, 1)
    End Select
End Function

Private Sub WriteProyMetricTable(ByVal ws As Worksheet, ByVal d As Object, ByVal maxRows As Long, ByVal addr As String, _
                                 ByVal tableName As String, ByVal keyHeader As String, ByVal alphabetic As Boolean, _
                                 Optional ByVal metricMode As String = "CANTIDAD")
    Dim keys As Variant, out As Variant, rows As Long, i As Long, a As Variant, dst As Range, lo As ListObject, baseIndex As Long
    If d.Count = 0 Then Exit Sub
    baseIndex = ProyMetricBaseIndex(metricMode)
    If alphabetic Then keys = SortedKeysAlpha(d) Else keys = SortedKeysByProyTotal(d, metricMode)
    rows = WorksheetFunction.Min(maxRows, d.Count)
    ReDim out(1 To rows + 1, 1 To 4)
    out(1, 1) = keyHeader: out(1, 2) = "PREVENTIVA": out(1, 3) = "HISTORICA": out(1, 4) = "TOTAL"
    For i = 1 To rows
        a = d(keys(i - 1))
        out(i + 1, 1) = keys(i - 1): out(i + 1, 2) = a(baseIndex): out(i + 1, 3) = a(baseIndex + 1): out(i + 1, 4) = CDbl(a(baseIndex)) + CDbl(a(baseIndex + 1))
    Next i
    Set dst = ws.Range(addr).Resize(rows + 1, 4): dst.Value = out
    Set lo = ws.ListObjects.Add(xlSrcRange, dst, , xlYes): lo.Name = tableName: StyleTable lo
    If metricMode = "COSTO" Then lo.ListColumns("PREVENTIVA").DataBodyRange.Resize(, 3).NumberFormat = """S/ ""#,##0.00"
End Sub

Private Function SortedKeysByProyTotal(ByVal d As Object, Optional ByVal metricMode As String = "CANTIDAD") As Variant
    Dim keys As Variant, i As Long, j As Long, tmp As Variant, ai As Variant, aj As Variant, baseIndex As Long
    baseIndex = ProyMetricBaseIndex(metricMode)
    keys = d.keys
    For i = LBound(keys) To UBound(keys) - 1
        For j = i + 1 To UBound(keys)
            ai = d(keys(i)): aj = d(keys(j))
            If CDbl(aj(baseIndex)) + CDbl(aj(baseIndex + 1)) > CDbl(ai(baseIndex)) + CDbl(ai(baseIndex + 1)) Then tmp = keys(i): keys(i) = keys(j): keys(j) = tmp
        Next j
    Next i
    SortedKeysByProyTotal = keys
End Function

Private Function TopProyKeys(ByVal d As Object, ByVal maxRows As Long, Optional ByVal metricMode As String = "CANTIDAD") As Variant
    Dim topKeys() As Variant, topValues() As Double, keyValue As Variant, a As Variant
    Dim count As Long, pos As Long, j As Long, value As Double, limit As Long, baseIndex As Long
    If metricMode = "COSTO" Then
        baseIndex = 11
    ElseIf metricMode = "EVENTOS" Then
        baseIndex = 9
    Else
        baseIndex = 0
    End If
    limit = WorksheetFunction.Min(maxRows, d.Count)
    If limit <= 0 Then TopProyKeys = Array(): Exit Function
    ReDim topKeys(0 To limit - 1): ReDim topValues(0 To limit - 1)
    For Each keyValue In d.keys
        a = d(keyValue): value = CDbl(a(baseIndex)) + CDbl(a(baseIndex + 1))
        pos = count
        For j = 0 To count - 1
            If value > topValues(j) Then pos = j: Exit For
        Next j
        If pos < limit Then
            If count < limit Then count = count + 1
            For j = count - 1 To pos + 1 Step -1
                topValues(j) = topValues(j - 1): topKeys(j) = topKeys(j - 1)
            Next j
            topValues(pos) = value: topKeys(pos) = keyValue
        End If
    Next keyValue
    If count < limit Then ReDim Preserve topKeys(0 To count - 1)
    TopProyKeys = topKeys
End Function

Private Sub WriteProyDetail(ByVal ws As Worksheet, ByVal d As Object, ByVal addr As String, ByVal tableName As String, ByVal maxRows As Long, _
                            Optional ByVal metricMode As String = "CANTIDAD")
    Dim keys As Variant, out As Variant, rows As Long, i As Long, p As Variant, a As Variant, totalQty As Double, dst As Range, lo As ListObject
    If d.Count = 0 Then Exit Sub
    keys = TopProyKeys(d, maxRows, metricMode): rows = UBound(keys) - LBound(keys) + 1
    ReDim out(1 To rows + 1, 1 To 22)
    out(1, 1) = "FAMILIA": out(1, 2) = "SISTEMA": out(1, 3) = "COMPONENTE": out(1, 4) = "CONDICION"
    out(1, 5) = "UNIDAD": out(1, 6) = "PREVENTIVA": out(1, 7) = "HISTORICA": out(1, 8) = "TOTAL"
    out(1, 9) = "PREPARAR": out(1, 10) = "PADRONES": out(1, 11) = "MPS": out(1, 12) = "PRIMERA_FECHA"
    out(1, 13) = "FUENTE_HISTORICA": out(1, 14) = "EVENTOS_HISTORICOS": out(1, 15) = "KM_HISTORICOS": out(1, 16) = "CONFIANZA"
    out(1, 17) = "EVENTOS_PROY_PREVENTIVOS": out(1, 18) = "EVENTOS_PROY_HISTORICOS": out(1, 19) = "EVENTOS_PROY_TOTAL"
    out(1, 20) = "COSTO_PREVENTIVO": out(1, 21) = "COSTO_HISTORICO": out(1, 22) = "COSTO_TOTAL"
    For i = 1 To rows
        p = Split(CStr(keys(i - 1)), "|"): a = d(keys(i - 1)): totalQty = CDbl(a(0)) + CDbl(a(1))
        out(i + 1, 1) = p(0): out(i + 1, 2) = p(1): out(i + 1, 3) = p(2): out(i + 1, 4) = p(3): out(i + 1, 5) = p(4)
        out(i + 1, 6) = a(0): out(i + 1, 7) = a(1): out(i + 1, 8) = totalQty: out(i + 1, 9) = ProyPrepareQuantity(totalQty, CStr(p(4)))
        out(i + 1, 10) = Replace(CStr(a(2)), "|", ", "): out(i + 1, 11) = Replace(CStr(a(3)), "|", ", "): If CDbl(a(4)) > 0 Then out(i + 1, 12) = CDate(a(4))
        out(i + 1, 13) = Replace(CStr(a(5)), "|", ", "): out(i + 1, 14) = a(6): out(i + 1, 15) = a(7): out(i + 1, 16) = Replace(CStr(a(8)), "|", ", ")
        out(i + 1, 17) = a(9): out(i + 1, 18) = a(10): out(i + 1, 19) = CDbl(a(9)) + CDbl(a(10))
        out(i + 1, 20) = a(11): out(i + 1, 21) = a(12): out(i + 1, 22) = CDbl(a(11)) + CDbl(a(12))
    Next i
    Set dst = ws.Range(addr).Resize(rows + 1, 22): dst.Value = out
    Set lo = ws.ListObjects.Add(xlSrcRange, dst, , xlYes): lo.Name = tableName: StyleTable lo
    lo.ListColumns("PRIMERA_FECHA").Range.NumberFormat = "dd/mm/yyyy"
    lo.ListColumns("COSTO_PREVENTIVO").DataBodyRange.Resize(, 3).NumberFormat = """S/ ""#,##0.00"
End Sub

Private Function ProyMetricBaseIndex(ByVal metricMode As String) As Long
    If metricMode = "COSTO" Then
        ProyMetricBaseIndex = 4
    ElseIf metricMode = "EVENTOS" Then
        ProyMetricBaseIndex = 2
    Else
        ProyMetricBaseIndex = 0
    End If
End Function

Private Sub FormatProjectionCostCharts(ByVal ws As Worksheet)
    Dim co As ChartObject
    On Error Resume Next
    For Each co In ws.ChartObjects
        If Left$(co.Name, 7) = "chtV5PR" Then co.Chart.Axes(xlValue).TickLabels.NumberFormatLocal = """S/ ""#.##0"
    Next co
    On Error GoTo 0
End Sub

Private Sub AddProyTwoSeriesChart(ByVal ws As Worksheet, ByVal chartName As String, ByVal tableName As String, _
                                  ByVal labelColumn As String, ByVal anchorAddress As String, ByVal titleText As String, _
                                  ByVal chartType As XlChartType, ByVal w As Double, ByVal h As Double)
    Dim co As ChartObject, lo As ListObject, idx As Long, columnName As Variant
    On Error Resume Next: ws.ChartObjects(chartName).Delete: On Error GoTo 0
    Set lo = ws.ListObjects(tableName): If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Sub
    Set co = ws.ChartObjects.Add(ws.Range(anchorAddress).Left, ws.Range(anchorAddress).Top, w, h)
    co.Name = chartName: co.Chart.chartType = chartType
    For Each columnName In Array("PREVENTIVA", "HISTORICA")
        co.Chart.SeriesCollection.NewSeries: idx = co.Chart.SeriesCollection.Count
        With co.Chart.SeriesCollection(idx)
            .Name = CStr(columnName): .XValues = lo.ListColumns(labelColumn).DataBodyRange: .Values = lo.ListColumns(CStr(columnName)).DataBodyRange
        End With
    Next columnName
    co.Chart.PlotVisibleOnly = False: FormatChart co, titleText: co.Chart.HasLegend = True
End Sub

Private Sub AddProyTotalChart(ByVal ws As Worksheet, ByVal chartName As String, ByVal tableName As String, _
                              ByVal labelColumn As String, ByVal anchorAddress As String, ByVal titleText As String, _
                              ByVal chartType As XlChartType, ByVal w As Double, ByVal h As Double)
    AddChartFromTable ws, chartName, tableName, labelColumn, "TOTAL", anchorAddress, titleText, chartType, w, h
End Sub

Private Sub PaintProyMethodCard(ByVal ws As Worksheet, ByVal horizonDays As Long)
    With ws.Range("S6:V11")
        .Clear: .Interior.Color = RGB(255, 255, 255): .Borders.LineStyle = xlContinuous: .Borders.Color = RGB(217, 222, 218)
        .WrapText = True: .Font.Size = 8
    End With
    ws.Range("S6:V6").Merge: ws.Range("S6").Value = "Parametros usados": ws.Range("S6").Font.Bold = True: ws.Range("S6").Font.Color = RGB(180, 45, 28)
    ws.Range("S7").Value = "Horizonte": ws.Range("T7:V7").Merge: ws.Range("T7").Value = horizonDays & " dias"
    ws.Range("S8").Value = "Historico": ws.Range("T8:V8").Merge: ws.Range("T8").Value = "Familia 12/24 meses; flota 24 meses"
    ws.Range("S9").Value = "Minimos": ws.Range("T9:V9").Merge: ws.Range("T9").Value = "Familia 4 eventos; flota 8 y 3 familias"
    ws.Range("S10").Value = "Asociacion": ws.Range("T10:V10").Merge: ws.Range("T10").Value = "OT exacta o preventivo +/-3 dias"
    ws.Range("S11").Value = "Total": ws.Range("T11:V11").Merge: ws.Range("T11").Value = "Preventiva + historica externa"
End Sub

Public Sub AllinDetalle_Volver()
    Dim Target As String
    Target = gDetalleReturnSheet
    If Len(Target) = 0 Then Target = "Analisis Componentes"
    On Error Resume Next
    ThisWorkbook.Worksheets(Target).Activate
    ThisWorkbook.Worksheets("Detalle Analisis").Visible = xlSheetHidden
    On Error GoTo 0
End Sub

Public Sub AllinGeneral_AplicarFiltros()
    Dim ws As Worksheet, src As ListObject, data As Variant
    Dim idxDia As Long, idxPadron As Long, idxFam As Long, idxCod As Long
    Dim idxComp As Long, idxSis As Long, idxSalidas As Long, idxCant As Long, idxCosto As Long, idxUlt As Long
    Dim fam As String, sistema As String, padron As String, fIni As Double, fFin As Double
    Dim periodo As String, metEvo As String, tipoEvo As String, rankDim As String, rankMetric As String
    Dim paretoMetric As String, matrixMetric As String, normalizacion As String, topN As Long, paretoTopN As Long
    Dim Target As String
    Dim evo As Object, rank As Object, rankPads As Object, pareto As Object, matrix As Object, matrixPads As Object
    Dim pads As Object, fams As Object, sistemas As Object, comps As Object, codigos As Object
    Dim i As Long, qty As Double, cost As Double, salidas As Double, d As Double, totalSalidas As Double, totalQty As Double, totalCost As Double
    Dim lastDate As Double, k As String, g As String, p As String, dimKey As String
    Dim matrixEndRow As Long, indexTitleRow As Long, failNumber As Long, failDescription As String

    On Error GoTo Fail
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Analisis General")
    Target = gAGTarget
    If Len(Target) = 0 Then Target = "TODO"
    If Target = "TODO" Then
        ClearGeneralOutputs ws
        PrepareAnalysisGeneralDashboard ws
    Else
        ClearGeneralSection ws, Target
        PrepareAnalysisGeneralSection ws, Target
    End If

    fam = CleanKey(UiRange(ws, "uiAGFamilia", "K5").Value)
    sistema = CleanKey(UiRange(ws, "uiAGSistema", "P5").Value)
    padron = CleanKey(UiRange(ws, "uiAGPadron", "U5").Value)
    fIni = DateNumber(UiRange(ws, "uiAGFechaInicio", "A5").Value)
    fFin = DateNumber(UiRange(ws, "uiAGFechaFin", "F5").Value)
    periodo = DefaultText(UiRange(ws, "uiAGPeriodo", "B18").Value, "MENSUAL")
    metEvo = DefaultText(UiRange(ws, "uiAGMetricaEvolucion", "D18").Value, "SALIDAS")
    tipoEvo = DefaultText(UiRange(ws, "uiAGGrafico", "F18").Value, "COLUMNAS")
    rankDim = DefaultText(UiRange(ws, "uiAGRango", "B41").Value, "COMPONENTE")
    rankMetric = DefaultText(UiRange(ws, "uiAGMetricaRanking", "D41").Value, "SALIDAS")
    topN = TopNValue(UiRange(ws, "uiAGTopN", "F41").Value, 10)
    paretoMetric = DefaultText(UiRange(ws, "uiAGMetricaPareto", "B64").Value, "SALIDAS")
    paretoTopN = TopNValue(UiRange(ws, "uiAGTopNPareto", "D64").Value, 10)
    matrixMetric = DefaultText(UiRange(ws, "uiAGMetricaMatriz", "B87").Value, "SALIDAS")
    normalizacion = DefaultText(UiRange(ws, "uiAGNormalizacion", "D87").Value, "TOTAL")

    If Target = "TODO" Or Target = "EVOLUCION" Or Target = "MATRIZ" Then
        Set src = FindBestTable(Array("tblCacheAGKpiDia"))
        If src Is Nothing Or src.DataBodyRange Is Nothing Then
            PaintMessage ws, "A6", "No se encontraron caches optimizados.", "Regenera el libro para crear tblCacheAGKpiDia."
            GoTo Done
        End If
        idxDia = ColumnIndex(src, "DIA")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxCod = ColumnIndex(src, "CODIGO_PRODUCTO")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
        data = src.DataBodyRange.Value
    End If

    If Target = "TODO" Then
        Set pads = CreateObject("Scripting.Dictionary")
        Set fams = CreateObject("Scripting.Dictionary")
        Set sistemas = CreateObject("Scripting.Dictionary")
        Set comps = CreateObject("Scripting.Dictionary")
        Set codigos = CreateObject("Scripting.Dictionary")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, 0, "") Then
                salidas = NumVal(GetCell(data, i, idxSalidas))
                qty = NumVal(GetCell(data, i, idxCant))
                cost = NumVal(GetCell(data, i, idxCosto))
                d = DateNumber(GetCell(data, i, idxUlt))
                totalSalidas = totalSalidas + salidas
                totalQty = totalQty + qty
                totalCost = totalCost + cost
                If d > lastDate Then lastDate = d
                AddUnique pads, CleanKey(GetCell(data, i, idxPadron))
                AddUnique fams, CleanKey(GetCell(data, i, idxFam))
                AddUnique sistemas, CleanKey(GetCell(data, i, idxSis))
                AddUnique comps, CleanKey(GetCell(data, i, idxComp))
                AddUnique codigos, CleanKey(GetCell(data, i, idxCod))
            End If
        Next i
        PaintAnalysisGeneralKpis ws, Array("Total salidas", "Cantidad total", "Costo referencial", "Padrones", "Ultima salida", "Familias", "Sistemas", "Componentes", "Codigos ERP"), _
            Array(totalSalidas, totalQty, MoneyText(totalCost), pads.Count, DateText(lastDate), fams.Count, sistemas.Count, comps.Count, codigos.Count)
    End If
    If Target = "TODO" Or Target = "EVOLUCION" Then
        Set evo = CreateObject("Scripting.Dictionary")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, 0, "") Then
                k = PeriodKey(GetCell(data, i, idxDia), "", periodo)
                AddMetricValue evo, k, NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
            End If
        Next i
        AnalysisSectionTitle ws, "A16", "Evolucion en el tiempo", "W"
        PaintAnalysisToolbarStats ws, "I18", Array("Periodos", "Mostrados", "Mayor periodo"), Array(evo.Count, WorksheetFunction.Min(16, evo.Count), TopKeyByMetric(evo, MetricIndex(metEvo)))
        WriteEvolution ws, evo, metEvo, "A20", "tblV5AGEvolucion", 16
        AddChartFromTable ws, "chtV5AGEvolucion", "tblV5AGEvolucion", "PERIODO", MetricOutputName(metEvo), "J20", "Evolucion por " & LCase$(periodo), ChartKind(tipoEvo, False), ws.Range("J20:W35").Width, ws.Range("J20:W35").Height
    End If
    If Target = "TODO" Or Target = "RANKING" Then
        Set src = FindBestTable(Array("tblCacheAGKpiDia"))
        If src Is Nothing Or src.DataBodyRange Is Nothing Then Err.Raise 5, , "Falta tblCacheAGKpiDia"
        data = src.DataBodyRange.Value
        idxDia = ColumnIndex(src, "DIA")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxCod = ColumnIndex(src, "CODIGO_PRODUCTO")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
        Set rank = CreateObject("Scripting.Dictionary")
        Set rankPads = CreateObject("Scripting.Dictionary")
        dimKey = DimensionKey(rankDim)
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, 0, "") Then
                Select Case dimKey
                    Case "SISTEMA": g = CleanText(GetCell(data, i, idxSis))
                    Case "FAMILIA": g = CleanText(GetCell(data, i, idxFam))
                    Case "PADRON": g = CleanText(GetCell(data, i, idxPadron))
                    Case "CODIGO_ERP": g = CleanText(GetCell(data, i, idxCod))
                    Case Else: g = CleanText(GetCell(data, i, idxComp))
                End Select
                AddMetricValue rank, g, NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
                AddPadToGroup rankPads, g, CleanKey(GetCell(data, i, idxPadron))
            End If
        Next i
        AnalysisSectionTitle ws, "A39", "Ranking de impacto", "W"
        PaintAnalysisToolbarStats ws, "I41", Array("Grupos", "Mostrados", "Grupo lider"), Array(rank.Count, WorksheetFunction.Min(topN, rank.Count), TopKeyByMetric(rank, MetricIndex(rankMetric), rankPads))
        WriteRanking ws, rank, rankPads, rankMetric, rankDim, topN, "A43", "tblV5AGRanking"
        AddChartFromTable ws, "chtV5AGRanking", "tblV5AGRanking", "GRUPO", MetricOutputName(rankMetric), "J43", "Top " & LCase$(rankDim) & " por " & LCase$(rankMetric), xlBarClustered, ws.Range("J43:W58").Width, ws.Range("J43:W58").Height
    End If
    If Target = "TODO" Or Target = "PARETO" Then
        Set src = FindBestTable(Array("tblCacheAGKpiDia"))
        If src Is Nothing Or src.DataBodyRange Is Nothing Then Err.Raise 5, , "Falta tblCacheAGKpiDia"
        data = src.DataBodyRange.Value
        idxDia = ColumnIndex(src, "DIA")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
        Set pareto = CreateObject("Scripting.Dictionary")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, 0, "") Then
                g = CleanText(GetCell(data, i, idxComp))
                If Len(g) = 0 Then g = "Sin componente"
                AddMetricValue pareto, g & "|" & CleanText(GetCell(data, i, idxSis)), NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
            End If
        Next i
        AnalysisSectionTitle ws, "A62", "Pareto de componentes", "W"
        PaintAnalysisToolbarStats ws, "I64", Array("Componentes", "Mostrados", "Principal"), Array(pareto.Count, WorksheetFunction.Min(paretoTopN, pareto.Count), Split(TopKeyByMetric(pareto, MetricIndex(paretoMetric)), "|")(0))
        WritePareto ws, pareto, paretoMetric, paretoTopN, "A66", "tblV5AGPareto"
        AddParetoChart ws, "chtV5AGPareto", "tblV5AGPareto", "J66:W81", "Pareto de componentes por " & LCase$(paretoMetric)
    End If
    If Target = "TODO" Or Target = "MATRIZ" Then
        Set matrix = CreateObject("Scripting.Dictionary")
        Set matrixPads = CreateObject("Scripting.Dictionary")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, 0, "") Then
                k = CleanText(GetCell(data, i, idxFam)) & "|" & CleanText(GetCell(data, i, idxSis))
                AddMetricValue matrix, k, NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
                AddPadToGroup matrixPads, k, CleanKey(GetCell(data, i, idxPadron))
            End If
        Next i
        AnalysisSectionTitle ws, "A85", "Matriz familia vs sistema", "W"
        PaintAnalysisToolbarStats ws, "I87", Array("Cruces", "Mayor cruce", "Metrica"), Array(matrix.Count, TopKeyByMetric(matrix, MetricIndex(matrixMetric), matrixPads), matrixMetric)
        matrixEndRow = WriteMatrixHeatmap(ws, matrix, matrixPads, matrixMetric, normalizacion, "A90")
        indexTitleRow = WorksheetFunction.Max(108, matrixEndRow + 3)
        PaintAnalysisPanel ws, "A" & CStr(indexTitleRow) & ":W" & CStr(indexTitleRow + 23)
        AnalysisSectionTitle ws, "A" & CStr(indexTitleRow), "Indice por 10,000 km vs promedio del sistema", "W"
        PaintAnalysisMiniCards ws, "A" & CStr(indexTitleRow + 2), Array("Base", "Valor normal", "Alerta"), Array("Salidas / 10,000 km", "1.00", "> 1.50")
        WriteMatrixIndexVsSystemAverage ws, matrix, matrixPads, "A" & CStr(indexTitleRow + 5)
    End If
Done:
    gAGTarget = vbNullString
    ApplyVisualProfileSafe "ANALISIS"
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    failNumber = Err.Number
    failDescription = Err.Description
    gAGTarget = vbNullString
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    If Application.Visible Then
        MsgBox "No se pudo actualizar Analisis General." & vbCrLf & failDescription, vbExclamation, "Allin V5"
    Else
        Err.Raise failNumber, "AllinGeneral_AplicarFiltros", failDescription
    End If
End Sub

Public Sub AllinGeneral_LimpiarFiltros()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Analisis General")
    ClearUiInput ws, "uiAGFechaInicio", "A5"
    ClearUiInput ws, "uiAGFechaFin", "F5"
    ClearUiInput ws, "uiAGFamilia", "K5"
    ClearUiInput ws, "uiAGSistema", "P5"
    ClearUiInput ws, "uiAGPadron", "U5"
    UiRange(ws, "uiAGPeriodo", "B18").Value = "MENSUAL"
    UiRange(ws, "uiAGMetricaEvolucion", "D18").Value = "SALIDAS"
    UiRange(ws, "uiAGGrafico", "F18").Value = "COLUMNAS"
    UiRange(ws, "uiAGRango", "B41").Value = "COMPONENTE"
    UiRange(ws, "uiAGMetricaRanking", "D41").Value = "SALIDAS"
    UiRange(ws, "uiAGTopN", "F41").Value = "10"
    UiRange(ws, "uiAGMetricaPareto", "B64").Value = "SALIDAS"
    UiRange(ws, "uiAGTopNPareto", "D64").Value = "10"
    UiRange(ws, "uiAGMetricaMatriz", "B87").Value = "SALIDAS"
    UiRange(ws, "uiAGNormalizacion", "D87").Value = "TOTAL"
    AllinGeneral_ActualizarTodo
End Sub

Public Sub AllinGeneral_VerComponente()
    Dim ws As Worksheet, lo As ListObject, comp As String
    Set ws = ThisWorkbook.Worksheets("Analisis General")
    On Error Resume Next
    Set lo = ws.ListObjects("tblV5AGPareto")
    On Error GoTo 0
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then
        MsgBox "Actualiza el Pareto antes de abrir un componente.", vbInformation, "Allin V5"
        Exit Sub
    End If
    comp = Trim$(CStr(lo.DataBodyRange.Cells(1, 1).Value))
    If Len(comp) = 0 Or UCase$(comp) = "SIN DATOS" Then
        MsgBox "No hay componente disponible para abrir.", vbInformation, "Allin V5"
        Exit Sub
    End If
    With ThisWorkbook.Worksheets("Analisis Componentes")
        UiRange(ThisWorkbook.Worksheets("Analisis Componentes"), "uiACComponente", "A5").Value = comp
        .Activate
    End With
    AllinComponentes_AplicarFiltros
End Sub

Public Sub AllinComponentes_AplicarFiltros()
    Dim ws As Worksheet, src As ListObject, data As Variant
    Dim idxDia As Long, idxPadron As Long, idxFam As Long, idxCod As Long, idxCond As Long
    Dim idxDesc As Long, idxComp As Long, idxSis As Long, idxSalidas As Long, idxCant As Long, idxCosto As Long, idxKm As Long, idxOT As Long, idxUlt As Long
    Dim selectedOption As String, comp As String, conditionFilter As String, padron As String, fam As String, sistema As String, sistemaContexto As String, fIni As Double, fFin As Double
    Dim periodo As String, metCons As String, tipoCons As String
    Dim rankDim As String, rankMetric As String, topN As Long
    Dim Target As String
    Dim consumo As Object, rank As Object, rankPads As Object, pads As Object, codigos As Object
    Dim fams As Object, sistemas As Object, detalle As Collection, detalleSistemas As Object
    Dim i As Long, qty As Double, cost As Double, salidas As Double, d As Double, totalSalidas As Double, totalQty As Double, totalCost As Double
    Dim lastDate As Double, kmLatest As Double, latestPadron As String, p As String, k As String, g As String, dimKey As String
    Dim failNumber As Long, failDescription As String, systemKeys As Variant
    Dim detailTableRow As Long, detailEndRow As Long, alertTitleRow As Long, alertCardRow As Long, alertTableRow As Long, alertEndRow As Long

    On Error GoTo Fail
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Analisis Componentes")
    Target = gACTarget
    If Len(Target) = 0 Then Target = "TODO"
    If Target = "TODO" Then
        ClearComponentOutputs ws
        PrepareAnalysisComponentDashboard ws
    Else
        ClearComponentSection ws, Target
        PrepareAnalysisComponentSection ws, Target
    End If

    selectedOption = CleanText(UiRange(ws, "uiACComponente", "A5").Value)
    comp = CleanKey(selectedOption)
    conditionFilter = CleanKey(UiRange(ws, "uiACCondicion", "E5").Value)
    If conditionFilter = "TODOS" Then conditionFilter = vbNullString
    padron = CleanKey(UiRange(ws, "uiACPadron", "I5").Value)
    fam = CleanKey(UiRange(ws, "uiACFamilia", "M5").Value)
    sistema = vbNullString
    fIni = DateNumber(UiRange(ws, "uiACFechaInicio", "Q5").Value)
    fFin = DateNumber(UiRange(ws, "uiACFechaFin", "U5").Value)
    selectedOption = comp
    If Len(conditionFilter) > 0 Then selectedOption = comp & " - " & conditionFilter
    periodo = DefaultText(UiRange(ws, "uiACPeriodo", "B15").Value, "MENSUAL")
    metCons = DefaultText(UiRange(ws, "uiACMetricaConsumo", "D15").Value, "SALIDAS")
    tipoCons = DefaultText(UiRange(ws, "uiACGrafico", "F15").Value, "COLUMNAS")
    rankDim = DefaultText(UiRange(ws, "uiACAgruparRanking", "B38").Value, "PADRON")
    rankMetric = DefaultText(UiRange(ws, "uiACMetricaRanking", "D38").Value, "SALIDAS")
    topN = TopNValue(UiRange(ws, "uiACTopN", "F38").Value, 10)

    If Len(selectedOption) = 0 Or Len(comp) = 0 Or comp = "TODOS" Then
        ClearComponentOutputs ws
        PaintMessage ws, "A13", "Selecciona un componente clasificado", "Esta hoja analiza el consumo, las frecuencias, el detalle y las alertas del componente seleccionado."
        GoTo Done
    End If
    ws.Range("A15").ClearContents

    If Target = "TODO" Or Target = "CONSUMO" Then
        Set src = FindBestTable(Array("tblCacheACKpiDia", "tblCacheAGKpiDia"))
        If src Is Nothing Or src.DataBodyRange Is Nothing Then
            PaintMessage ws, "A6", "No se encontraron caches optimizados.", "Regenera el libro para crear tblCacheAGKpiDia."
            GoTo Done
        End If
        data = src.DataBodyRange.Value
        idxDia = ColumnIndex(src, "DIA")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxCod = ColumnIndex(src, "CODIGO_PRODUCTO")
        idxCond = ColumnIndex(src, "CONDICION")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
    End If

    If Target = "TODO" Then
        Set pads = CreateObject("Scripting.Dictionary")
        Set fams = CreateObject("Scripting.Dictionary")
        Set sistemas = CreateObject("Scripting.Dictionary")
        Set codigos = CreateObject("Scripting.Dictionary")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, idxComp, comp, idxCond, conditionFilter) Then
                salidas = NumVal(GetCell(data, i, idxSalidas))
                qty = NumVal(GetCell(data, i, idxCant))
                cost = NumVal(GetCell(data, i, idxCosto))
                d = DateNumber(GetCell(data, i, idxUlt))
                totalSalidas = totalSalidas + salidas
                totalQty = totalQty + qty
                totalCost = totalCost + cost
                If d >= lastDate Then lastDate = d
                AddUnique pads, CleanKey(GetCell(data, i, idxPadron))
                AddUnique fams, CleanKey(GetCell(data, i, idxFam))
                AddUnique sistemas, CleanKey(GetCell(data, i, idxSis))
                AddUnique codigos, CleanKey(GetCell(data, i, idxCod))
            End If
        Next i
        If sistemas.Count = 1 Then
            systemKeys = sistemas.keys
            sistemaContexto = CStr(systemKeys(LBound(systemKeys)))
        ElseIf sistemas.Count > 1 Then
            sistemaContexto = "VARIOS"
        End If
        Set src = FindBestTable(Array("tblCacheACDetalle"))
        If Not src Is Nothing And Not src.DataBodyRange Is Nothing Then
            data = src.DataBodyRange.Value
            idxDia = ColumnIndex(src, "FECHA")
            idxPadron = ColumnIndex(src, "PADRON")
            idxFam = ColumnIndex(src, "FAMILIA_BUS")
            idxComp = ColumnIndex(src, "COMPONENTE")
            idxSis = ColumnIndex(src, "SISTEMA")
            idxCond = ColumnIndex(src, "CONDICION")
            idxKm = ColumnIndex(src, "KM_SALIDA")
            For i = 1 To UBound(data, 1)
                If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, idxComp, comp, idxCond, conditionFilter) Then
                    d = DateNumber(GetCell(data, i, idxDia))
                    If d >= lastDate Then
                        lastDate = d
                        latestPadron = CleanKey(GetCell(data, i, idxPadron))
                        kmLatest = NumVal(GetCell(data, i, idxKm))
                    End If
                End If
            Next i
        End If
        PaintAnalysisComponentKpis ws, Array("Total salidas", "Cantidad total", "Costo referencial", "Padrones", "Ultima salida", "Dias desde ultima", "Km desde ultima", "Codigos ERP"), _
            Array(totalSalidas, totalQty, MoneyText(totalCost), pads.Count, DateText(lastDate), DaysSinceText(lastDate), KmSinceText(latestPadron, kmLatest), codigos.Count)
    End If
    If Target = "TODO" Or Target = "CONSUMO" Then
        Set consumo = CreateObject("Scripting.Dictionary")
        Set src = FindBestTable(Array("tblCacheACKpiDia", "tblCacheAGKpiDia"))
        data = src.DataBodyRange.Value
        idxDia = ColumnIndex(src, "DIA")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxCond = ColumnIndex(src, "CONDICION")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, idxComp, comp, idxCond, conditionFilter) Then
                k = PeriodKey(GetCell(data, i, idxDia), "", periodo)
                AddMetricValue consumo, k, NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
            End If
        Next i
        AnalysisSectionTitle ws, "A13", "Consumo en el tiempo", "W"
        PaintAnalysisToolbarStats ws, "I15", Array("Periodos", "Mostrados", "Mayor periodo"), Array(consumo.Count, WorksheetFunction.Min(16, consumo.Count), TopKeyByMetric(consumo, MetricIndex(metCons)))
        WriteEvolution ws, consumo, metCons, "A17", "tblV5ACConsumo", 16
        AddChartFromTable ws, "chtV5ACConsumo", "tblV5ACConsumo", "PERIODO", MetricOutputName(metCons), "J17", "Consumo por " & LCase$(periodo) & " - " & selectedOption, ChartKind(tipoCons, False), ws.Range("J17:W33").Width, ws.Range("J17:W33").Height
    End If
    If Target = "TODO" Or Target = "RANKING" Then
        Set src = FindBestTable(Array("tblCacheACKpiDia", "tblCacheAGKpiDia"))
        If src Is Nothing Or src.DataBodyRange Is Nothing Then Err.Raise 5, , "Falta tblCacheAGKpiDia"
        data = src.DataBodyRange.Value
        idxDia = ColumnIndex(src, "DIA")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxCod = ColumnIndex(src, "CODIGO_PRODUCTO")
        idxCond = ColumnIndex(src, "CONDICION")
        idxSalidas = ColumnIndex(src, "SALIDAS")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxCosto = ColumnIndex(src, "COSTO")
        idxUlt = ColumnIndex(src, "ULTIMA_SALIDA")
        dimKey = DimensionKey(rankDim)
        Set rank = CreateObject("Scripting.Dictionary")
        Set rankPads = CreateObject("Scripting.Dictionary")
        For i = 1 To UBound(data, 1)
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, idxComp, comp, idxCond, conditionFilter) Then
                Select Case dimKey
                    Case "SISTEMA": g = CleanText(GetCell(data, i, idxSis))
                    Case "FAMILIA": g = CleanText(GetCell(data, i, idxFam))
                    Case "CODIGO_ERP": g = CleanText(GetCell(data, i, idxCod))
                    Case Else: g = CleanText(GetCell(data, i, idxPadron))
                End Select
                AddMetricValue rank, g, NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
                AddPadToGroup rankPads, g, CleanKey(GetCell(data, i, idxPadron))
            End If
        Next i
        AnalysisSectionTitle ws, "A36", "Ranking de impacto", "W"
        PaintAnalysisToolbarStats ws, "I38", Array("Grupos", "Mostrados", "Grupo lider"), Array(rank.Count, WorksheetFunction.Min(topN, rank.Count), TopKeyByMetric(rank, MetricIndex(rankMetric), rankPads))
        WriteRanking ws, rank, rankPads, rankMetric, rankDim, topN, "A40", "tblV5ACRanking"
        AddChartFromTable ws, "chtV5ACRanking", "tblV5ACRanking", "GRUPO", MetricOutputName(rankMetric), "J40", "Top " & LCase$(rankDim) & " por " & LCase$(rankMetric) & " - " & selectedOption, xlBarClustered, ws.Range("J40:W55").Width, ws.Range("J40:W55").Height
    End If
    If Target = "TODO" Or Target = "DESEMPENO" Then
        WriteACPerformance ws, comp, conditionFilter, fam, sistema, selectedOption
    End If
    If Target = "TODO" Or Target = "DETALLE" Then
        Set detalle = New Collection
        Set detalleSistemas = CreateObject("Scripting.Dictionary")
        Set src = FindBestTable(Array("tblCacheACDetalle", "tblACDetalleReciente"))
        If src Is Nothing Or src.DataBodyRange Is Nothing Then Err.Raise 5, , "Falta tblCacheACDetalle"
        data = src.DataBodyRange.Value
        idxDia = ColumnIndex(src, "FECHA")
        idxOT = ColumnIndex(src, "OT")
        idxPadron = ColumnIndex(src, "PADRON")
        idxFam = ColumnIndex(src, "FAMILIA_BUS")
        idxCod = ColumnIndex(src, "CODIGO_PRODUCTO")
        idxCond = ColumnIndex(src, "CONDICION")
        idxDesc = ColumnIndex(src, "DESCRIPCION")
        idxCant = ColumnIndex(src, "CANTIDAD")
        idxComp = ColumnIndex(src, "COMPONENTE")
        idxSis = ColumnIndex(src, "SISTEMA")
        idxCosto = ColumnIndex(src, "COSTO")
        idxKm = ColumnIndex(src, "KM_SALIDA")
        For i = 1 To UBound(data, 1)
            If detalle.Count >= 45 Then Exit For
            If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, idxComp, comp, idxCond, conditionFilter) Then
                detalle.Add Array(GetCell(data, i, idxDia), GetCell(data, i, idxOT), GetCell(data, i, idxPadron), GetCell(data, i, idxFam), GetCell(data, i, idxCod), GetCell(data, i, idxCond), GetCell(data, i, idxDesc), NumVal(GetCell(data, i, idxCant)), GetCell(data, i, idxComp), GetCell(data, i, idxSis), NumVal(GetCell(data, i, idxCosto)), GetCell(data, i, idxKm))
                AddUnique detalleSistemas, CleanKey(GetCell(data, i, idxSis))
            End If
        Next i
        If Len(sistemaContexto) = 0 Then
            If detalleSistemas.Count = 1 Then
                systemKeys = detalleSistemas.keys
                sistemaContexto = CStr(systemKeys(LBound(systemKeys)))
            ElseIf detalleSistemas.Count > 1 Then
                sistemaContexto = "VARIOS"
            End If
        End If
        If Len(sistemaContexto) = 0 Then sistemaContexto = "SIN DATO"

        detailTableRow = 94
        detailEndRow = detailTableRow + WorksheetFunction.Max(1, detalle.Count)
        alertTitleRow = detailEndRow + 3
        alertCardRow = alertTitleRow + 2
        alertTableRow = alertTitleRow + 6
        alertEndRow = alertTableRow + 13
        PaintAnalysisPanel ws, "A88:W" & CStr(detailEndRow + 1)
        PaintAnalysisPanel ws, "A" & CStr(alertTitleRow) & ":W" & CStr(alertEndRow)
        AnalysisSectionTitle ws, "A88", "Detalle resumido", "W"
        PaintAnalysisCardsAtRanges ws, Array("A90:E92", "G90:K92", "M90:Q92"), Array("Filas", "Mostrados", "Componente"), Array(detalle.Count, detalle.Count, selectedOption)
        WriteDetail ws, detalle, "A" & CStr(detailTableRow), "tblV5ACDetalle"
        AnalysisSectionTitle ws, "A" & CStr(alertTitleRow), "Alertas", "W"
        PaintAnalysisCardsAtRanges ws, Array("A" & CStr(alertCardRow) & ":E" & CStr(alertCardRow + 2), "G" & CStr(alertCardRow) & ":K" & CStr(alertCardRow + 2), "M" & CStr(alertCardRow) & ":Q" & CStr(alertCardRow + 2)), Array("Componente", "Sistema", "Fuente"), Array(selectedOption, sistemaContexto, "Alertas")
        WriteAlerts ws, comp, conditionFilter, vbNullString, "A" & CStr(alertTableRow), "tblV5ACAlertas"
    End If
Done:
    gACTarget = vbNullString
    ApplyVisualProfileSafe "ANALISIS"
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    failNumber = Err.Number
    failDescription = Err.Description
    gACTarget = vbNullString
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    If Application.Visible Then
        MsgBox "No se pudo actualizar Analisis Componentes." & vbCrLf & failDescription, vbExclamation, "Allin V5"
    Else
        Err.Raise failNumber, "AllinComponentes_AplicarFiltros", failDescription
    End If
End Sub

Public Sub AllinComponentes_LimpiarFiltros()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Analisis Componentes")
    ClearUiInput ws, "uiACComponente", "A5"
    UiRange(ws, "uiACCondicion", "E5").Value = "TODOS"
    ClearUiInput ws, "uiACPadron", "I5"
    ClearUiInput ws, "uiACFamilia", "M5"
    ClearUiInput ws, "uiACFechaInicio", "Q5"
    ClearUiInput ws, "uiACFechaFin", "U5"
    UiRange(ws, "uiACPeriodo", "B15").Value = "MENSUAL"
    UiRange(ws, "uiACMetricaConsumo", "D15").Value = "SALIDAS"
    UiRange(ws, "uiACGrafico", "F15").Value = "COLUMNAS"
    UiRange(ws, "uiACAgruparRanking", "B38").Value = "PADRON"
    UiRange(ws, "uiACMetricaRanking", "D38").Value = "SALIDAS"
    UiRange(ws, "uiACTopN", "F38").Value = "10"
    AllinComponentes_ActualizarTodo
End Sub

Public Sub AllinComponentes_VerFicha()
    Dim p As String
    p = Trim$(CStr(UiRange(ThisWorkbook.Worksheets("Analisis Componentes"), "uiACPadron", "I5").Value))
    If Len(p) = 0 Or UCase$(p) = "TODOS" Then
        MsgBox "Selecciona un padron para abrir la ficha.", vbInformation, "Allin V5"
        Exit Sub
    End If
    ThisWorkbook.Worksheets("Ficha Preventivo").Range("B4").Value = p
    AllinFicha_ActualizarPadron
    ThisWorkbook.Worksheets("Ficha Preventivo").Activate
End Sub

Private Function CollectSRVistaMatches(ByVal src As ListObject, ByVal ws As Worksheet) As Collection
    Dim result As New Collection, data As Variant
    Dim idxDate As Long, idxPad As Long, idxComp As Long
    Dim fIni As Double, fFin As Double, padron As String, componente As String
    Dim d As Double, i As Long
    data = src.DataBodyRange.Value
    idxDate = ColumnIndex(src, "FECHA_ULTIMA")
    idxPad = ColumnIndex(src, "PADRON")
    idxComp = ColumnIndex(src, "COMPONENTE")
    padron = CleanKey(ws.Range("B3").Value)
    componente = CleanKey(ws.Range("D3").Value)
    fIni = DateNumber(ws.Range("F3").Value)
    fFin = DateNumber(ws.Range("H3").Value)
    For i = 1 To UBound(data, 1)
        d = DateNumber(GetCell(data, i, idxDate))
        If fIni > 0 And d > 0 And d < fIni Then GoTo NextSRVista
        If fFin > 0 And d > 0 And d > fFin Then GoTo NextSRVista
        If Len(padron) > 0 And padron <> "TODOS" And CleanKey(GetCell(data, i, idxPad)) <> padron Then GoTo NextSRVista
        If Len(componente) > 0 And componente <> "TODOS" And CleanKey(GetCell(data, i, idxComp)) <> componente Then GoTo NextSRVista
        result.Add i
NextSRVista:
    Next i
    Set CollectSRVistaMatches = result
End Function

Private Sub PaintSRVistaCards(ByVal ws As Worksheet, ByVal padrones As Long, ByVal cases As Long, ByVal critical As Long)
    Dim labels As Variant, values As Variant, starts As Variant, i As Long, box As Range
    labels = Array("PADRONES AFECTADOS", "CASOS DETECTADOS", "CRITICOS")
    values = Array(padrones, cases, critical)
    starts = Array(10, 12, 14)
    For i = 0 To 2
        Set box = ws.Range(ws.Cells(3, starts(i)), ws.Cells(5, starts(i) + 1))
        box.UnMerge
        box.Clear
        With ws.Range(ws.Cells(3, starts(i)), ws.Cells(3, starts(i) + 1))
            .Merge: .Value = labels(i): .Font.Bold = True: .Font.Size = 8
            .Font.Color = RGB(102, 112, 111): .HorizontalAlignment = xlCenter
        End With
        With ws.Range(ws.Cells(4, starts(i)), ws.Cells(5, starts(i) + 1))
            .Merge: .Value = values(i): .Font.Bold = True: .Font.Size = 16
            .HorizontalAlignment = xlCenter: .VerticalAlignment = xlCenter
        End With
        With box
            .Interior.Color = RGB(255, 255, 255)
            .Borders.LineStyle = xlContinuous: .Borders.Color = RGB(198, 208, 207)
        End With
        With box.Borders(xlEdgeTop)
            .LineStyle = xlContinuous: .Color = RGB(215, 118, 44): .Weight = xlMedium
        End With
    Next i
End Sub

Private Sub WriteSRHierarchy(ByVal ws As Worksheet, ByVal src As ListObject, ByVal detailSrc As ListObject, ByVal matches As Collection, ByVal maxParents As Long)
    Dim headers As Variant, parentData As Variant, detailData As Variant, body() As Variant
    Dim detailMap As Object, parentRows As New Collection, groupStarts As New Collection, groupEnds As New Collection
    Dim idxId As Long, idxType As Long, idxPad As Long, idxSystem As Long, idxComp As Long
    Dim idxStart As Long, idxLast As Long, idxEvents As Long, idxCodes As Long, idxDescription As Long, idxQuantity As Long, idxCost As Long, idxCostStatus As Long, idxCondition As Long
    Dim idxKm As Long, idxDays As Long, idxRef As Long, idxRefSource As Long, idxPct As Long, idxResult As Long, idxSeverity As Long, idxObs As Long
    Dim dId As Long, dRole As Long, dDate As Long, dOt As Long, dSystem As Long, dComp As Long, dCode As Long
    Dim dDesc As Long, dQty As Long, dUnit As Long, dCost As Long, dCondition As Long, dKm As Long, dKmDelta As Long
    Dim dRef As Long, dRefSource As Long, dPct As Long, dObs As Long
    Dim nParents As Long, totalRows As Long, i As Long, j As Long, r As Long, outRow As Long
    Dim caseId As String, indexText As String, indexes As Variant, childStart As Long, excelRow As Long
    headers = Array("PADRON", "ID CASO", "FECHA / PERIODO", "SISTEMA", "COMPONENTE", "TIPO / ROL", _
        "OT / EVENTOS", "CODIGO(S)", "DESCRIPCION ERP", "CANTIDAD / UNIDAD", "COSTO ESTIMADO", "CONDICION", "KM / INTERVALO", _
        "FRECUENCIA EVALUADA", "FUENTE FRECUENCIA", "% VIDA LOGRADA", "ALERTA / OBSERVACION")
    For i = 0 To UBound(headers): ws.Cells(SR_HEADER_ROW, i + 1).Value = headers(i): Next i
    With ws.Range("A" & SR_HEADER_ROW & ":Q" & SR_HEADER_ROW)
        .Interior.Color = RGB(197, 84, 39): .Font.Color = RGB(255, 255, 255): .Font.Bold = True
        .HorizontalAlignment = xlCenter: .VerticalAlignment = xlCenter: .WrapText = True
        .Borders.LineStyle = xlContinuous: .Borders.Color = RGB(255, 255, 255)
    End With
    If matches.Count = 0 Then
        ws.Cells(SR_FIRST_DATA_ROW, 1).Value = "No hay casos para los filtros seleccionados."
        Exit Sub
    End If
    parentData = src.DataBodyRange.Value
    Set detailMap = CreateObject("Scripting.Dictionary")
    If Not detailSrc Is Nothing Then
        If Not detailSrc.DataBodyRange Is Nothing Then
            detailData = detailSrc.DataBodyRange.Value
            dId = ColumnIndex(detailSrc, "ID_CASO_VISTA")
            For i = 1 To UBound(detailData, 1)
                caseId = CleanText(GetCell(detailData, i, dId))
                If detailMap.Exists(caseId) Then
                    detailMap(caseId) = detailMap(caseId) & "," & CStr(i)
                Else
                    detailMap.Add caseId, CStr(i)
                End If
            Next i
        End If
    End If
    idxId = ColumnIndex(src, "ID_CASO_VISTA"): idxType = ColumnIndex(src, "TIPO_CASO")
    idxPad = ColumnIndex(src, "PADRON"): idxSystem = ColumnIndex(src, "SISTEMA"): idxComp = ColumnIndex(src, "COMPONENTE")
    idxStart = ColumnIndex(src, "FECHA_INICIO"): idxLast = ColumnIndex(src, "FECHA_ULTIMA")
    idxEvents = ColumnIndex(src, "EVENTOS"): idxCodes = ColumnIndex(src, "CODIGOS_DISTINTOS")
    idxDescription = ColumnIndex(src, "DESCRIPCION_RESUMEN")
    idxQuantity = ColumnIndex(src, "CANTIDAD_UNIDAD_RESUMEN")
    idxCost = ColumnIndex(src, "COSTO_ESTIMADO_RESUMEN"): idxCostStatus = ColumnIndex(src, "ESTADO_COSTO_RESUMEN")
    idxCondition = ColumnIndex(src, "CONDICION_RESUMEN"): idxKm = ColumnIndex(src, "KM_ENTRE")
    idxDays = ColumnIndex(src, "DIAS_ENTRE"): idxRef = ColumnIndex(src, "VIDA_REFERENCIA")
    idxRefSource = ColumnIndex(src, "FUENTE_VIDA_REFERENCIA"): idxPct = ColumnIndex(src, "PCT_VIDA_CONSUMIDA")
    idxResult = ColumnIndex(src, "RESULTADO"): idxSeverity = ColumnIndex(src, "SEVERIDAD"): idxObs = ColumnIndex(src, "OBSERVACION")
    If Not detailSrc Is Nothing Then
        dRole = ColumnIndex(detailSrc, "ROL"): dDate = ColumnIndex(detailSrc, "FECHA"): dOt = ColumnIndex(detailSrc, "OT")
        dSystem = ColumnIndex(detailSrc, "SISTEMA"): dComp = ColumnIndex(detailSrc, "COMPONENTE")
        dCode = ColumnIndex(detailSrc, "CODIGO_PRODUCTO"): dDesc = ColumnIndex(detailSrc, "DESCRIPCION")
        dQty = ColumnIndex(detailSrc, "CANTIDAD"): dUnit = ColumnIndex(detailSrc, "UNIDAD")
        dCost = ColumnIndex(detailSrc, "COSTO_ESTIMADO"): dCondition = ColumnIndex(detailSrc, "CONDICION")
        dKm = ColumnIndex(detailSrc, "KM_EVENTO"): dKmDelta = ColumnIndex(detailSrc, "KM_DESDE_ANTERIOR")
        dRef = ColumnIndex(detailSrc, "VIDA_REFERENCIA"): dRefSource = ColumnIndex(detailSrc, "FUENTE_VIDA_REFERENCIA")
        dPct = ColumnIndex(detailSrc, "PCT_VIDA_CONSUMIDA"): dObs = ColumnIndex(detailSrc, "OBSERVACION")
    End If
    nParents = WorksheetFunction.Min(maxParents, matches.Count)
    totalRows = nParents
    For i = 1 To nParents
        r = CLng(matches(i)): caseId = CleanText(GetCell(parentData, r, idxId))
        If detailMap.Exists(caseId) Then totalRows = totalRows + UBound(Split(detailMap(caseId), ",")) + 1
    Next i
    ReDim body(1 To totalRows, 1 To 17)
    outRow = 0
    For i = 1 To nParents
        r = CLng(matches(i)): caseId = CleanText(GetCell(parentData, r, idxId))
        outRow = outRow + 1: parentRows.Add SR_HEADER_ROW + outRow
        body(outRow, 1) = GetCell(parentData, r, idxPad): body(outRow, 2) = caseId
        body(outRow, 3) = GetCell(parentData, r, idxStart) & " a " & GetCell(parentData, r, idxLast)
        body(outRow, 4) = GetCell(parentData, r, idxSystem): body(outRow, 5) = GetCell(parentData, r, idxComp)
        body(outRow, 6) = GetCell(parentData, r, idxType): body(outRow, 7) = GetCell(parentData, r, idxEvents) & " eventos"
        body(outRow, 8) = GetCell(parentData, r, idxCodes) & " codigo(s)"
        body(outRow, 9) = GetCell(parentData, r, idxDescription)
        body(outRow, 10) = GetCell(parentData, r, idxQuantity)
        If CleanKey(GetCell(parentData, r, idxCostStatus)) = "COMPLETO" And IsNumeric(GetCell(parentData, r, idxCost)) Then
            body(outRow, 11) = GetCell(parentData, r, idxCost)
        Else
            body(outRow, 11) = "Costo incompleto; ver detalle"
        End If
        body(outRow, 12) = GetCell(parentData, r, idxCondition)
        If Len(CleanText(GetCell(parentData, r, idxKm))) > 0 Or Len(CleanText(GetCell(parentData, r, idxDays))) > 0 Then _
            body(outRow, 13) = Format$(NumVal(GetCell(parentData, r, idxKm)), "#,##0") & " km / " & GetCell(parentData, r, idxDays) & " dias"
        body(outRow, 14) = GetCell(parentData, r, idxRef)
        body(outRow, 15) = GetCell(parentData, r, idxRefSource)
        If Len(CleanText(GetCell(parentData, r, idxPct))) > 0 Then body(outRow, 16) = GetCell(parentData, r, idxPct) Else body(outRow, 16) = GetCell(parentData, r, idxResult)
        body(outRow, 17) = GetCell(parentData, r, idxSeverity) & " - " & GetCell(parentData, r, idxObs)
        If detailMap.Exists(caseId) Then
            childStart = outRow + 1: indexes = Split(detailMap(caseId), ",")
            For j = LBound(indexes) To UBound(indexes)
                outRow = outRow + 1: r = CLng(indexes(j))
                body(outRow, 1) = "   >": body(outRow, 3) = GetCell(detailData, r, dDate)
                body(outRow, 4) = GetCell(detailData, r, dSystem): body(outRow, 5) = GetCell(detailData, r, dComp)
                body(outRow, 6) = GetCell(detailData, r, dRole): body(outRow, 7) = GetCell(detailData, r, dOt)
                body(outRow, 8) = GetCell(detailData, r, dCode)
                body(outRow, 9) = GetCell(detailData, r, dDesc)
                body(outRow, 10) = GetCell(detailData, r, dQty) & IIf(Len(CleanText(GetCell(detailData, r, dUnit))) > 0, " " & GetCell(detailData, r, dUnit), "")
                body(outRow, 11) = GetCell(detailData, r, dCost)
                body(outRow, 12) = GetCell(detailData, r, dCondition)
                body(outRow, 13) = GetCell(detailData, r, dKm)
                If Len(CleanText(GetCell(detailData, r, dKmDelta))) > 0 Then body(outRow, 13) = body(outRow, 13) & " (" & Format$(NumVal(GetCell(detailData, r, dKmDelta)), "#,##0") & " km)"
                body(outRow, 14) = GetCell(detailData, r, dRef)
                body(outRow, 15) = GetCell(detailData, r, dRefSource)
                body(outRow, 16) = GetCell(detailData, r, dPct)
                body(outRow, 17) = GetCell(detailData, r, dObs)
            Next j
            groupStarts.Add SR_HEADER_ROW + childStart: groupEnds.Add SR_HEADER_ROW + outRow
        End If
    Next i
    ws.Cells(SR_FIRST_DATA_ROW, 1).Resize(totalRows, 17).Value = body
    With ws.Range("A" & SR_FIRST_DATA_ROW & ":Q" & SR_HEADER_ROW + totalRows)
        .Font.Name = "Aptos": .Font.Size = 9: .VerticalAlignment = xlCenter
        .Borders.LineStyle = xlContinuous: .Borders.Color = RGB(218, 223, 221)
    End With
    For i = 1 To parentRows.Count
        excelRow = CLng(parentRows(i))
        With ws.Range("A" & excelRow & ":Q" & excelRow)
            .Interior.Color = RGB(252, 228, 214): .Font.Bold = True: .WrapText = True
            .Borders(xlEdgeTop).Color = RGB(197, 84, 39): .Borders(xlEdgeTop).Weight = xlMedium
        End With
        If IsNumeric(ws.Cells(excelRow, 16).Value) Then ws.Cells(excelRow, 16).NumberFormat = "0.0%"
    Next i
    For i = 1 To groupStarts.Count
        ws.Rows(CLng(groupStarts(i)) & ":" & CLng(groupEnds(i))).Rows.Group
    Next i
    On Error Resume Next
    ws.Outline.SummaryRow = xlAbove
    ws.Outline.ShowLevels RowLevels:=1
    On Error GoTo 0
    ws.Range("A" & SR_HEADER_ROW & ":Q" & SR_HEADER_ROW + totalRows).VerticalAlignment = xlCenter
    ws.Columns("A").ColumnWidth = 9: ws.Columns("B").ColumnWidth = 25: ws.Columns("C").ColumnWidth = 22
    ws.Columns("D").ColumnWidth = 23: ws.Columns("E").ColumnWidth = 24: ws.Columns("F").ColumnWidth = 20
    ws.Columns("G").ColumnWidth = 14: ws.Columns("H").ColumnWidth = 20: ws.Columns("I").ColumnWidth = 38
    ws.Columns("J").ColumnWidth = 16: ws.Columns("K").ColumnWidth = 17: ws.Columns("L").ColumnWidth = 18
    ws.Columns("M").ColumnWidth = 22: ws.Columns("N").ColumnWidth = 18: ws.Columns("O").ColumnWidth = 30
    ws.Columns("P").ColumnWidth = 15: ws.Columns("Q").ColumnWidth = 44
    ws.Range("K" & SR_FIRST_DATA_ROW & ":K" & SR_HEADER_ROW + totalRows).NumberFormat = """S/ ""#,##0.00"
    ws.Range("N" & SR_FIRST_DATA_ROW & ":N" & SR_HEADER_ROW + totalRows).NumberFormat = "#,##0"
    ws.Range("P" & SR_FIRST_DATA_ROW & ":P" & SR_HEADER_ROW + totalRows).NumberFormat = "0.0%"
    ws.Range("I" & SR_FIRST_DATA_ROW & ":I" & SR_HEADER_ROW + totalRows).WrapText = True
    ws.Range("O" & SR_FIRST_DATA_ROW & ":Q" & SR_HEADER_ROW + totalRows).WrapText = True
    ws.Range("A" & SR_HEADER_ROW & ":Q" & SR_HEADER_ROW + totalRows).AutoFilter
    ws.Activate
    ActiveWindow.FreezePanes = False
    ActiveWindow.SplitRow = 0
    ActiveWindow.SplitColumn = 0
End Sub

Private Sub WriteSRFullDetail(ByVal ws As Worksheet, ByVal parentSrc As ListObject, ByVal detailSrc As ListObject, ByVal matches As Collection, ByVal addr As String, ByVal tableName As String)
    Dim allowed As Object, parentData As Variant, detailData As Variant, headers As Variant, body() As Variant
    Dim idxParentId As Long, idxDetailId As Long, i As Long, c As Long, n As Long, r As Long, cols As Long
    Set allowed = CreateObject("Scripting.Dictionary")
    parentData = parentSrc.DataBodyRange.Value: idxParentId = ColumnIndex(parentSrc, "ID_CASO_VISTA")
    For i = 1 To matches.Count
        r = CLng(matches(i)): allowed(CleanText(GetCell(parentData, r, idxParentId))) = True
    Next i
    cols = detailSrc.ListColumns.Count
    ReDim headers(0 To cols - 1)
    For c = 1 To cols: headers(c - 1) = detailSrc.ListColumns(c).Name: Next c
    If detailSrc.DataBodyRange Is Nothing Then
        WriteTable ws, tableName, addr, headers, Empty, 0, cols
        Exit Sub
    End If
    detailData = detailSrc.DataBodyRange.Value: idxDetailId = ColumnIndex(detailSrc, "ID_CASO_VISTA")
    For i = 1 To UBound(detailData, 1)
        If allowed.Exists(CleanText(GetCell(detailData, i, idxDetailId))) Then n = n + 1
    Next i
    If n = 0 Then
        WriteTable ws, tableName, addr, headers, Empty, 0, cols
        Exit Sub
    End If
    ReDim body(1 To n, 1 To cols): n = 0
    For i = 1 To UBound(detailData, 1)
        If allowed.Exists(CleanText(GetCell(detailData, i, idxDetailId))) Then
            n = n + 1
            For c = 1 To cols: body(n, c) = detailData(i, c): Next c
        End If
    Next i
    WriteTable ws, tableName, addr, headers, body, n, cols
    On Error Resume Next
    ws.ListObjects(tableName).ListColumns("PCT_VIDA_CONSUMIDA").DataBodyRange.NumberFormat = "0.0%"
    ws.ListObjects(tableName).ListColumns("VIDA_REFERENCIA").DataBodyRange.NumberFormat = "#,##0"
    ws.ListObjects(tableName).ListColumns("COSTO_ESTIMADO").DataBodyRange.NumberFormat = """S/ ""#,##0.00"
    On Error GoTo 0
End Sub

Private Function CollectSRMatches(ByVal src As ListObject, ByVal ws As Worksheet) As Collection
    Dim result As New Collection, data As Variant
    Dim idxDate As Long, idxPad As Long, idxFam As Long, idxSis As Long, idxComp As Long, idxAlert As Long, idxTrans As Long
    Dim fIni As Double, fFin As Double, padron As String, familia As String, sistema As String, componente As String
    Dim alerta As String, transicion As String, d As Double, i As Long
    data = src.DataBodyRange.Value
    idxDate = ColumnIndex(src, "FECHA_REPETIDA")
    idxPad = ColumnIndex(src, "PADRON")
    idxFam = ColumnIndex(src, "FAMILIA_BUS")
    idxSis = ColumnIndex(src, "SISTEMA")
    idxComp = ColumnIndex(src, "COMPONENTE")
    idxAlert = ColumnIndex(src, "ALERTA")
    idxTrans = ColumnIndex(src, "TRANSICION")
    fIni = DateNumber(ws.Range("B3").Value)
    fFin = DateNumber(ws.Range("D3").Value)
    padron = CleanKey(ws.Range("F3").Value)
    familia = CleanKey(ws.Range("H3").Value)
    sistema = CleanKey(ws.Range("J3").Value)
    componente = CleanKey(ws.Range("L3").Value)
    alerta = CleanKey(ws.Range("B5").Value)
    transicion = CleanKey(ws.Range("D5").Value)
    For i = 1 To UBound(data, 1)
        d = DateNumber(GetCell(data, i, idxDate))
        If fIni > 0 And d > 0 And d < fIni Then GoTo NextSRMatch
        If fFin > 0 And d > 0 And d > fFin Then GoTo NextSRMatch
        If Len(padron) > 0 And padron <> "TODOS" And CleanKey(GetCell(data, i, idxPad)) <> padron Then GoTo NextSRMatch
        If Len(familia) > 0 And familia <> "TODOS" And CleanKey(GetCell(data, i, idxFam)) <> familia Then GoTo NextSRMatch
        If Len(sistema) > 0 And sistema <> "TODOS" And CleanKey(GetCell(data, i, idxSis)) <> sistema Then GoTo NextSRMatch
        If Len(componente) > 0 And componente <> "TODOS" And CleanKey(GetCell(data, i, idxComp)) <> componente Then GoTo NextSRMatch
        If Len(alerta) > 0 And alerta <> "TODOS" And alerta <> "CASOS REPETIDOS" And CleanKey(GetCell(data, i, idxAlert)) <> alerta Then GoTo NextSRMatch
        If Len(transicion) > 0 And transicion <> "TODAS" And CleanKey(GetCell(data, i, idxTrans)) <> transicion Then GoTo NextSRMatch
        result.Add i
NextSRMatch:
    Next i
    Set CollectSRMatches = result
End Function

Private Function GetSRParameter(ByVal parameterName As String, ByVal fallback As Variant) As Variant
    Dim lo As ListObject, data As Variant, idxName As Long, idxValue As Long, i As Long
    Set lo = FindBestTable(Array("tblSRParametros"))
    If lo Is Nothing Then
        GetSRParameter = fallback
        Exit Function
    End If
    If lo.DataBodyRange Is Nothing Then
        GetSRParameter = fallback
        Exit Function
    End If
    idxName = ColumnIndex(lo, "PARAMETRO")
    idxValue = ColumnIndex(lo, "VALOR")
    data = lo.DataBodyRange.Value
    For i = 1 To UBound(data, 1)
        If CleanKey(GetCell(data, i, idxName)) = CleanKey(parameterName) Then
            GetSRParameter = GetCell(data, i, idxValue)
            Exit Function
        End If
    Next i
    GetSRParameter = fallback
End Function

Private Sub PaintSRCriteria(ByVal ws As Worksheet)
    Dim threshold As Double, critical As Double, high As Double, fallbackDays As Long, fallbackKm As Double
    Dim box As Range, labels As Variant, ranges As Variant, i As Long
    threshold = NumVal(GetSRParameter("UMBRAL_CON_REFERENCIA", 0.75))
    critical = NumVal(GetSRParameter("LIMITE_CRITICO", 0.25))
    high = NumVal(GetSRParameter("LIMITE_ALTO", 0.5))
    fallbackDays = CLng(NumVal(GetSRParameter("RESPALDO_SIN_REFERENCIA_DIAS", 30)))
    fallbackKm = NumVal(GetSRParameter("RESPALDO_SIN_REFERENCIA_KM", 5000))
    labels = Array( _
        "Con referencia: caso < " & Format$(threshold, "0%") & " de vida", _
        "Critico: < " & Format$(critical, "0%"), _
        "Alto: " & Format$(critical, "0%") & " a < " & Format$(high, "0%"), _
        "Medio: " & Format$(high, "0%") & " a < " & Format$(threshold, "0%"), _
        "Sin referencia: <= " & fallbackDays & " dias o <= " & Format$(fallbackKm, "#,##0") & " km")
    ranges = Array("A8:C8", "D8:F8", "G8:I8", "J8:L8", "M8:Q8")
    ws.Range("A7:Q8").UnMerge
    ws.Range("A7:Q8").Clear
    Set box = ws.Range("A7:Q8")
    With box
        .Interior.Color = RGB(255, 255, 255)
        .Borders.LineStyle = xlContinuous
        .Borders.Color = RGB(198, 208, 207)
        .Font.Name = "Aptos"
        .Font.Size = 8
        .WrapText = True
    End With
    With ws.Range("A7:Q7")
        .Merge
        .Value = "CRITERIOS DE DETECCION - el intervalo pertenece a la pieza instalada en la salida anterior"
        .Interior.Color = RGB(180, 45, 28)
        .Font.Color = RGB(255, 255, 255)
        .Font.Bold = True
        .Font.Size = 9
        .HorizontalAlignment = xlCenter
        .VerticalAlignment = xlCenter
    End With
    For i = 0 To UBound(labels)
        With ws.Range(ranges(i))
            .Merge
            .Value = labels(i)
            .HorizontalAlignment = xlCenter
            .VerticalAlignment = xlCenter
            .IndentLevel = 0
        End With
    Next i
    box.Borders(xlEdgeTop).Color = RGB(215, 118, 44)
    box.Borders(xlEdgeTop).Weight = xlThick
End Sub

Private Function MedianCollection(ByVal values As Collection) As Variant
    Dim a() As Double, i As Long
    If values Is Nothing Or values.Count = 0 Then
        MedianCollection = "Sin datos"
        Exit Function
    End If
    ReDim a(1 To values.Count)
    For i = 1 To values.Count
        a(i) = CDbl(values(i))
    Next i
    MedianCollection = Round(Application.WorksheetFunction.Median(a), 0)
End Function

Private Sub WriteSRRanking(ByVal ws As Worksheet, ByVal d As Object, ByVal maxRows As Long, ByVal addr As String, ByVal tableName As String, ByVal groupHeader As String)
    Dim keys As Variant, body() As Variant, a As Variant, n As Long, i As Long
    If d Is Nothing Or d.Count = 0 Then
        WriteTable ws, tableName, addr, Array(groupHeader, "CASOS", "CRITICOS"), Empty, 0, 3
        Exit Sub
    End If
    keys = SortedKeysByMetric(d, 0)
    n = WorksheetFunction.Min(maxRows, UBound(keys) - LBound(keys) + 1)
    ReDim body(1 To n, 1 To 3)
    For i = 1 To n
        a = d(keys(LBound(keys) + i - 1))
        body(i, 1) = keys(LBound(keys) + i - 1)
        body(i, 2) = a(0)
        body(i, 3) = a(1)
    Next i
    WriteTable ws, tableName, addr, Array(groupHeader, "CASOS", "CRITICOS"), body, n, 3
End Sub

Private Sub WriteSRCountTable(ByVal ws As Worksheet, ByVal d As Object, ByVal maxRows As Long, ByVal addr As String, ByVal tableName As String, ByVal groupHeader As String, ByVal alphaSort As Boolean)
    Dim keys As Variant, body() As Variant, a As Variant, n As Long, i As Long
    If d Is Nothing Or d.Count = 0 Then
        WriteTable ws, tableName, addr, Array(groupHeader, "CASOS", "CRITICOS"), Empty, 0, 3
        Exit Sub
    End If
    If alphaSort Then keys = SortedKeysAlpha(d) Else keys = SortedKeysByMetric(d, 0)
    n = WorksheetFunction.Min(maxRows, UBound(keys) - LBound(keys) + 1)
    ReDim body(1 To n, 1 To 3)
    For i = 1 To n
        a = d(keys(LBound(keys) + i - 1))
        body(i, 1) = keys(LBound(keys) + i - 1)
        body(i, 2) = a(0)
        body(i, 3) = a(1)
    Next i
    WriteTable ws, tableName, addr, Array(groupHeader, "CASOS", "CRITICOS"), body, n, 3
End Sub

Private Sub PaintSRGroupHeaders(ByVal ws As Worksheet)
    Dim ranges As Variant, labels As Variant, i As Long
    ranges = Array("A58:D58", "E58:I58", "J58:N58", "O58:V58")
    labels = Array("IDENTIFICACION", "SALIDA ANTERIOR", "SALIDA REPETIDA", "EVALUACION")
    ws.Range("A58:V59").UnMerge
    ws.Range("A58:V59").Clear
    For i = 0 To 3
        With ws.Range(ranges(i))
            .Merge
            .Value = labels(i)
            .HorizontalAlignment = xlCenter
            .VerticalAlignment = xlCenter
            .Interior.Color = RGB(180, 45, 28)
            .Font.Color = RGB(255, 255, 255)
            .Font.Bold = True
            .Font.Size = 10
            .Borders.LineStyle = xlContinuous
            .Borders.Color = RGB(255, 255, 255)
            .Borders.Weight = xlMedium
        End With
    Next i
    ws.Range("A59:D59").Merge: ws.Range("A59").Value = "Bus y componente"
    ws.Range("E59:I59").Merge: ws.Range("E59").Value = "Pieza que inicio el intervalo"
    ws.Range("J59:N59").Merge: ws.Range("J59").Value = "Nueva salida del mismo componente"
    ws.Range("O59:V59").Merge: ws.Range("O59").Value = "Intervalo, referencia y severidad"
    With ws.Range("A59:V59")
        .HorizontalAlignment = xlCenter
        .Font.Italic = True
        .Font.Size = 8
        .Font.Color = RGB(102, 112, 111)
        .Interior.Color = RGB(236, 242, 240)
    End With
End Sub

Private Sub PaintSRDetailDividers(ByVal ws As Worksheet, ByVal firstRow As Long, ByVal lastRow As Long)
    Dim col As Variant, divider As Range
    For Each col In Array(5, 10, 15)
        Set divider = ws.Range(ws.Cells(firstRow + 1, CLng(col)), ws.Cells(lastRow, CLng(col)))
        With divider.Borders(xlEdgeLeft)
            .LineStyle = xlContinuous
            .Color = RGB(180, 45, 28)
            .Weight = xlMedium
        End With
    Next col
End Sub

Private Sub WriteSRDetailRows(ByVal ws As Worksheet, ByVal src As ListObject, ByVal matches As Collection, ByVal maxRows As Long, ByVal addr As String, ByVal tableName As String)
    Dim headers As Variant, sourceNames As Variant, data As Variant, body() As Variant
    Dim n As Long, i As Long, c As Long, r As Long, idx As Long, lo As ListObject
    headers = Array("PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE", _
        "FECHA_ANTERIOR", "OT_ANTERIOR", "CODIGO_ANTERIOR", "CONDICION_ANTERIOR", "KM_ANTERIOR", _
        "FECHA_REPETIDA", "OT_REPETIDA", "CODIGO_REPETIDO", "CONDICION_REPETIDA", "KM_REPETIDA", _
        "DIAS_ENTRE", "KM_ENTRE", "VIDA_REFERENCIA", "PCT_VIDA_CONSUMIDA", "ALERTA", "TRANSICION", "FUENTE_VIDA", "OBSERVACION")
    sourceNames = headers
    n = WorksheetFunction.Min(maxRows, matches.Count)
    If n <= 0 Then
        WriteTable ws, tableName, addr, headers, Empty, 0, 22
        Exit Sub
    End If
    data = src.DataBodyRange.Value
    ReDim body(1 To n, 1 To 22)
    For i = 1 To n
        r = CLng(matches(i))
        For c = 1 To 22
            idx = ColumnIndex(src, CStr(sourceNames(c - 1)))
            body(i, c) = GetCell(data, r, idx)
        Next c
    Next i
    WriteTable ws, tableName, addr, headers, body, n, 22
    Set lo = ws.ListObjects(tableName)
    On Error Resume Next
    lo.ListColumns("KM_ANTERIOR").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_REPETIDA").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_ENTRE").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("VIDA_REFERENCIA").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("PCT_VIDA_CONSUMIDA").DataBodyRange.NumberFormat = "0.0%"
    lo.ListColumns("ALERTA").DataBodyRange.FormatConditions.Delete
    With lo.ListColumns("ALERTA").DataBodyRange.FormatConditions.Add(xlTextString, String:="Critico", TextOperator:=xlContains)
        .Interior.Color = RGB(248, 203, 203): .Font.Color = RGB(156, 0, 6): .Font.Bold = True
    End With
    With lo.ListColumns("ALERTA").DataBodyRange.FormatConditions.Add(xlTextString, String:="Alto", TextOperator:=xlContains)
        .Interior.Color = RGB(252, 228, 214): .Font.Color = RGB(180, 45, 28): .Font.Bold = True
    End With
    With lo.ListColumns("ALERTA").DataBodyRange.FormatConditions.Add(xlTextString, String:="Medio", TextOperator:=xlContains)
        .Interior.Color = RGB(255, 242, 204): .Font.Color = RGB(156, 101, 0): .Font.Bold = True
    End With
    On Error GoTo 0
End Sub

Private Sub WriteSRQuality(ByVal ws As Worksheet, ByVal addr As String, ByVal tableName As String, ByVal maxRows As Long)
    Dim src As ListObject, data As Variant, body() As Variant, headers As Variant
    Dim idxDate As Long, idxPad As Long, idxFam As Long, idxSis As Long, idxComp As Long
    Dim fIni As Double, fFin As Double, padron As String, familia As String, sistema As String, componente As String
    Dim d As Double, i As Long, n As Long, c As Long
    headers = Array("TIPO", "PADRON", "FAMILIA_BUS", "SISTEMA", "COMPONENTE", "FECHA_ANTERIOR", "OT_ANTERIOR", "FECHA_ACTUAL", "OT_ACTUAL", "DETALLE", "ACCION_SUGERIDA")
    Set src = FindBestTable(Array("tblSRCalidad"))
    If src Is Nothing Or src.DataBodyRange Is Nothing Then
        WriteTable ws, tableName, addr, headers, Empty, 0, 11
        Exit Sub
    End If
    data = src.DataBodyRange.Value
    idxDate = ColumnIndex(src, "FECHA_ACTUAL")
    idxPad = ColumnIndex(src, "PADRON")
    idxFam = ColumnIndex(src, "FAMILIA_BUS")
    idxSis = ColumnIndex(src, "SISTEMA")
    idxComp = ColumnIndex(src, "COMPONENTE")
    fIni = DateNumber(ws.Range("B3").Value): fFin = DateNumber(ws.Range("D3").Value)
    padron = CleanKey(ws.Range("F3").Value): familia = CleanKey(ws.Range("H3").Value)
    sistema = CleanKey(ws.Range("J3").Value): componente = CleanKey(ws.Range("L3").Value)
    ReDim body(1 To maxRows, 1 To 11)
    For i = 1 To UBound(data, 1)
        d = DateNumber(GetCell(data, i, idxDate))
        If fIni > 0 And d > 0 And d < fIni Then GoTo NextSRQuality
        If fFin > 0 And d > 0 And d > fFin Then GoTo NextSRQuality
        If Len(padron) > 0 And padron <> "TODOS" And CleanKey(GetCell(data, i, idxPad)) <> padron Then GoTo NextSRQuality
        If Len(familia) > 0 And familia <> "TODOS" And CleanKey(GetCell(data, i, idxFam)) <> familia Then GoTo NextSRQuality
        If Len(sistema) > 0 And sistema <> "TODOS" And CleanKey(GetCell(data, i, idxSis)) <> sistema Then GoTo NextSRQuality
        If Len(componente) > 0 And componente <> "TODOS" And CleanKey(GetCell(data, i, idxComp)) <> componente Then GoTo NextSRQuality
        n = n + 1
        For c = 1 To 11: body(n, c) = data(i, c): Next c
        If n >= maxRows Then Exit For
NextSRQuality:
    Next i
    If n = 0 Then WriteTable ws, tableName, addr, headers, Empty, 0, 11 Else WriteTable ws, tableName, addr, headers, body, n, 11
End Sub

Private Function CleanKey(ByVal v As Variant) As String
    CleanKey = UCase$(Trim$(CStr(v)))
End Function

Private Function CleanText(ByVal v As Variant) As String
    CleanText = Trim$(CStr(v))
End Function

Private Function DefaultText(ByVal v As Variant, ByVal fallback As String) As String
    DefaultText = CleanKey(v)
    If Len(DefaultText) = 0 Then DefaultText = fallback
End Function

Private Function NumVal(ByVal v As Variant) As Double
    If IsError(v) Or Len(Trim$(CStr(v))) = 0 Then
        NumVal = 0
    ElseIf IsNumeric(v) Then
        NumVal = CDbl(v)
    Else
        NumVal = val(Replace(CStr(v), ",", "."))
    End If
End Function

Private Function DateNumber(ByVal v As Variant) As Double
    On Error GoTo Nope
    If IsDate(v) Then
        DateNumber = CDbl(CDate(v))
    ElseIf IsNumeric(v) Then
        If CDbl(v) > 1000 Then DateNumber = CDbl(v)
    End If
    Exit Function
Nope:
    DateNumber = 0
End Function

Private Function DateText(ByVal d As Double) As String
    If d <= 0 Then DateText = "Sin fecha" Else DateText = Format$(CDate(d), "yyyy-mm-dd")
End Function

Private Function DaysSinceText(ByVal d As Double) As String
    If d <= 0 Then
        DaysSinceText = "Sin fecha"
    Else
        DaysSinceText = CStr(DateDiff("d", CDate(d), Date)) & " dias"
    End If
End Function

Private Function MoneyText(ByVal n As Double) As String
    If Abs(n) < 0.00001 Then MoneyText = "Sin costo ref." Else MoneyText = Format$(n, "#,##0.00")
End Function

Private Function KmSinceText(ByVal padron As String, ByVal kmSalida As Double) As String
    Dim lo As ListObject, idxP As Long, idxKm As Long, data As Variant, i As Long, kmActual As Double
    If Len(padron) = 0 Or kmSalida <= 0 Then
        KmSinceText = "No disponible"
        Exit Function
    End If
    Set lo = FindBestTable(Array("tblAnaDimPadrones", "tblOutFlota"))
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then
        KmSinceText = "No disponible"
        Exit Function
    End If
    idxP = ColumnIndex(lo, "PADRON")
    idxKm = FirstColumnIndex(lo, Array("KM_TOTAL", "KM_ACTUAL"))
    data = lo.DataBodyRange.Value
    For i = 1 To UBound(data, 1)
        If CleanKey(GetCell(data, i, idxP)) = padron Then
            kmActual = NumVal(GetCell(data, i, idxKm))
            If kmActual > 0 And kmSalida > 0 Then KmSinceText = Format$(kmActual - kmSalida, "#,##0") & " km" Else KmSinceText = "No disponible"
            Exit Function
        End If
    Next i
    KmSinceText = "No disponible"
End Function

Private Function GetCell(ByRef data As Variant, ByVal r As Long, ByVal c As Long) As Variant
    If c <= 0 Then GetCell = Empty Else GetCell = data(r, c)
End Function

Private Function PassFactRow(ByRef data As Variant, ByVal r As Long, ByVal idxFecha As Long, ByVal fIni As Double, ByVal fFin As Double, _
    ByVal idxPadron As Long, ByVal padron As String, ByVal idxFam As Long, ByVal fam As String, ByVal idxSis As Long, ByVal sistema As String, _
    ByVal idxComp As Long, ByVal comp As String) As Boolean
    Dim d As Double
    d = DateNumber(GetCell(data, r, idxFecha))
    If fIni > 0 And d > 0 And d < fIni Then Exit Function
    If fFin > 0 And d > 0 And d > fFin Then Exit Function
    If Len(padron) > 0 And padron <> "TODOS" And CleanKey(GetCell(data, r, idxPadron)) <> padron Then Exit Function
    If Len(fam) > 0 And fam <> "TODOS" And CleanKey(GetCell(data, r, idxFam)) <> fam Then Exit Function
    If Len(sistema) > 0 And sistema <> "TODOS" And CleanKey(GetCell(data, r, idxSis)) <> sistema Then Exit Function
    If idxComp > 0 And Len(comp) > 0 And comp <> "TODOS" And CleanKey(GetCell(data, r, idxComp)) <> comp Then Exit Function
    PassFactRow = True
End Function

Private Function PassCacheRow(ByRef data As Variant, ByVal r As Long, ByVal idxDia As Long, ByVal fIni As Double, ByVal fFin As Double, _
    ByVal idxPadron As Long, ByVal padron As String, ByVal idxFam As Long, ByVal fam As String, ByVal idxSis As Long, ByVal sistema As String, _
    ByVal idxComp As Long, ByVal comp As String, Optional ByVal idxCondition As Long = 0, Optional ByVal conditionFilter As String = "") As Boolean
    Dim d As Double
    d = DateNumber(GetCell(data, r, idxDia))
    If fIni > 0 And d > 0 And d < fIni Then Exit Function
    If fFin > 0 And d > 0 And d > fFin Then Exit Function
    If idxPadron > 0 And Len(padron) > 0 And padron <> "TODOS" And CleanKey(GetCell(data, r, idxPadron)) <> padron Then Exit Function
    If idxFam > 0 And Len(fam) > 0 And fam <> "TODOS" And CleanKey(GetCell(data, r, idxFam)) <> fam Then Exit Function
    If idxSis > 0 And Len(sistema) > 0 And sistema <> "TODOS" And CleanKey(GetCell(data, r, idxSis)) <> sistema Then Exit Function
    If idxComp > 0 And Len(comp) > 0 And comp <> "TODOS" And CleanKey(GetCell(data, r, idxComp)) <> comp Then Exit Function
    If idxCondition > 0 And Len(conditionFilter) > 0 And conditionFilter <> "TODOS" And CleanKey(GetCell(data, r, idxCondition)) <> conditionFilter Then Exit Function
    PassCacheRow = True
End Function

Private Sub AddMetricValue(ByVal d As Object, ByVal k As String, ByVal salidas As Double, ByVal qty As Double, ByVal cost As Double, ByVal lastDate As Double)
    Dim a As Variant
    If Len(k) = 0 Then k = "Sin dato"
    If d.Exists(k) Then
        a = d(k)
    Else
        ReDim a(0 To 3)
    End If
    a(0) = CDbl(a(0)) + salidas
    a(1) = CDbl(a(1)) + qty
    a(2) = CDbl(a(2)) + cost
    If lastDate > CDbl(a(3)) Then a(3) = lastDate
    d(k) = a
End Sub

Private Function DimensionKey(ByVal dimName As String) As String
    Select Case CleanKey(dimName)
        Case "SISTEMA": DimensionKey = "SISTEMA"
        Case "FAMILIA", "FAMILIA_BUS": DimensionKey = "FAMILIA"
        Case "PADRON": DimensionKey = "PADRON"
        Case "CODIGO ERP", "CODIGO_ERP", "CODIGO": DimensionKey = "CODIGO_ERP"
        Case Else: DimensionKey = "COMPONENTE"
    End Select
End Function

Private Function PeriodTypeKey(ByVal periodo As String) As String
    Select Case CleanKey(periodo)
        Case "DIARIO": PeriodTypeKey = "DIARIO"
        Case "SEMANAL": PeriodTypeKey = "SEMANAL"
        Case "ANUAL": PeriodTypeKey = "ANUAL"
        Case Else: PeriodTypeKey = "MENSUAL"
    End Select
End Function

Private Sub AddUnique(ByVal d As Object, ByVal k As String)
    If Len(k) > 0 And k <> "TODOS" Then If Not d.Exists(k) Then d.Add k, 1
End Sub

Private Sub UpdateMetric(ByVal d As Object, ByVal k As String, ByVal qty As Double, ByVal cost As Double, ByVal lastDate As Double)
    Dim a As Variant
    If Len(k) = 0 Then k = "Sin dato"
    If d.Exists(k) Then
        a = d(k)
    Else
        ReDim a(0 To 3)
    End If
    a(0) = CDbl(a(0)) + 1
    a(1) = CDbl(a(1)) + qty
    a(2) = CDbl(a(2)) + cost
    If lastDate > CDbl(a(3)) Then a(3) = lastDate
    d(k) = a
End Sub

Private Sub AddPadToGroup(ByVal groups As Object, ByVal groupKey As String, ByVal padron As String)
    Dim child As Object
    If Len(groupKey) = 0 Then groupKey = "Sin dato"
    If Not groups.Exists(groupKey) Then groups.Add groupKey, CreateObject("Scripting.Dictionary")
    Set child = groups(groupKey)
    If Len(padron) > 0 Then If Not child.Exists(padron) Then child.Add padron, 1
End Sub

Private Function PadCount(ByVal groups As Object, ByVal groupKey As String) As Long
    If groups.Exists(groupKey) Then PadCount = groups(groupKey).Count
End Function

Private Function PeriodKey(ByVal fecha As Variant, ByVal mes As Variant, ByVal periodo As String) As String
    Dim d As Double, dt As Date
    d = DateNumber(fecha)
    If d <= 0 Then
        If Len(Trim$(CStr(mes))) > 0 Then PeriodKey = CStr(mes)
        Exit Function
    End If
    dt = CDate(d)
    Select Case CleanKey(periodo)
        Case "DIARIO": PeriodKey = Format$(dt, "yyyy-mm-dd")
        Case "SEMANAL": PeriodKey = Format$(dt, "yyyy") & "-S" & Format$(DatePart("ww", dt, vbMonday, vbFirstFourDays), "00")
        Case "ANUAL": PeriodKey = Format$(dt, "yyyy")
        Case Else: PeriodKey = Format$(dt, "yyyy-mm")
    End Select
End Function

Private Function GroupValue(ByRef data As Variant, ByVal r As Long, ByVal lo As ListObject, ByVal dimName As String) As String
    Dim colName As String
    Select Case CleanKey(dimName)
        Case "SISTEMA": colName = "SISTEMA"
        Case "FAMILIA", "FAMILIA_BUS": colName = "FAMILIA_BUS"
        Case "PADRON": colName = "PADRON"
        Case "CODIGO ERP", "CODIGO_ERP", "CODIGO": colName = "CODIGO_PRODUCTO"
        Case Else: colName = "COMPONENTE"
    End Select
    GroupValue = CleanText(GetCell(data, r, ColumnIndex(lo, colName)))
    If Len(GroupValue) = 0 Then GroupValue = "Sin dato"
End Function

Private Function MetricIndex(ByVal metricName As String) As Long
    Select Case CleanKey(metricName)
        Case "CANTIDAD": MetricIndex = 1
        Case "COSTO": MetricIndex = 2
        Case "PADRONES", "PADRONES AFECTADOS", "NUMERO DE PADRONES": MetricIndex = 3
        Case Else: MetricIndex = 0
    End Select
End Function

Private Function MetricOutputName(ByVal metricName As String) As String
    Select Case CleanKey(metricName)
        Case "CANTIDAD": MetricOutputName = "CANTIDAD"
        Case "COSTO": MetricOutputName = "COSTO"
        Case "PADRONES", "PADRONES AFECTADOS", "NUMERO DE PADRONES": MetricOutputName = "PADRONES_AFECTADOS"
        Case Else: MetricOutputName = "SALIDAS"
    End Select
End Function

Private Function MetricValue(ByVal a As Variant, ByVal idx As Long, Optional ByVal padCnt As Long = 0) As Double
    If idx = 3 Then MetricValue = padCnt Else MetricValue = CDbl(a(idx))
End Function

Private Function TopNValue(ByVal v As Variant, ByVal fallback As Long) As Long
    If CleanKey(v) = "TODOS" Then
        TopNValue = 9999
    ElseIf IsNumeric(v) Then
        TopNValue = CLng(v)
    Else
        TopNValue = fallback
    End If
End Function

Private Function ChartKind(ByVal label As String, ByVal horizontalBars As Boolean) As XlChartType
    Select Case CleanKey(label)
        Case "LINEA", "LINEAS": ChartKind = xlLineMarkers
        Case "BARRAS": If horizontalBars Then ChartKind = xlBarClustered Else ChartKind = xlColumnClustered
        Case Else: ChartKind = xlColumnClustered
    End Select
End Function

Private Function FindBestTable(ByVal names As Variant) As ListObject
    Dim i As Long, ws As Worksheet
    For i = LBound(names) To UBound(names)
        For Each ws In ThisWorkbook.Worksheets
            On Error Resume Next
            Set FindBestTable = ws.ListObjects(CStr(names(i)))
            On Error GoTo 0
            If Not FindBestTable Is Nothing Then Exit Function
        Next ws
    Next i
End Function

Private Function ColumnIndex(ByVal lo As ListObject, ByVal colName As String) As Long
    On Error Resume Next
    ColumnIndex = lo.ListColumns(colName).Index
    On Error GoTo 0
End Function

Private Function FirstColumnIndex(ByVal lo As ListObject, ByVal names As Variant) As Long
    Dim i As Long
    For i = LBound(names) To UBound(names)
        FirstColumnIndex = ColumnIndex(lo, CStr(names(i)))
        If FirstColumnIndex > 0 Then Exit Function
    Next i
End Function

Private Function SortedKeysByMetric(ByVal d As Object, ByVal idx As Long, Optional ByVal padGroups As Object = Nothing) As Variant
    Dim keys As Variant, i As Long, j As Long, tmp As Variant, vi As Double, vj As Double
    keys = d.keys
    For i = LBound(keys) To UBound(keys) - 1
        For j = i + 1 To UBound(keys)
            If padGroups Is Nothing Then
                vi = MetricValue(d(keys(i)), idx)
                vj = MetricValue(d(keys(j)), idx)
            Else
                vi = MetricValue(d(keys(i)), idx, PadCount(padGroups, CStr(keys(i))))
                vj = MetricValue(d(keys(j)), idx, PadCount(padGroups, CStr(keys(j))))
            End If
            If vj > vi Then
                tmp = keys(i): keys(i) = keys(j): keys(j) = tmp
            End If
        Next j
    Next i
    SortedKeysByMetric = keys
End Function

Private Function SortedKeysAlpha(ByVal d As Object) As Variant
    Dim keys As Variant, i As Long, j As Long, tmp As Variant
    keys = d.keys
    For i = LBound(keys) To UBound(keys) - 1
        For j = i + 1 To UBound(keys)
            If CStr(keys(j)) < CStr(keys(i)) Then
                tmp = keys(i): keys(i) = keys(j): keys(j) = tmp
            End If
        Next j
    Next i
    SortedKeysAlpha = keys
End Function

Private Sub ClearDash(ByVal ws As Worksheet, ByVal tablePrefix As String, ByVal chartPrefix As String, ByVal clearAddress As String)
    Dim i As Long
    On Error Resume Next
    For i = ws.ListObjects.Count To 1 Step -1
        If Left$(ws.ListObjects(i).Name, Len(tablePrefix)) = tablePrefix Or Left$(ws.ListObjects(i).Name, 9) = "tblAGDash" Or Left$(ws.ListObjects(i).Name, 9) = "tblACDash" Then ws.ListObjects(i).Delete
    Next i
    For i = ws.ChartObjects.Count To 1 Step -1
        If Left$(ws.ChartObjects(i).Name, Len(chartPrefix)) = chartPrefix Or Left$(ws.ChartObjects(i).Name, 9) = "chtAGDash" Or Left$(ws.ChartObjects(i).Name, 9) = "chtACDash" Then ws.ChartObjects(i).Delete
    Next i
    ws.Range(clearAddress).Clear
    ws.Range(clearAddress).Interior.Color = C_BG
    ws.Range(clearAddress).FormatConditions.Delete
    On Error GoTo 0
End Sub

Private Function UiRange(ByVal ws As Worksheet, ByVal rangeName As String, ByVal fallbackAddress As String) As Range
    On Error Resume Next
    Set UiRange = ThisWorkbook.Names(rangeName).RefersToRange
    On Error GoTo 0
    If UiRange Is Nothing Then Set UiRange = ws.Range(fallbackAddress)
End Function

Private Sub ClearUiInput(ByVal ws As Worksheet, ByVal rangeName As String, ByVal fallbackAddress As String)
    Dim target As Range
    Set target = UiRange(ws, rangeName, fallbackAddress)
    If target.MergeCells Then
        target.MergeArea.ClearContents
    Else
        target.ClearContents
    End If
End Sub

Private Sub PaintAnalysisPanel(ByVal ws As Worksheet, ByVal addr As String)
    Dim rng As Range, edge As Variant
    Set rng = ws.Range(addr)
    rng.Interior.Color = RGB(255, 255, 255)
    For Each edge In Array(xlEdgeLeft, xlEdgeTop, xlEdgeBottom, xlEdgeRight)
        With rng.Borders(edge)
            .LineStyle = xlContinuous
            .Color = RGB(217, 222, 218)
            .Weight = xlThin
        End With
    Next edge
End Sub

Private Sub PrepareAnalysisGeneralDashboard(ByVal ws As Worksheet)
    Dim panel As Variant
    With ws.Range("A1:W150")
        .Interior.Color = C_BG
        .Font.Name = "Aptos"
        .Font.Color = RGB(35, 44, 43)
    End With
    With ws.Range("A1")
        .Font.Name = "Aptos Display"
        .Font.Size = 18
        .Font.Bold = True
        .Font.Color = RGB(180, 45, 28)
    End With
    For Each panel In Array("A16:W36", "A39:W59", "A62:W82", "A85:W106", "A108:W132")
        PaintAnalysisPanel ws, CStr(panel)
    Next panel
    On Error Resume Next
    ActiveWindow.DisplayGridlines = False
    ActiveWindow.FreezePanes = False
    ActiveWindow.SplitRow = 0
    ActiveWindow.SplitColumn = 0
    ActiveWindow.Zoom = 100
    On Error GoTo 0
End Sub

Private Sub PrepareAnalysisGeneralSection(ByVal ws As Worksheet, ByVal Target As String)
    Select Case Target
        Case "EVOLUCION": PaintAnalysisPanel ws, "A16:W36"
        Case "RANKING": PaintAnalysisPanel ws, "A39:W59"
        Case "PARETO": PaintAnalysisPanel ws, "A62:W82"
        Case "MATRIZ"
            PaintAnalysisPanel ws, "A85:W106"
            PaintAnalysisPanel ws, "A108:W132"
    End Select
End Sub

Private Sub PrepareAnalysisComponentDashboard(ByVal ws As Worksheet)
    Dim panel As Variant
    With ws.Range("A1:W190")
        .Interior.Color = C_BG
        .Font.Name = "Aptos"
    End With
    With ws.Range("A1")
        .Font.Name = "Aptos Display"
        .Font.Size = 18
        .Font.Bold = True
        .Font.Color = RGB(180, 45, 28)
    End With
    For Each panel In Array("A13:W34", "A36:W56", "A58:W85")
        PaintAnalysisPanel ws, CStr(panel)
    Next panel
    On Error Resume Next
    ActiveWindow.DisplayGridlines = False
    ActiveWindow.FreezePanes = False
    ActiveWindow.SplitRow = 0
    ActiveWindow.SplitColumn = 0
    ActiveWindow.Zoom = 100
    On Error GoTo 0
End Sub

Private Sub PrepareAnalysisComponentSection(ByVal ws As Worksheet, ByVal Target As String)
    Select Case Target
        Case "CONSUMO": PaintAnalysisPanel ws, "A13:W34"
        Case "RANKING": PaintAnalysisPanel ws, "A36:W56"
        Case "DESEMPENO": PaintAnalysisPanel ws, "A58:W85"
    End Select
End Sub

Private Sub AnalysisSectionTitle(ByVal ws As Worksheet, ByVal addr As String, ByVal titleText As String, Optional ByVal endColumn As String = "P")
    Dim titleRow As Long
    titleRow = ws.Range(addr).Row
    With ws.Range("A" & CStr(titleRow) & ":" & endColumn & CStr(titleRow))
        .Interior.Color = RGB(255, 255, 255)
        .Font.Name = "Aptos Display"
        .Font.Bold = True
        .Font.Size = 12
        .Font.Color = RGB(180, 45, 28)
    End With
    ws.Range(addr).Value = titleText
End Sub

Private Sub PaintAnalysisCard(ByVal ws As Worksheet, ByVal addr As String, ByVal labelText As String, ByVal valueText As Variant)
    Dim card As Range, labelRange As Range, valueRange As Range
    Set card = ws.Range(addr)
    card.UnMerge
    card.Clear
    Set labelRange = card.Rows(1).Resize(2, card.Columns.Count)
    Set valueRange = card.Rows(3).Resize(card.Rows.Count - 2, card.Columns.Count)
    labelRange.Merge
    valueRange.Merge
    card.Interior.Color = RGB(255, 255, 255)
    card.Borders.LineStyle = xlNone
    With card.Borders(xlEdgeTop)
        .LineStyle = xlContinuous
        .Color = RGB(215, 118, 44)
        .Weight = xlMedium
    End With
    With card.Borders(xlEdgeLeft): .LineStyle = xlContinuous: .Color = RGB(217, 222, 218): End With
    With card.Borders(xlEdgeRight): .LineStyle = xlContinuous: .Color = RGB(217, 222, 218): End With
    With card.Borders(xlEdgeBottom): .LineStyle = xlContinuous: .Color = RGB(217, 222, 218): End With
    labelRange.Value = labelText
    labelRange.Font.Name = "Aptos"
    labelRange.Font.Color = RGB(102, 112, 111)
    labelRange.Font.Size = 8.5
    labelRange.HorizontalAlignment = xlCenter
    labelRange.VerticalAlignment = xlCenter
    valueRange.Value = valueText
    valueRange.Font.Name = "Aptos Display"
    valueRange.Font.Bold = True
    valueRange.Font.Size = 13
    valueRange.Font.Color = RGB(35, 44, 43)
    valueRange.HorizontalAlignment = xlCenter
    valueRange.VerticalAlignment = xlCenter
End Sub

Private Sub PaintAnalysisGeneralKpis(ByVal ws As Worksheet, ByVal labels As Variant, ByVal vals As Variant)
    Dim ranges As Variant, i As Long
    ranges = Array("A7:C10", "F7:H10", "K7:M10", "P7:R10", "U7:W10", "A11:E14", "G11:K14", "M11:Q14", "S11:W14")
    For i = LBound(ranges) To UBound(ranges)
        PaintAnalysisCard ws, CStr(ranges(i)), CStr(labels(i)), vals(i)
    Next i
End Sub

Private Sub PaintAnalysisComponentKpis(ByVal ws As Worksheet, ByVal labels As Variant, ByVal vals As Variant)
    PaintAnalysisCardsAtRanges ws, Array("A8:B10", "D8:E10", "G8:H10", "J8:K10", "M8:N10", "P8:Q10", "S8:T10", "V8:W10"), labels, vals
End Sub

Private Sub PaintAnalysisCardsAtRanges(ByVal ws As Worksheet, ByVal ranges As Variant, ByVal labels As Variant, ByVal vals As Variant)
    Dim i As Long
    For i = LBound(ranges) To UBound(ranges)
        PaintAnalysisCard ws, CStr(ranges(i)), CStr(labels(i)), vals(i)
    Next i
End Sub

Private Sub PaintAnalysisMiniCards(ByVal ws As Worksheet, ByVal addr As String, ByVal labels As Variant, ByVal vals As Variant)
    Dim base As Range, count As Long, width As Long, i As Long, startCol As Long
    Dim card As Range
    Set base = ws.Range(addr)
    count = UBound(labels) - LBound(labels) + 1
    width = 4
    For i = LBound(labels) To UBound(labels)
        startCol = base.Column + ((i - LBound(labels)) * width)
        Set card = ws.Range(ws.Cells(base.Row, startCol), ws.Cells(base.Row + 2, startCol + width - 1))
        PaintAnalysisCard ws, card.Address, CStr(labels(i)), vals(i)
    Next i
End Sub

Private Sub PaintAnalysisToolbarStats(ByVal ws As Worksheet, ByVal addr As String, ByVal labels As Variant, ByVal vals As Variant)
    Dim base As Range, i As Long, startCol As Long, card As Range, labelRange As Range, valueRange As Range
    Set base = ws.Range(addr)
    For i = LBound(labels) To UBound(labels)
        startCol = base.Column + ((i - LBound(labels)) * 2)
        Set card = ws.Range(ws.Cells(base.Row, startCol), ws.Cells(base.Row + 1, startCol + 1))
        card.UnMerge
        card.Clear
        Set labelRange = card.Rows(1)
        Set valueRange = card.Rows(2)
        labelRange.Merge
        valueRange.Merge
        card.Interior.Color = RGB(255, 255, 255)
        card.Borders.LineStyle = xlContinuous
        card.Borders.Color = RGB(217, 222, 218)
        labelRange.Value = labels(i)
        labelRange.Font.Size = 7.5
        labelRange.Font.Color = RGB(102, 112, 111)
        valueRange.Value = vals(i)
        valueRange.Font.Bold = True
        valueRange.Font.Size = 9
        card.HorizontalAlignment = xlCenter
        card.VerticalAlignment = xlCenter
    Next i
End Sub

Private Sub SectionTitle(ByVal ws As Worksheet, ByVal addr As String, ByVal titleText As String)
    With ws.Range(addr)
        .Value = titleText
        .Font.Bold = True
        .Font.Size = 12
        .Font.Color = RGB(180, 45, 28)
        .Interior.Color = C_BG
    End With
End Sub

Private Sub PaintMessage(ByVal ws As Worksheet, ByVal addr As String, ByVal titleText As String, ByVal bodyText As String)
    With ws.Range(addr).Resize(5, 8)
        .Interior.Color = RGB(255, 255, 255)
        .Borders.Color = RGB(198, 208, 207)
        .Borders.LineStyle = xlContinuous
    End With
    ws.Range(addr).Value = titleText
    ws.Range(addr).Font.Bold = True
    ws.Range(addr).Font.Size = 14
    ws.Range(addr).Font.Color = RGB(180, 45, 28)
    ws.Range(addr).Offset(2, 0).Value = bodyText
    ws.Range(addr).Offset(2, 0).Font.Color = RGB(102, 112, 111)
End Sub

Private Sub ShowTimeDetail(ByVal sourceSheetName As String, ByVal componentMode As Boolean)
    Dim srcWs As Worksheet, dstWs As Worksheet, lo As ListObject, data As Variant
    Dim fam As String, sistema As String, padron As String, selectedOption As String, comp As String, conditionFilter As String, fIni As Double, fFin As Double
    Dim periodo As String, metricName As String, chartTypeName As String
    Dim idxDia As Long, idxPadron As Long, idxFam As Long, idxComp As Long, idxSis As Long, idxCond As Long, idxSalidas As Long, idxCant As Long, idxCosto As Long, idxUlt As Long
    Dim d As Object, i As Long, k As String, titleText As String
    On Error GoTo Fail
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set srcWs = ThisWorkbook.Worksheets(sourceSheetName)
    Set lo = FindBestTable(Array("tblCacheAGKpiDia"))
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Err.Raise 5, , "Falta tblCacheAGKpiDia"

    If componentMode Then
        selectedOption = CleanText(UiRange(srcWs, "uiACComponente", "A5").Value)
        ResolveACComponentOption selectedOption, comp, conditionFilter
        comp = CleanKey(comp)
        conditionFilter = CleanKey(conditionFilter)
        conditionFilter = CleanKey(UiRange(srcWs, "uiACCondicion", "E5").Value)
        If conditionFilter = "TODOS" Then conditionFilter = vbNullString
        padron = CleanKey(UiRange(srcWs, "uiACPadron", "I5").Value)
        fam = CleanKey(UiRange(srcWs, "uiACFamilia", "M5").Value)
        sistema = vbNullString
        fIni = DateNumber(UiRange(srcWs, "uiACFechaInicio", "Q5").Value)
        fFin = DateNumber(UiRange(srcWs, "uiACFechaFin", "U5").Value)
        periodo = DefaultText(UiRange(srcWs, "uiACPeriodo", "B15").Value, "MENSUAL")
        metricName = DefaultText(UiRange(srcWs, "uiACMetricaConsumo", "D15").Value, "SALIDAS")
        chartTypeName = DefaultText(UiRange(srcWs, "uiACGrafico", "F15").Value, "COLUMNAS")
        titleText = "Consumo completo - " & selectedOption
    Else
        fam = CleanKey(UiRange(srcWs, "uiAGFamilia", "K5").Value)
        sistema = CleanKey(UiRange(srcWs, "uiAGSistema", "P5").Value)
        padron = CleanKey(UiRange(srcWs, "uiAGPadron", "U5").Value)
        fIni = DateNumber(UiRange(srcWs, "uiAGFechaInicio", "A5").Value)
        fFin = DateNumber(UiRange(srcWs, "uiAGFechaFin", "F5").Value)
        periodo = DefaultText(UiRange(srcWs, "uiAGPeriodo", "B18").Value, "MENSUAL")
        metricName = DefaultText(UiRange(srcWs, "uiAGMetricaEvolucion", "D18").Value, "SALIDAS")
        chartTypeName = DefaultText(UiRange(srcWs, "uiAGGrafico", "F18").Value, "COLUMNAS")
        titleText = "Evolucion completa"
    End If

    If componentMode And Len(comp) = 0 Then
        MsgBox "Selecciona un componente antes de abrir el detalle completo.", vbInformation, "Allin V5"
        GoTo Done
    End If

    idxDia = ColumnIndex(lo, "DIA")
    idxPadron = ColumnIndex(lo, "PADRON")
    idxFam = ColumnIndex(lo, "FAMILIA_BUS")
    idxComp = ColumnIndex(lo, "COMPONENTE")
    idxSis = ColumnIndex(lo, "SISTEMA")
    idxCond = ColumnIndex(lo, "CONDICION")
    idxSalidas = ColumnIndex(lo, "SALIDAS")
    idxCant = ColumnIndex(lo, "CANTIDAD")
    idxCosto = ColumnIndex(lo, "COSTO")
    idxUlt = ColumnIndex(lo, "ULTIMA_SALIDA")
    data = lo.DataBodyRange.Value
    Set d = CreateObject("Scripting.Dictionary")
    For i = 1 To UBound(data, 1)
        If PassCacheRow(data, i, idxDia, fIni, fFin, idxPadron, padron, idxFam, fam, idxSis, sistema, IIf(componentMode, idxComp, 0), comp, IIf(componentMode, idxCond, 0), conditionFilter) Then
            k = PeriodKey(GetCell(data, i, idxDia), "", periodo)
            AddMetricValue d, k, NumVal(GetCell(data, i, idxSalidas)), NumVal(GetCell(data, i, idxCant)), NumVal(GetCell(data, i, idxCosto)), DateNumber(GetCell(data, i, idxUlt))
        End If
    Next i

    Set dstWs = GetOrCreateDetailSheet()
    gDetalleReturnSheet = sourceSheetName
    PrepareDetailSheet dstWs, titleText, sourceSheetName, periodo, metricName, d.Count
    PaintMiniCards dstWs, "A5", Array("Periodos", "Mostrados", "Fuente"), Array(d.Count, d.Count, sourceSheetName)
    WriteEvolution dstWs, d, metricName, "A9", "tblV5DetalleAnalisis", 9999
    AddChartFromTable dstWs, "chtV5DetalleAnalisis", "tblV5DetalleAnalisis", "PERIODO", MetricOutputName(metricName), "G9", titleText & " por " & LCase$(periodo), ChartKind(chartTypeName, False), 820, 380
    dstWs.Activate
Done:
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    MsgBox "No se pudo abrir el detalle completo." & vbCrLf & Err.Description, vbExclamation, "Allin V5"
End Sub

Private Sub ShowCurrentTableDetail(ByVal sourceSheetName As String, ByVal tableName As String, ByVal titleText As String, ByVal labelColumn As String, ByVal valueColumn As String, ByVal tableAddress As String, ByVal chartAddress As String)
    Dim srcWs As Worksheet, dstWs As Worksheet, lo As ListObject
    Dim headers() As Variant, body() As Variant
    Dim rows As Long, cols As Long, r As Long, c As Long
    On Error GoTo Fail
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set srcWs = ThisWorkbook.Worksheets(sourceSheetName)
    On Error Resume Next
    Set lo = srcWs.ListObjects(tableName)
    On Error GoTo Fail
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then
        MsgBox "Primero actualiza esta seccion para abrir el analisis completo.", vbInformation, "Allin V5"
        GoTo Done
    End If

    rows = lo.DataBodyRange.rows.Count
    cols = lo.ListColumns.Count
    ReDim headers(0 To cols - 1)
    ReDim body(1 To rows, 1 To cols)
    For c = 1 To cols
        headers(c - 1) = lo.HeaderRowRange.Cells(1, c).Value
    Next c
    For r = 1 To rows
        For c = 1 To cols
            body(r, c) = lo.DataBodyRange.Cells(r, c).Value
        Next c
    Next r

    Set dstWs = GetOrCreateDetailSheet()
    gDetalleReturnSheet = sourceSheetName
    PrepareDetailSheet dstWs, titleText, sourceSheetName, "SECCION", valueColumn, rows
    PaintMiniCards dstWs, "A5", Array("Filas", "Columnas", "Fuente"), Array(rows, cols, sourceSheetName)
    WriteTable dstWs, "tblV5DetalleAnalisis", tableAddress, headers, body, rows, cols
    If Len(labelColumn) > 0 And Len(valueColumn) > 0 And Len(chartAddress) > 0 Then
        AddChartFromTable dstWs, "chtV5DetalleAnalisis", "tblV5DetalleAnalisis", labelColumn, valueColumn, chartAddress, titleText, xlBarClustered, 820, 380
    End If
    dstWs.Activate
Done:
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    MsgBox "No se pudo abrir el analisis completo." & vbCrLf & Err.Description, vbExclamation, "Allin V5"
End Sub

Private Function GetOrCreateDetailSheet() As Worksheet
    On Error Resume Next
    Set GetOrCreateDetailSheet = ThisWorkbook.Worksheets("Detalle Analisis")
    On Error GoTo 0
    If GetOrCreateDetailSheet Is Nothing Then
        Set GetOrCreateDetailSheet = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count))
        GetOrCreateDetailSheet.Name = "Detalle Analisis"
    End If
    GetOrCreateDetailSheet.Visible = xlSheetVisible
End Function

Private Sub PrepareDetailSheet(ByVal ws As Worksheet, ByVal titleText As String, ByVal returnSheet As String, ByVal periodo As String, ByVal metricName As String, ByVal totalRows As Long)
    Dim i As Long, shp As Shape
    On Error Resume Next
    For i = ws.ListObjects.Count To 1 Step -1
        ws.ListObjects(i).Delete
    Next i
    For i = ws.ChartObjects.Count To 1 Step -1
        ws.ChartObjects(i).Delete
    Next i
    For Each shp In ws.Shapes
        If Left$(shp.Name, 12) = "btnV5Detalle" Then shp.Delete
    Next shp
    On Error GoTo 0
    ws.Cells.UnMerge
    ws.Cells.Clear
    ws.Cells.Interior.Color = C_BG
    ws.ScrollArea = ""
    For i = 1 To 18
        ws.Columns(i).ColumnWidth = 12
    Next i
    ws.Columns(1).ColumnWidth = 14
    ws.Columns(7).ColumnWidth = 14
    ws.Range("A1").Value = titleText
    ws.Range("A1").Font.Size = 18
    ws.Range("A1").Font.Bold = True
    ws.Range("A1").Font.Color = RGB(180, 45, 28)
    ws.Range("A2").Value = "Periodo: " & periodo & " | Metrica: " & metricName & " | Filas: " & totalRows
    ws.Range("A2").Font.Color = RGB(102, 112, 111)
    Set shp = ws.Shapes.AddShape(5, ws.Range("A3").Left, ws.Range("A3").Top, 100, 24)
    shp.Name = "btnV5DetalleVolver"
    shp.TextFrame2.TextRange.Text = "Volver"
    shp.TextFrame2.TextRange.Font.Size = 9
    shp.TextFrame2.TextRange.Font.Bold = True
    shp.TextFrame2.TextRange.Font.Fill.ForeColor.RGB = RGB(255, 255, 255)
    shp.Fill.ForeColor.RGB = RGB(215, 118, 44)
    shp.Line.ForeColor.RGB = RGB(180, 45, 28)
    shp.OnAction = "AllinDetalle_Volver"
    shp.Placement = 3
End Sub

Private Sub PaintCards(ByVal ws As Worksheet, ByVal labels As Variant, ByVal vals As Variant, ByVal cardsPerRow As Long, ByVal rowCount As Long)
    Dim i As Long, c As Long, r As Long, w As Long, endCol As Long
    Dim cardRange As Range, labelRange As Range, valueRange As Range
    w = Int(16 / cardsPerRow)
    ws.Range("A6:R11").UnMerge
    ws.Range("A6:R11").Clear
    ws.Range("A6:R11").Interior.Color = C_BG
    For i = LBound(labels) To UBound(labels)
        c = 1 + (i Mod cardsPerRow) * w
        r = 6 + Int(i / cardsPerRow) * 2
        endCol = c + w - 2
        Set cardRange = ws.Range(ws.Cells(r, c), ws.Cells(r + 1, endCol))
        Set labelRange = ws.Range(ws.Cells(r, c), ws.Cells(r, endCol))
        Set valueRange = ws.Range(ws.Cells(r + 1, c), ws.Cells(r + 1, endCol))
        labelRange.Merge
        valueRange.Merge
        With cardRange
            .Interior.Color = RGB(255, 255, 255)
            .Borders.LineStyle = xlNone
            .Borders(xlEdgeLeft).LineStyle = xlContinuous
            .Borders(xlEdgeLeft).Color = RGB(217, 222, 218)
            .Borders(xlEdgeRight).LineStyle = xlContinuous
            .Borders(xlEdgeRight).Color = RGB(217, 222, 218)
            .Borders(xlEdgeBottom).LineStyle = xlContinuous
            .Borders(xlEdgeBottom).Color = RGB(217, 222, 218)
            .Borders(xlEdgeTop).LineStyle = xlContinuous
            .Borders(xlEdgeTop).Color = RGB(215, 118, 44)
            .Borders(xlEdgeTop).Weight = xlMedium
        End With
        labelRange.Value = labels(i)
        labelRange.Font.Color = RGB(102, 112, 111)
        labelRange.Font.Size = 9
        labelRange.HorizontalAlignment = xlLeft
        labelRange.VerticalAlignment = xlCenter
        valueRange.Value = vals(i)
        valueRange.Font.Bold = True
        valueRange.Font.Size = 13
        valueRange.Font.Color = RGB(35, 44, 43)
        valueRange.HorizontalAlignment = xlCenter
        valueRange.VerticalAlignment = xlCenter
    Next i
End Sub

Private Sub PaintMiniCards(ByVal ws As Worksheet, ByVal addr As String, ByVal labels As Variant, ByVal vals As Variant)
    Dim i As Long, c As Long, base As Range
    Dim cardRange As Range, labelRange As Range, valueRange As Range
    Set base = ws.Range(addr)
    ws.Range(addr).Resize(2, 11).UnMerge
    ws.Range(addr).Resize(2, 11).Clear
    ws.Range(addr).Resize(2, 11).Interior.Color = C_BG
    For i = LBound(labels) To UBound(labels)
        c = i * 4
        Set cardRange = base.Offset(0, c).Resize(2, 2)
        Set labelRange = base.Offset(0, c).Resize(1, 2)
        Set valueRange = base.Offset(1, c).Resize(1, 2)
        labelRange.Merge
        valueRange.Merge
        With cardRange
            .Interior.Color = RGB(255, 255, 255)
            .Borders.LineStyle = xlNone
            .Borders(xlEdgeLeft).LineStyle = xlContinuous
            .Borders(xlEdgeLeft).Color = RGB(217, 222, 218)
            .Borders(xlEdgeRight).LineStyle = xlContinuous
            .Borders(xlEdgeRight).Color = RGB(217, 222, 218)
            .Borders(xlEdgeBottom).LineStyle = xlContinuous
            .Borders(xlEdgeBottom).Color = RGB(217, 222, 218)
            .Borders(xlEdgeTop).LineStyle = xlContinuous
            .Borders(xlEdgeTop).Color = RGB(215, 118, 44)
            .Borders(xlEdgeTop).Weight = xlMedium
        End With
        labelRange.Value = labels(i)
        labelRange.Font.Color = RGB(102, 112, 111)
        labelRange.Font.Size = 8
        labelRange.HorizontalAlignment = xlLeft
        valueRange.Value = vals(i)
        valueRange.Font.Bold = True
        valueRange.Font.Size = 10
        valueRange.HorizontalAlignment = xlCenter
    Next i
End Sub

Private Function TopKeyByMetric(ByVal d As Object, ByVal metricIdx As Long, Optional ByVal padGroups As Object = Nothing) As String
    Dim k As Variant, bestKey As String, bestVal As Double, val As Double
    If d Is Nothing Or d.Count = 0 Then
        TopKeyByMetric = "Sin datos"
        Exit Function
    End If
    bestVal = -1
    For Each k In d.keys
        If metricIdx = 3 And Not padGroups Is Nothing Then
            val = PadCount(padGroups, CStr(k))
        Else
            val = MetricValue(d(k), metricIdx)
        End If
        If val > bestVal Then
            bestVal = val
            bestKey = CStr(k)
        End If
    Next k
    If Len(bestKey) = 0 Then bestKey = "Sin datos"
    TopKeyByMetric = bestKey
End Function

Private Function TotalMetric(ByVal d As Object, ByVal metricIdx As Long) As Double
    Dim k As Variant
    If d Is Nothing Then Exit Function
    For Each k In d.keys
        TotalMetric = TotalMetric + MetricValue(d(k), metricIdx)
    Next k
End Function

Private Function TopMetricValue(ByVal d As Object, ByVal metricIdx As Long) As Double
    Dim k As Variant, val As Double
    If d Is Nothing Then Exit Function
    For Each k In d.keys
        val = MetricValue(d(k), metricIdx)
        If val > TopMetricValue Then TopMetricValue = val
    Next k
End Function

Private Sub ClearGeneralSection(ByVal ws As Worksheet, ByVal Target As String)
    Select Case Target
        Case "EVOLUCION"
            ClearNamedSection ws, "tblV5AGEvolucion", "chtV5AGEvolucion", "A20:W36"
        Case "RANKING"
            ClearNamedSection ws, "tblV5AGRanking", "chtV5AGRanking", "A43:W59"
        Case "PARETO"
            ClearNamedSection ws, "tblV5AGPareto", "chtV5AGPareto", "A66:W82"
        Case "MATRIZ"
            ws.Range("A90:W150").Clear
            ws.Range("A90:W150").Interior.Color = C_BG
    End Select
End Sub

Private Sub ClearGeneralOutputs(ByVal ws As Worksheet)
    DeleteObjectsByPrefix ws, "tblV5AG", "chtV5AG"
    ClearOutputRange ws, "A7:W14"
    ClearOutputRange ws, "A20:W36"
    ClearOutputRange ws, "A43:W59"
    ClearOutputRange ws, "A66:W82"
    ClearOutputRange ws, "A90:W150"
End Sub

Private Sub ClearComponentSection(ByVal ws As Worksheet, ByVal Target As String)
    Select Case Target
        Case "CONSUMO"
            ClearNamedSection ws, "tblV5ACConsumo", "chtV5ACConsumo", "A17:W34"
        Case "RANKING"
            ClearNamedSection ws, "tblV5ACRanking", "chtV5ACRanking", "A40:W56"
        Case "DESEMPENO"
            ClearNamedSection ws, "tblV5ACDesempeno", "chtV5ACDesempeno", "A61:W85"
        Case "DETALLE"
            On Error Resume Next
            ws.ListObjects("tblV5ACDetalle").Delete
            ws.ListObjects("tblV5ACAlertas").Delete
            On Error GoTo 0
            ClearOutputRange ws, "A88:W190"
    End Select
End Sub

Private Sub ClearComponentOutputs(ByVal ws As Worksheet)
    DeleteObjectsByPrefix ws, "tblV5AC", "chtV5AC"
    ClearOutputRange ws, "A8:W10"
    ClearOutputRange ws, "A17:W34"
    ClearOutputRange ws, "A40:W56"
    ClearOutputRange ws, "A61:W85"
    ClearOutputRange ws, "A88:W190"
    ws.Range("X64:AC100").ClearContents
End Sub

Private Sub ClearNamedSection(ByVal ws As Worksheet, ByVal tableName As String, ByVal chartName As String, ByVal clearAddress As String)
    On Error Resume Next
    If Len(tableName) > 0 Then ws.ListObjects(tableName).Delete
    If Len(chartName) > 0 Then ws.ChartObjects(chartName).Delete
    ws.Range(clearAddress).UnMerge
    ws.Range(clearAddress).Clear
    ws.Range(clearAddress).Interior.Color = C_BG
    On Error GoTo 0
End Sub

Private Sub DeleteObjectsByPrefix(ByVal ws As Worksheet, ByVal tablePrefix As String, ByVal chartPrefix As String)
    Dim i As Long
    On Error Resume Next
    For i = ws.ListObjects.Count To 1 Step -1
        If Left$(ws.ListObjects(i).Name, Len(tablePrefix)) = tablePrefix Then ws.ListObjects(i).Delete
    Next i
    For i = ws.ChartObjects.Count To 1 Step -1
        If Left$(ws.ChartObjects(i).Name, Len(chartPrefix)) = chartPrefix Then ws.ChartObjects(i).Delete
    Next i
    On Error GoTo 0
End Sub

Private Sub ClearOutputRange(ByVal ws As Worksheet, ByVal addr As String)
    ws.Range(addr).UnMerge
    ws.Range(addr).Clear
    ws.Range(addr).Interior.Color = C_BG
End Sub

Private Sub WriteEvolution(ByVal ws As Worksheet, ByVal d As Object, ByVal metricName As String, ByVal addr As String, ByVal tableName As String, ByVal maxRows As Long)
    Dim keys As Variant, n As Long, i As Long, a As Variant, body() As Variant
    If d.Count = 0 Then
        WriteTable ws, tableName, addr, Array("PERIODO", "SALIDAS", "CANTIDAD", "COSTO"), Empty, 0, 4
        Exit Sub
    End If
    keys = SortedKeysAlpha(d)
    n = WorksheetFunction.Min(maxRows, UBound(keys) - LBound(keys) + 1)
    ReDim body(1 To n, 1 To 4)
    For i = 1 To n
        a = d(keys(LBound(keys) + i - 1))
        body(i, 1) = keys(LBound(keys) + i - 1)
        body(i, 2) = a(0)
        body(i, 3) = a(1)
        body(i, 4) = a(2)
    Next i
    WriteTable ws, tableName, addr, Array("PERIODO", "SALIDAS", "CANTIDAD", "COSTO"), body, n, 4
End Sub

Private Sub WriteRanking(ByVal ws As Worksheet, ByVal d As Object, ByVal padGroups As Object, ByVal metricName As String, ByVal dimName As String, ByVal maxRows As Long, ByVal addr As String, ByVal tableName As String)
    Dim keys As Variant, n As Long, i As Long, a As Variant, body() As Variant, idx As Long, padCnt As Long
    If d.Count = 0 Then
        WriteTable ws, tableName, addr, Array("DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"), Empty, 0, 7
        Exit Sub
    End If
    idx = MetricIndex(metricName)
    keys = SortedKeysByMetric(d, idx, padGroups)
    n = WorksheetFunction.Min(maxRows, UBound(keys) - LBound(keys) + 1)
    ReDim body(1 To n, 1 To 7)
    For i = 1 To n
        a = d(keys(LBound(keys) + i - 1))
        padCnt = PadCount(padGroups, CStr(keys(LBound(keys) + i - 1)))
        body(i, 1) = dimName
        body(i, 2) = keys(LBound(keys) + i - 1)
        body(i, 3) = a(0)
        body(i, 4) = a(1)
        body(i, 5) = a(2)
        body(i, 6) = padCnt
        body(i, 7) = DateText(a(3))
    Next i
    WriteTable ws, tableName, addr, Array("DIMENSION", "GRUPO", "SALIDAS", "CANTIDAD", "COSTO", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"), body, n, 7
End Sub

Private Sub WritePareto(ByVal ws As Worksheet, ByVal d As Object, ByVal metricName As String, ByVal maxRows As Long, ByVal addr As String, ByVal tableName As String)
    Dim keys As Variant, n As Long, i As Long, a As Variant, body() As Variant, idx As Long, total As Double, running As Double
    Dim parts As Variant, val As Double
    If d.Count = 0 Then
        WriteTable ws, tableName, addr, Array("COMPONENTE", "SISTEMA", "METRICA", "PCT_TOTAL", "PCT_ACUMULADO", "SALIDAS", "CANTIDAD", "COSTO"), Empty, 0, 8
        Exit Sub
    End If
    idx = MetricIndex(metricName)
    keys = SortedKeysByMetric(d, idx)
    For i = LBound(keys) To UBound(keys)
        total = total + MetricValue(d(keys(i)), idx)
    Next i
    n = WorksheetFunction.Min(maxRows, UBound(keys) - LBound(keys) + 1)
    ReDim body(1 To n, 1 To 8)
    For i = 1 To n
        a = d(keys(LBound(keys) + i - 1))
        parts = Split(CStr(keys(LBound(keys) + i - 1)), "|")
        val = MetricValue(a, idx)
        running = running + val
        body(i, 1) = parts(0)
        If UBound(parts) >= 1 Then body(i, 2) = parts(1)
        body(i, 3) = val
        If total > 0 Then
            body(i, 4) = val / total
            body(i, 5) = running / total
        End If
        body(i, 6) = a(0)
        body(i, 7) = a(1)
        body(i, 8) = a(2)
    Next i
    WriteTable ws, tableName, addr, Array("COMPONENTE", "SISTEMA", "METRICA", "PCT_TOTAL", "PCT_ACUMULADO", "SALIDAS", "CANTIDAD", "COSTO"), body, n, 8
    On Error Resume Next
    ws.ListObjects(tableName).ListColumns("PCT_TOTAL").DataBodyRange.NumberFormat = "0.0%"
    ws.ListObjects(tableName).ListColumns("PCT_ACUMULADO").DataBodyRange.NumberFormat = "0.0%"
    On Error GoTo 0
End Sub

Private Function WriteMatrixHeatmap(ByVal ws As Worksheet, ByVal d As Object, ByVal padGroups As Object, ByVal metricName As String, ByVal normalizacion As String, ByVal addr As String) As Long
    Dim fams As Object, sist As Object, key As Variant, parts As Variant, fKeys As Variant, sKeys As Variant
    Dim r As Long, c As Long, maxF As Long, maxS As Long, a As Variant, val As Double, rng As Range
    Set fams = CreateObject("Scripting.Dictionary")
    Set sist = CreateObject("Scripting.Dictionary")
    For Each key In d.keys
        parts = Split(CStr(key), "|")
        If UBound(parts) >= 1 Then
            If Len(parts(0)) > 0 And Not fams.Exists(parts(0)) Then fams.Add parts(0), 1
            If Len(parts(1)) > 0 And Not sist.Exists(parts(1)) Then sist.Add parts(1), 1
        End If
    Next key
    If fams.Count = 0 Or sist.Count = 0 Then
        ws.Range(addr).Value = "Sin datos para matriz"
        WriteMatrixHeatmap = ws.Range(addr).Row
        Exit Function
    End If
    fKeys = fams.keys
    sKeys = sist.keys
    maxF = WorksheetFunction.Min(14, fams.Count)
    maxS = WorksheetFunction.Min(12, sist.Count)
    ws.Range(addr).Value = "Familia / Sistema"
    For c = 1 To maxS
        ws.Range(addr).Offset(0, c).Value = sKeys(c - 1)
    Next c
    For r = 1 To maxF
        ws.Range(addr).Offset(r, 0).Value = fKeys(r - 1)
        For c = 1 To maxS
            key = fKeys(r - 1) & "|" & sKeys(c - 1)
            If d.Exists(key) Then
                a = d(key)
                val = MetricValue(a, MetricIndex(metricName))
                Select Case CleanKey(normalizacion)
                    Case "POR PADRON"
                        val = SafeDiv(val, PadCount(padGroups, CStr(key)))
                    Case "POR 10000 KM", "POR 10,000 KM"
                        val = SafeDiv(val, KmTotalForGroup(padGroups, CStr(key))) * 10000#
                End Select
                ws.Range(addr).Offset(r, c).Value = val
            Else
                ws.Range(addr).Offset(r, c).Value = 0
            End If
        Next c
    Next r
    Set rng = ws.Range(addr).Resize(maxF + 1, maxS + 1)
    rng.Borders.Color = RGB(217, 222, 218)
    rng.Borders.LineStyle = xlContinuous
    rng.rows(1).Interior.Color = RGB(197, 84, 39)
    rng.rows(1).Font.Color = RGB(255, 255, 255)
    rng.rows(1).Font.Bold = True
    rng.Columns(1).Font.Bold = True
    With rng.Offset(1, 1).Resize(maxF, maxS)
        .FormatConditions.Delete
        .FormatConditions.AddColorScale ColorScaleType:=3
        .FormatConditions(1).ColorScaleCriteria(1).FormatColor.Color = RGB(248, 249, 245)
        .FormatConditions(1).ColorScaleCriteria(2).FormatColor.Color = RGB(224, 156, 117)
        .FormatConditions(1).ColorScaleCriteria(3).FormatColor.Color = RGB(180, 45, 28)
    End With
    WriteMatrixHeatmap = ws.Range(addr).Row + maxF
End Function

Private Sub WriteMatrixIndexVsSystemAverage(ByVal ws As Worksheet, ByVal d As Object, ByVal padGroups As Object, ByVal addr As String)
    Dim fams As Object, sist As Object, sysVals As Object, sysPads As Object
    Dim key As Variant, parts As Variant, fKeys As Variant, sKeys As Variant
    Dim fam As String, sis As String, child As Object, p As Variant
    Dim r As Long, c As Long, maxF As Long, maxS As Long, idx As Long
    Dim famVal As Double, famKm As Double, famRate As Double, sysRate As Double, val As Double, rng As Range
    Set fams = CreateObject("Scripting.Dictionary")
    Set sist = CreateObject("Scripting.Dictionary")
    Set sysVals = CreateObject("Scripting.Dictionary")
    Set sysPads = CreateObject("Scripting.Dictionary")
    idx = MetricIndex("SALIDAS")
    For Each key In d.keys
        parts = Split(CStr(key), "|")
        If UBound(parts) >= 1 Then
            fam = CStr(parts(0))
            sis = CStr(parts(1))
            If Len(fam) > 0 And Not fams.Exists(fam) Then fams.Add fam, 1
            If Len(sis) > 0 And Not sist.Exists(sis) Then sist.Add sis, 1
            If Not sysVals.Exists(sis) Then sysVals.Add sis, 0#
            sysVals(sis) = CDbl(sysVals(sis)) + MetricValue(d(key), idx)
            If Not sysPads.Exists(sis) Then sysPads.Add sis, CreateObject("Scripting.Dictionary")
            If padGroups.Exists(CStr(key)) Then
                Set child = padGroups(CStr(key))
                For Each p In child.keys
                    If Not sysPads(sis).Exists(CStr(p)) Then sysPads(sis).Add CStr(p), 1
                Next p
            End If
        End If
    Next key
    If fams.Count = 0 Or sist.Count = 0 Then
        ws.Range(addr).Value = "Sin datos normalizados"
        Exit Sub
    End If
    fKeys = fams.keys
    sKeys = sist.keys
    maxF = WorksheetFunction.Min(14, fams.Count)
    maxS = WorksheetFunction.Min(12, sist.Count)
    ws.Range(addr).Value = "Familia / Sistema"
    For c = 1 To maxS
        ws.Range(addr).Offset(0, c).Value = sKeys(c - 1)
    Next c
    For r = 1 To maxF
        ws.Range(addr).Offset(r, 0).Value = fKeys(r - 1)
        For c = 1 To maxS
            key = fKeys(r - 1) & "|" & sKeys(c - 1)
            If d.Exists(key) Then
                famVal = MetricValue(d(key), idx)
                famKm = KmTotalForGroup(padGroups, CStr(key))
                famRate = SafeDiv(famVal, famKm) * 10000#
                sysRate = SafeDiv(CDbl(sysVals(sKeys(c - 1))), KmTotalForPadDict(sysPads(sKeys(c - 1)))) * 10000#
                val = SafeDiv(famRate, sysRate)
                ws.Range(addr).Offset(r, c).Value = val
            Else
                ws.Range(addr).Offset(r, c).Value = 0
            End If
        Next c
    Next r
    Set rng = ws.Range(addr).Resize(maxF + 1, maxS + 1)
    rng.Borders.Color = RGB(217, 222, 218)
    rng.Borders.LineStyle = xlContinuous
    rng.rows(1).Interior.Color = RGB(197, 84, 39)
    rng.rows(1).Font.Color = RGB(255, 255, 255)
    rng.rows(1).Font.Bold = True
    rng.Columns(1).Font.Bold = True
    With rng.Offset(1, 1).Resize(maxF, maxS)
        .NumberFormat = "0.00"
        .FormatConditions.Delete
        .FormatConditions.AddColorScale ColorScaleType:=3
        .FormatConditions(1).ColorScaleCriteria(1).FormatColor.Color = RGB(248, 249, 245)
        .FormatConditions(1).ColorScaleCriteria(2).FormatColor.Color = RGB(224, 156, 117)
        .FormatConditions(1).ColorScaleCriteria(3).FormatColor.Color = RGB(180, 45, 28)
    End With
End Sub

Private Function KmTotalForPadDict(ByVal child As Object) As Double
    Dim k As Variant
    If child Is Nothing Then Exit Function
    For Each k In child.keys
        KmTotalForPadDict = KmTotalForPadDict + KmForPadron(CStr(k))
    Next k
End Function

Private Function KmTotalForGroup(ByVal groups As Object, ByVal groupKey As String) As Double
    Dim child As Object, k As Variant
    If Not groups.Exists(groupKey) Then Exit Function
    Set child = groups(groupKey)
    For Each k In child.keys
        KmTotalForGroup = KmTotalForGroup + KmForPadron(CStr(k))
    Next k
End Function

Private Function KmForPadron(ByVal padron As String) As Double
    Static cache As Object
    Dim lo As ListObject, data As Variant, idxP As Long, idxKm As Long, i As Long, p As String
    If cache Is Nothing Then
        Set cache = CreateObject("Scripting.Dictionary")
        Set lo = FindBestTable(Array("tblAnaDimPadrones", "tblOutFlota"))
        If Not lo Is Nothing And Not lo.DataBodyRange Is Nothing Then
            idxP = ColumnIndex(lo, "PADRON")
            idxKm = FirstColumnIndex(lo, Array("KM_TOTAL", "KM_ACTUAL"))
            data = lo.DataBodyRange.Value
            For i = 1 To UBound(data, 1)
                p = CleanKey(GetCell(data, i, idxP))
                If Len(p) > 0 And Not cache.Exists(p) Then cache.Add p, NumVal(GetCell(data, i, idxKm))
            Next i
        End If
    End If
    If cache.Exists(CleanKey(padron)) Then KmForPadron = cache(CleanKey(padron))
End Function


Private Function SafeDiv(ByVal n As Double, ByVal d As Double) As Double
    If d = 0 Then SafeDiv = 0 Else SafeDiv = n / d
End Function

Private Sub WriteDetail(ByVal ws As Worksheet, ByVal rows As Collection, ByVal addr As String, ByVal tableName As String)
    Dim body() As Variant, i As Long, j As Long, row As Variant
    If rows.Count = 0 Then
        WriteTable ws, tableName, addr, Array("FECHA", "OT", "PADRON", "FAMILIA_BUS", "CODIGO", "CONDICION", "DESCRIPCION", "CANTIDAD", "COMPONENTE", "SISTEMA", "COSTO", "KM_SALIDA"), Empty, 0, 12
        Exit Sub
    End If
    ReDim body(1 To rows.Count, 1 To 12)
    For i = 1 To rows.Count
        row = rows(i)
        For j = 0 To 11
            body(i, j + 1) = row(j)
        Next j
    Next i
    WriteTable ws, tableName, addr, Array("FECHA", "OT", "PADRON", "FAMILIA_BUS", "CODIGO", "CONDICION", "DESCRIPCION", "CANTIDAD", "COMPONENTE", "SISTEMA", "COSTO", "KM_SALIDA"), body, rows.Count, 12
End Sub

Private Sub WriteAlerts(ByVal ws As Worksheet, ByVal comp As String, ByVal conditionFilter As String, ByVal sistema As String, ByVal addr As String, ByVal tableName As String)
    Dim lo As ListObject, data As Variant, body() As Variant, i As Long, n As Long, maxRows As Long
    Dim idxComp As Long, idxSis As Long, idxCond As Long, idxAlert As Long, idxDetail As Long, idxTotal As Long, idxPads As Long, idxLast As Long
    Set lo = FindBestTable(Array("tblAnaAlertas", "tblACAlertas"))
    maxRows = 12
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then
        WriteTable ws, tableName, addr, Array("COMPONENTE", "SISTEMA", "ALERTA", "DETALLE", "TOTAL_SALIDAS", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"), Empty, 0, 7
        Exit Sub
    End If
    data = lo.DataBodyRange.Value
    idxComp = ColumnIndex(lo, "COMPONENTE")
    idxSis = ColumnIndex(lo, "SISTEMA")
    idxCond = ColumnIndex(lo, "CONDICION")
    idxAlert = ColumnIndex(lo, "ALERTA")
    idxDetail = ColumnIndex(lo, "DETALLE")
    idxTotal = ColumnIndex(lo, "TOTAL_SALIDAS")
    idxPads = ColumnIndex(lo, "PADRONES_AFECTADOS")
    idxLast = ColumnIndex(lo, "ULTIMA_SALIDA")
    ReDim body(1 To maxRows, 1 To 7)
    For i = 1 To UBound(data, 1)
        If Len(comp) > 0 And comp <> "TODOS" And CleanKey(GetCell(data, i, idxComp)) <> comp Then GoTo NextI
        If Len(sistema) > 0 And sistema <> "TODOS" And CleanKey(GetCell(data, i, idxSis)) <> sistema Then GoTo NextI
        If idxCond > 0 Then
            If Len(conditionFilter) = 0 Then
                If CleanKey(GetCell(data, i, idxCond)) <> "TODOS" Then GoTo NextI
            ElseIf CleanKey(GetCell(data, i, idxCond)) <> conditionFilter Then
                GoTo NextI
            End If
        End If
        n = n + 1
        body(n, 1) = GetCell(data, i, idxComp)
        body(n, 2) = GetCell(data, i, idxSis)
        body(n, 3) = GetCell(data, i, idxAlert)
        body(n, 4) = GetCell(data, i, idxDetail)
        body(n, 5) = GetCell(data, i, idxTotal)
        body(n, 6) = GetCell(data, i, idxPads)
        body(n, 7) = GetCell(data, i, idxLast)
        If n >= maxRows Then Exit For
NextI:
    Next i
    If n = 0 Then
        WriteTable ws, tableName, addr, Array("COMPONENTE", "SISTEMA", "ALERTA", "DETALLE", "TOTAL_SALIDAS", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"), Empty, 0, 7
    Else
        WriteTable ws, tableName, addr, Array("COMPONENTE", "SISTEMA", "ALERTA", "DETALLE", "TOTAL_SALIDAS", "PADRONES_AFECTADOS", "ULTIMA_SALIDA"), body, n, 7
    End If
End Sub

Private Sub WriteACPerformance(ByVal ws As Worksheet, ByVal comp As String, ByVal conditionFilter As String, ByVal fam As String, ByVal sistema As String, ByVal selectedOption As String)
    Dim lo As ListObject, data As Variant, body() As Variant, chartData() As Variant
    Dim idxComp As Long, idxSis As Long, idxCond As Long, idxFam As Long
    Dim idxPlanMin As Long, idxPlanMax As Long, idxMasterMin As Long, idxMasterMax As Long
    Dim idxHistFam As Long, idxHistFleet As Long, idxRefMin As Long, idxRefMax As Long, idxSource As Long
    Dim i As Long, n As Long, maxRows As Long, planMin As Double, planMax As Double
    Dim masterMin As Double, masterMax As Double, histFamilyMin As Double, histFamilyMax As Double
    Dim fleetMin As Double, fleetMax As Double, refMin As Double, refMax As Double
    Dim v As Double, rowFamily As String, rowCondition As String

    AnalysisSectionTitle ws, "A58", "Desempeno historico", "W"
    Set lo = FindBestTable(Array("tblCacheACDesempeno"))
    maxRows = 16
    ws.Range("X64:AC100").ClearContents
    On Error Resume Next
    ws.ChartObjects("chtV5ACDesempeno").Delete
    On Error GoTo 0
    If lo Is Nothing Then
        PaintAnalysisCardsAtRanges ws, Array("A61:E63", "G61:K63", "M61:Q63", "S61:W63"), Array("Plan por familia", "Maestro", "Historico familias", "Historico flota"), Array("Sin datos", "Sin datos", "Sin datos", "Sin datos")
        WriteTable ws, "tblV5ACDesempeno", "A67", Array("FAMILIA", "CONDICION", "PLAN_FAMILIAR", "FRECUENCIA_MAESTRO", "HISTORICO_FAMILIA", "HISTORICO_FLOTA", "REFERENCIA", "FUENTE_REFERENCIA"), Empty, 0, 8
        Exit Sub
    End If
    If lo.DataBodyRange Is Nothing Then
        PaintAnalysisCardsAtRanges ws, Array("A61:E63", "G61:K63", "M61:Q63", "S61:W63"), Array("Plan por familia", "Maestro", "Historico familias", "Historico flota"), Array("Sin datos", "Sin datos", "Sin datos", "Sin datos")
        WriteTable ws, "tblV5ACDesempeno", "A67", Array("FAMILIA", "CONDICION", "PLAN_FAMILIAR", "FRECUENCIA_MAESTRO", "HISTORICO_FAMILIA", "HISTORICO_FLOTA", "REFERENCIA", "FUENTE_REFERENCIA"), Empty, 0, 8
        Exit Sub
    End If

    data = lo.DataBodyRange.Value
    idxComp = ColumnIndex(lo, "COMPONENTE")
    idxSis = ColumnIndex(lo, "SISTEMA")
    idxCond = ColumnIndex(lo, "CONDICION")
    idxFam = ColumnIndex(lo, "FAMILIA_BUS")
    idxPlanMin = ColumnIndex(lo, "PLAN_MIN_KM")
    idxPlanMax = ColumnIndex(lo, "PLAN_MAX_KM")
    idxMasterMin = ColumnIndex(lo, "MAESTRO_MIN_KM")
    idxMasterMax = ColumnIndex(lo, "MAESTRO_MAX_KM")
    idxHistFam = ColumnIndex(lo, "VIDA_HIST_FAMILIA_KM")
    idxHistFleet = ColumnIndex(lo, "VIDA_HIST_FLOTA_KM")
    idxRefMin = ColumnIndex(lo, "REFERENCIA_MIN_KM")
    idxRefMax = ColumnIndex(lo, "REFERENCIA_MAX_KM")
    idxSource = ColumnIndex(lo, "FUENTE_REFERENCIA")

    ReDim body(1 To maxRows, 1 To 8)
    ReDim chartData(1 To maxRows + 1, 1 To 6)
    chartData(1, 1) = "FAMILIA"
    chartData(1, 2) = "PLAN"
    chartData(1, 3) = "MAESTRO"
    chartData(1, 4) = "HIST. FAMILIA"
    chartData(1, 5) = "HIST. FLOTA"
    chartData(1, 6) = "REFERENCIA"

    For i = 1 To UBound(data, 1)
        If CleanKey(GetCell(data, i, idxComp)) <> comp Then GoTo NextPerformance
        If Len(sistema) > 0 And sistema <> "TODOS" And CleanKey(GetCell(data, i, idxSis)) <> sistema Then GoTo NextPerformance
        If Len(conditionFilter) > 0 And CleanKey(GetCell(data, i, idxCond)) <> conditionFilter Then GoTo NextPerformance
        If Len(fam) > 0 And fam <> "TODOS" And CleanKey(GetCell(data, i, idxFam)) <> fam Then GoTo NextPerformance
        If n >= maxRows Then Exit For

        n = n + 1
        rowFamily = CleanText(GetCell(data, i, idxFam))
        rowCondition = CleanText(GetCell(data, i, idxCond))
        body(n, 1) = rowFamily
        body(n, 2) = rowCondition
        body(n, 3) = ACFrequencyText(NumVal(GetCell(data, i, idxPlanMin)), NumVal(GetCell(data, i, idxPlanMax)))
        body(n, 4) = ACFrequencyText(NumVal(GetCell(data, i, idxMasterMin)), NumVal(GetCell(data, i, idxMasterMax)))
        body(n, 5) = ACFrequencyText(NumVal(GetCell(data, i, idxHistFam)), NumVal(GetCell(data, i, idxHistFam)))
        body(n, 6) = ACFrequencyText(NumVal(GetCell(data, i, idxHistFleet)), NumVal(GetCell(data, i, idxHistFleet)))
        body(n, 7) = ACFrequencyText(NumVal(GetCell(data, i, idxRefMin)), NumVal(GetCell(data, i, idxRefMax)))
        body(n, 8) = GetCell(data, i, idxSource)

        chartData(n + 1, 1) = rowFamily & IIf(Len(conditionFilter) = 0, " - " & rowCondition, "")
        chartData(n + 1, 2) = ACMidpoint(NumVal(GetCell(data, i, idxPlanMin)), NumVal(GetCell(data, i, idxPlanMax)))
        chartData(n + 1, 3) = ACMidpoint(NumVal(GetCell(data, i, idxMasterMin)), NumVal(GetCell(data, i, idxMasterMax)))
        chartData(n + 1, 4) = NumVal(GetCell(data, i, idxHistFam))
        chartData(n + 1, 5) = NumVal(GetCell(data, i, idxHistFleet))
        chartData(n + 1, 6) = ACMidpoint(NumVal(GetCell(data, i, idxRefMin)), NumVal(GetCell(data, i, idxRefMax)))

        UpdateMinMax planMin, planMax, NumVal(GetCell(data, i, idxPlanMin)), NumVal(GetCell(data, i, idxPlanMax))
        UpdateMinMax masterMin, masterMax, NumVal(GetCell(data, i, idxMasterMin)), NumVal(GetCell(data, i, idxMasterMax))
        UpdateMinMax histFamilyMin, histFamilyMax, NumVal(GetCell(data, i, idxHistFam)), NumVal(GetCell(data, i, idxHistFam))
        UpdateMinMax fleetMin, fleetMax, NumVal(GetCell(data, i, idxHistFleet)), NumVal(GetCell(data, i, idxHistFleet))
        UpdateMinMax refMin, refMax, NumVal(GetCell(data, i, idxRefMin)), NumVal(GetCell(data, i, idxRefMax))
NextPerformance:
    Next i

    PaintAnalysisCardsAtRanges ws, Array("A61:E63", "G61:K63", "M61:Q63", "S61:W63"), Array("Plan por familia", "Maestro", "Historico familias", "Historico flota"), _
        Array(ACFrequencyText(planMin, planMax), ACFrequencyText(masterMin, masterMax), ACFrequencyText(histFamilyMin, histFamilyMax), ACFrequencyText(fleetMin, fleetMax))
    If n = 0 Then
        WriteTable ws, "tblV5ACDesempeno", "A67", Array("FAMILIA", "CONDICION", "PLAN_FAMILIAR", "FRECUENCIA_MAESTRO", "HISTORICO_FAMILIA", "HISTORICO_FLOTA", "REFERENCIA", "FUENTE_REFERENCIA"), Empty, 0, 8
    Else
        WriteTable ws, "tblV5ACDesempeno", "A67", Array("FAMILIA", "CONDICION", "PLAN_FAMILIAR", "FRECUENCIA_MAESTRO", "HISTORICO_FAMILIA", "HISTORICO_FLOTA", "REFERENCIA", "FUENTE_REFERENCIA"), body, n, 8
        ws.Range("X64:AC" & CStr(64 + n)).ClearContents
        ws.Range("X64").Resize(n + 1, 6).Value = chartData
        AddACPerformanceChart ws, n
    End If
End Sub

Private Sub UpdateMinMax(ByRef currentMin As Double, ByRef currentMax As Double, ByVal valueMin As Double, ByVal valueMax As Double)
    If valueMin <= 0 And valueMax <= 0 Then Exit Sub
    If valueMin <= 0 Then valueMin = valueMax
    If valueMax <= 0 Then valueMax = valueMin
    If currentMin = 0 Or valueMin < currentMin Then currentMin = valueMin
    If valueMax > currentMax Then currentMax = valueMax
End Sub

Private Function ACMidpoint(ByVal minValue As Double, ByVal maxValue As Double) As Double
    If minValue <= 0 Then minValue = maxValue
    If maxValue <= 0 Then maxValue = minValue
    If minValue <= 0 Then Exit Function
    ACMidpoint = (minValue + maxValue) / 2
End Function

Private Function ACFrequencyText(ByVal minValue As Double, ByVal maxValue As Double) As String
    If minValue <= 0 Then minValue = maxValue
    If maxValue <= 0 Then maxValue = minValue
    If minValue <= 0 Then
        ACFrequencyText = "Sin datos"
    ElseIf Abs(maxValue - minValue) < 0.5 Then
        ACFrequencyText = Format$(minValue, "#,##0") & " km"
    Else
        ACFrequencyText = Format$(minValue, "#,##0") & " - " & Format$(maxValue, "#,##0") & " km"
    End If
End Function

Private Sub AddACPerformanceChart(ByVal ws As Worksheet, ByVal rows As Long)
    Dim co As ChartObject, sourceRange As Range
    On Error Resume Next
    ws.ChartObjects("chtV5ACDesempeno").Delete
    On Error GoTo 0
    If rows <= 0 Then Exit Sub
    Set sourceRange = ws.Range("X64:AC" & CStr(64 + rows))
    Set co = ws.ChartObjects.Add(ws.Range("O67").Left, ws.Range("O67").Top, ws.Range("O67:W81").Width, ws.Range("O67:W81").Height)
    co.Name = "chtV5ACDesempeno"
    co.Chart.SetSourceData Source:=sourceRange
    co.Chart.chartType = xlBarClustered
    co.Chart.PlotVisibleOnly = False
    FormatChart co, "Frecuencias y vida historica por familia"
End Sub

Private Sub WriteTable(ByVal ws As Worksheet, ByVal tableName As String, ByVal addr As String, ByVal headers As Variant, ByVal body As Variant, ByVal rows As Long, ByVal cols As Long)
    Dim out() As Variant, r As Long, c As Long, dst As Range, lo As ListObject
    If rows <= 0 Then
        rows = 1
        ReDim out(1 To 2, 1 To cols)
        For c = 1 To cols: out(1, c) = headers(c - 1): Next c
        out(2, 1) = "Sin datos"
    Else
        ReDim out(1 To rows + 1, 1 To cols)
        For c = 1 To cols: out(1, c) = headers(c - 1): Next c
        For r = 1 To rows
            For c = 1 To cols
                out(r + 1, c) = body(r, c)
            Next c
        Next r
    End If
    On Error Resume Next
    ws.ListObjects(tableName).Delete
    On Error GoTo 0
    Set dst = ws.Range(addr).Resize(rows + 1, cols)
    dst.Value = out
    Set lo = ws.ListObjects.Add(xlSrcRange, dst, , xlYes)
    lo.Name = tableName
    StyleTable lo
End Sub

Private Sub StyleTable(ByVal lo As ListObject)
    lo.TableStyle = ""
    lo.ShowAutoFilterDropDown = True
    lo.HeaderRowRange.Interior.Color = RGB(197, 84, 39)
    lo.HeaderRowRange.Font.Color = RGB(255, 255, 255)
    lo.HeaderRowRange.Font.Bold = True
    lo.HeaderRowRange.Font.Size = 9
    lo.Range.Borders.Color = RGB(217, 222, 218)
    lo.Range.Borders.LineStyle = xlContinuous
    If Not lo.DataBodyRange Is Nothing Then
        lo.DataBodyRange.Font.Size = 8
        lo.DataBodyRange.Interior.Color = RGB(255, 255, 255)
    End If
End Sub

Private Sub AddChartFromTable(ByVal ws As Worksheet, ByVal chartName As String, ByVal tableName As String, ByVal labelColumn As String, ByVal valueColumn As String, ByVal anchorAddress As String, ByVal titleText As String, ByVal chartType As XlChartType, ByVal w As Double, ByVal h As Double)
    Dim co As ChartObject, lo As ListObject, xRng As Range, yRng As Range
    On Error Resume Next
    ws.ChartObjects(chartName).Delete
    On Error GoTo 0
    On Error Resume Next
    Set lo = ws.ListObjects(tableName)
    Set xRng = lo.ListColumns(labelColumn).DataBodyRange
    Set yRng = lo.ListColumns(valueColumn).DataBodyRange
    On Error GoTo 0
    If lo Is Nothing Or xRng Is Nothing Or yRng Is Nothing Then Exit Sub
    Set co = ws.ChartObjects.Add(ws.Range(anchorAddress).Left, ws.Range(anchorAddress).Top, w, h)
    co.Name = chartName
    co.Chart.chartType = chartType
    co.Chart.SeriesCollection.NewSeries
    With co.Chart.SeriesCollection(1)
        .Name = valueColumn
        .XValues = xRng
        .Values = yRng
    End With
    co.Chart.PlotVisibleOnly = False
    FormatChart co, titleText
End Sub

Private Sub AddParetoChart(ByVal ws As Worksheet, ByVal chartName As String, ByVal tableName As String, ByVal targetAddress As String, ByVal titleText As String)
    Dim co As ChartObject, lo As ListObject, targetRange As Range
    On Error Resume Next
    ws.ChartObjects(chartName).Delete
    On Error GoTo 0
    Set lo = ws.ListObjects(tableName)
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Sub
    Set targetRange = ws.Range(targetAddress)
    Set co = ws.ChartObjects.Add(targetRange.Left, targetRange.Top, targetRange.Width, targetRange.Height)
    co.Name = chartName
    co.Chart.chartType = xlColumnClustered
    co.Chart.SeriesCollection.NewSeries
    With co.Chart.SeriesCollection(1)
        .Name = "METRICA"
        .XValues = lo.ListColumns("COMPONENTE").DataBodyRange
        .Values = lo.ListColumns("METRICA").DataBodyRange
    End With
    co.Chart.SeriesCollection.NewSeries
    With co.Chart.SeriesCollection(2)
        .Name = "PCT_ACUMULADO"
        .XValues = lo.ListColumns("COMPONENTE").DataBodyRange
        .Values = lo.ListColumns("PCT_ACUMULADO").DataBodyRange
        .chartType = xlLineMarkers
        .AxisGroup = xlSecondary
    End With
    FormatChart co, titleText
End Sub

Private Sub FormatChart(ByVal co As ChartObject, ByVal titleText As String)
    With co.Chart
        .HasTitle = True
        .ChartTitle.Text = titleText
        .HasLegend = False
        .ChartArea.Format.Line.ForeColor.RGB = RGB(176, 187, 187)
        .ChartArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
        On Error Resume Next
        .SeriesCollection(1).Format.Fill.ForeColor.RGB = RGB(215, 118, 44)
        .SeriesCollection(1).Format.Line.ForeColor.RGB = RGB(180, 45, 28)
        .Axes(xlCategory).TickLabels.Font.Size = 8
        .Axes(xlValue).TickLabels.Font.Size = 8
        .Axes(xlValue).MajorGridlines.Format.Line.ForeColor.RGB = RGB(198, 208, 207)
        On Error GoTo 0
    End With
End Sub


Public Sub AllinFicha_ActualizarPadron()
    Dim ws As Worksheet, srcWs As Worksheet, src As ListObject
    Dim padron As String, systemFilter As String, stateFilter As String
    Dim stage As String, errNumber As Long, errText As String
    Dim data As Variant, headers As Variant
    Dim cPadron As Long, cComp As Long, cSis As Long, cFreq As Long, cFecha As Long, cOT As Long, cCod As Long, cCond As Long
    Dim cKmUlt As Long, cKmDesde As Long, cVidaHist As Long, cFuenteHist As Long, cIntervalosHist As Long
    Dim cVidaRef As Long, cKmRest As Long, cDiasEst As Long, cFechaEst As Long, cEstado As Long
    Dim dict As Object, order As Collection, key As Variant
    Dim i As Long, rowOut As Long, outRow As Variant, tableName As String
    Dim distBody(1 To 6, 1 To 2) As Variant, rankBody() As Variant
    Dim rankNames() As String, rankVals() As Double, rankN As Long, topN As Long
    Dim st As String, detailMatch As Boolean
    Dim vencidos As Long, proximos As Long, vigentes As Long, sinRegistro As Long, sinReferencia As Long, inoperativos As Long
    Dim loIndex As Long
    On Error GoTo Fail
    stage = "inicio"
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Set ws = ThisWorkbook.Worksheets("Ficha Preventivo")
    Set srcWs = ThisWorkbook.Worksheets("Seguimiento Vencimiento")
    Set src = srcWs.ListObjects("tblOutSeguimiento")
    stage = "lectura de filtros"
    padron = CleanText(ws.Range("B4").Value)
    systemFilter = DefaultText(ws.Range("B36").Value, "TODOS")
    stateFilter = DefaultText(ws.Range("F36").Value, "TODOS")
    If Len(padron) = 0 Then GoTo Done

    stage = "resumen superior"
    UpdateFichaPreventivoTop ws, padron
    stage = "limpieza de tablas"
    For loIndex = ws.ListObjects.Count To 1 Step -1
        tableName = ws.ListObjects(loIndex).Name
        If Left$(tableName, 11) = "tblFichaSis" Or tableName = "tblFichaComponentes" Or tableName = "tblFichaOverhaul" Or tableName = "tblFichaOverhaulVista" Then
            stage = "eliminando " & tableName
            ws.ListObjects(loIndex).Delete
        End If
    Next loIndex
    stage = "limpieza del detalle"
    ws.Range("A39:R600").UnMerge
    ws.Range("A39:R600").Clear

    stage = "lectura de seguimiento"
    headers = src.HeaderRowRange.Value
    cPadron = HeaderIndex(headers, "PADRON")
    cComp = HeaderIndex(headers, "COMPONENTE")
    cSis = HeaderIndex(headers, "SISTEMA")
    cFreq = HeaderIndex(headers, "FRECUENCIA_KM")
    cFecha = HeaderIndex(headers, "FECHA_ULTIMO_CAMBIO")
    cOT = HeaderIndex(headers, "OT_ULTIMO_CAMBIO")
    cCod = HeaderIndex(headers, "CODIGO_ULTIMO_CAMBIO")
    cCond = HeaderIndex(headers, "CONDICION_INSTALADA")
    cKmUlt = HeaderIndex(headers, "KM_ULTIMO_CAMBIO")
    cKmDesde = HeaderIndex(headers, "KM_DESDE_CAMBIO")
    cVidaHist = HeaderIndex(headers, "VIDA_HISTORICA_SELECCIONADA_KM")
    cFuenteHist = HeaderIndex(headers, "FUENTE_HISTORICA")
    cIntervalosHist = HeaderIndex(headers, "INTERVALOS_HISTORICOS")
    cVidaRef = HeaderIndex(headers, "VIDA_REFERENCIA_KM")
    cKmRest = HeaderIndex(headers, "KM_RESTANTE")
    cDiasEst = HeaderIndex(headers, "DIAS_ESTIMADOS")
    cFechaEst = HeaderIndex(headers, "FECHA_ESTIMADA_POR_KM")
    cEstado = HeaderIndex(headers, "ESTADO")
    If src.DataBodyRange Is Nothing Then GoTo Done
    data = src.DataBodyRange.Value

    Set dict = CreateObject("Scripting.Dictionary")
    Set order = New Collection
    stage = "clasificacion de componentes"
    For i = 1 To UBound(data, 1)
        If CleanText(data(i, cPadron)) = padron Then
            st = CleanKey(data(i, cEstado))
            Select Case st
                Case "VENCIDO": vencidos = vencidos + 1
                Case "PROXIMO", "PRÃ“XIMO": proximos = proximos + 1
                Case "VIGENTE": vigentes = vigentes + 1
                Case "SIN REGISTRO": sinRegistro = sinRegistro + 1
                Case "SIN REFERENCIA", "SIN FRECUENCIA": sinReferencia = sinReferencia + 1
                Case "INOPERATIVO": inoperativos = inoperativos + 1
            End Select
            If (st = "VENCIDO" Or st = "PROXIMO" Or st = "PRÃ“XIMO") And IsNumeric(data(i, cKmRest)) Then
                rankN = rankN + 1
                If rankN = 1 Then
                    ReDim rankNames(1 To 1)
                    ReDim rankVals(1 To 1)
                Else
                    ReDim Preserve rankNames(1 To rankN)
                    ReDim Preserve rankVals(1 To rankN)
                End If
                rankNames(rankN) = CleanText(data(i, cComp))
                rankVals(rankN) = CDbl(data(i, cKmRest))
            End If

            key = CleanText(data(i, cSis))
            If Len(key) = 0 Then key = "SIN SISTEMA"
            detailMatch = (systemFilter = "TODOS" Or CleanKey(key) = systemFilter)
            If detailMatch Then detailMatch = (stateFilter = "TODOS" Or st = stateFilter)
            If detailMatch Then
                If Not dict.Exists(key) Then
                    dict.Add key, New Collection
                    order.Add key
                End If
                outRow = Array(data(i, cComp), data(i, cFreq), data(i, cFecha), data(i, cOT), data(i, cCod), data(i, cCond), data(i, cKmUlt), _
                    data(i, cKmDesde), data(i, cVidaHist), data(i, cFuenteHist), data(i, cIntervalosHist), data(i, cVidaRef), _
                    data(i, cKmRest), EstimationDisplay(data(i, cDiasEst)), EstimationDisplay(data(i, cFechaEst)), data(i, cEstado))
                dict(key).Add outRow
            End If
        End If
    Next i

    stage = "indicadores de estado"
    ws.Range("A18").Value = vencidos
    ws.Range("D18").Value = proximos
    ws.Range("G18").Value = vigentes
    ws.Range("J18").Value = sinRegistro
    ws.Range("M18").Value = sinReferencia
    ws.Range("P18").Value = inoperativos

    distBody(1, 1) = "Vencido": distBody(1, 2) = vencidos
    distBody(2, 1) = "Proximo": distBody(2, 2) = proximos
    distBody(3, 1) = "Vigente": distBody(3, 2) = vigentes
    distBody(4, 1) = "Sin registro": distBody(4, 2) = sinRegistro
    distBody(5, 1) = "Sin referencia": distBody(5, 2) = sinReferencia
    distBody(6, 1) = "Inoperativo": distBody(6, 2) = inoperativos
    stage = "datos del grafico de estados"
    WriteTable ws, "tblFPDistribucion", "T2", Array("ESTADO", "COMPONENTES"), distBody, 6, 2
    UpdatePreventivoStateLegend ws, vencidos, proximos, vigentes, sinRegistro, sinReferencia, inoperativos

    If rankN > 0 Then
        SortFichaRanking rankNames, rankVals, rankN
        topN = WorksheetFunction.Min(5, rankN)
        ReDim rankBody(1 To topN, 1 To 2)
        For i = 1 To topN
            rankBody(i, 1) = rankNames(i)
            rankBody(i, 2) = rankVals(i)
        Next i
        WriteTable ws, "tblFPRanking", "W2", Array("COMPONENTE", "KM_RESTANTE"), rankBody, topN, 2
    Else
        WriteTable ws, "tblFPRanking", "W2", Array("COMPONENTE", "KM_RESTANTE"), Empty, 0, 2
    End If
    stage = "graficos preventivos"
    ws.Columns("T:X").Hidden = False
    AddPreventivoStateChart ws
    AddPreventivoRankingChart ws
    ws.Columns("T:X").Hidden = True

    stage = "tablas por sistema"
    rowOut = 39
    Dim sysIndex As Long, items As Collection, arr() As Variant, r As Long, cc As Long, lo As ListObject
    sysIndex = 1
    For Each key In order
        stage = "sistema " & CStr(key)
        Set items = dict(key)
        ws.Range("A" & rowOut & ":R" & rowOut).Merge
        ws.Range("A" & rowOut).Value = UCase$(CStr(key))
        ws.Range("A" & rowOut).Font.Bold = True
        ws.Range("A" & rowOut).Font.Color = RGB(180, 45, 28)
        ws.Range("A" & rowOut).Interior.Color = RGB(248, 249, 245)
        ws.Range("A" & rowOut).Borders(xlEdgeTop).Color = RGB(215, 118, 44)
        ws.Range("A" & rowOut).Borders(xlEdgeTop).Weight = xlMedium
        rowOut = rowOut + 1
        ReDim arr(1 To items.Count + 1, 1 To 16)
        arr(1, 1) = "COMPONENTE": arr(1, 2) = "FRECUENCIA_KM": arr(1, 3) = "ULTIMO_CAMBIO": arr(1, 4) = "OT"
        arr(1, 5) = "CODIGO_ERP": arr(1, 6) = "CONDICION": arr(1, 7) = "KM_ULTIMO_CAMBIO": arr(1, 8) = "KM_DESDE_CAMBIO"
        arr(1, 9) = "VIDA_HISTORICA": arr(1, 10) = "FUENTE_HISTORICA": arr(1, 11) = "INTERVALOS_HISTORICOS"
        arr(1, 12) = "VIDA_REFERENCIA": arr(1, 13) = "KM_RESTANTE": arr(1, 14) = "DIAS_ESTIMADOS"
        arr(1, 15) = "FECHA_ESTIMADA_POR_KM": arr(1, 16) = "ESTADO"
        For r = 1 To items.Count
            For cc = 1 To 16
                arr(r + 1, cc) = items(r)(cc - 1)
            Next cc
        Next r
        SortPreventivoArray arr, items.Count + 1
        ws.Range("A" & rowOut).Resize(items.Count + 1, 16).Value = arr
        Set lo = ws.ListObjects.Add(xlSrcRange, ws.Range("A" & rowOut).Resize(items.Count + 1, 16), , xlYes)
        lo.Name = "tblFichaSis_" & Format(sysIndex, "00")
        FormatPreventivoSystemTable lo
        rowOut = rowOut + items.Count + 3
        sysIndex = sysIndex + 1
    Next key
    If order.Count = 0 Then
        ws.Range("A39:R40").Merge
        ws.Range("A39").Value = "No hay componentes para los filtros seleccionados."
        ws.Range("A39").HorizontalAlignment = xlCenter
        ws.Range("A39").VerticalAlignment = xlCenter
        ws.Range("A39").Font.Color = RGB(95, 101, 101)
        rowOut = 42
    End If
    stage = "overhaul"
    WriteFichaOverhaul ws, rowOut, padron
Done:
    ApplyVisualProfileSafe "FICHA"
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    errNumber = Err.Number
    errText = Err.Description
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    On Error Resume Next
    ws.Range("X20").Value = stage & "|" & CStr(errNumber) & "|" & errText
    On Error GoTo 0
    If Environ$("ALLIN_TEST_MODE") <> "1" Then
        MsgBox "No se pudo actualizar la ficha por padron." & vbCrLf & _
            "Etapa: " & stage & vbCrLf & errText & " (" & CStr(errNumber) & ")", vbExclamation, "Allin"
    End If
End Sub

Private Sub WriteFichaOverhaul(ByVal ws As Worksheet, ByRef rowOut As Long, ByVal padron As String)
    Dim src As ListObject, data As Variant, headers As Variant
    Dim cPadron As Long, cTipo As Long, cOT As Long, cIng As Long, cOpe As Long, cTrab As Long, cLugar As Long, cEstado As Long, cObs As Long
    Dim i As Long, n As Long, r As Long, arr() As Variant, lo As ListObject
    On Error Resume Next
    Set src = ThisWorkbook.Worksheets("Overhaul").ListObjects("tblOutOverhaul")
    On Error GoTo 0
    rowOut = rowOut + 1
    ws.Range("A" & rowOut & ":R" & rowOut).Merge
    ws.Range("A" & rowOut).Value = "Overhaul"
    ws.Range("A" & rowOut).Font.Bold = True
    ws.Range("A" & rowOut).Font.Color = RGB(180, 45, 28)
    ws.Range("A" & rowOut).Interior.Color = RGB(248, 249, 245)
    ws.Range("A" & rowOut).Borders(xlEdgeTop).Color = RGB(215, 118, 44)
    ws.Range("A" & rowOut).Borders(xlEdgeTop).Weight = xlMedium
    rowOut = rowOut + 1
    ReDim arr(1 To 2, 1 To 8)
    arr(1, 1) = "TIPO_OVH": arr(1, 2) = "OT": arr(1, 3) = "FECHA_INGRESO": arr(1, 4) = "FECHA_OPERATIVO"
    arr(1, 5) = "TRABAJO_REALIZADO": arr(1, 6) = "LUGAR": arr(1, 7) = "ESTADO": arr(1, 8) = "OBSERVACION"
    If Not src Is Nothing And Not src.DataBodyRange Is Nothing Then
        headers = src.HeaderRowRange.Value
        cPadron = HeaderIndex(headers, "PADRON")
        cTipo = HeaderIndex(headers, "TIPO_OVH")
        cOT = HeaderIndex(headers, "OT")
        cIng = HeaderIndex(headers, "FECHA_INGRESO")
        cOpe = HeaderIndex(headers, "FECHA_OPERATIVO")
        cTrab = HeaderIndex(headers, "TRABAJO_REALIZADO")
        cLugar = HeaderIndex(headers, "LUGAR")
        cEstado = HeaderIndex(headers, "ESTADO")
        cObs = HeaderIndex(headers, "OBSERVACION")
        data = src.DataBodyRange.Value
        For i = 1 To UBound(data, 1)
            If Trim(CStr(data(i, cPadron))) = padron Then n = n + 1
        Next i
        If n > 0 Then
            ReDim arr(1 To n + 1, 1 To 8)
            arr(1, 1) = "TIPO_OVH": arr(1, 2) = "OT": arr(1, 3) = "FECHA_INGRESO": arr(1, 4) = "FECHA_OPERATIVO"
            arr(1, 5) = "TRABAJO_REALIZADO": arr(1, 6) = "LUGAR": arr(1, 7) = "ESTADO": arr(1, 8) = "OBSERVACION"
            r = 1
            For i = 1 To UBound(data, 1)
                If Trim(CStr(data(i, cPadron))) = padron Then
                    r = r + 1
                    arr(r, 1) = data(i, cTipo): arr(r, 2) = data(i, cOT): arr(r, 3) = data(i, cIng): arr(r, 4) = data(i, cOpe)
                    arr(r, 5) = data(i, cTrab): arr(r, 6) = data(i, cLugar): arr(r, 7) = data(i, cEstado): arr(r, 8) = data(i, cObs)
                End If
            Next i
        Else
            arr(2, 1) = "Sin registro de overhaul"
        End If
    Else
        arr(2, 1) = "Sin registro de overhaul"
    End If
    ws.Range("A" & rowOut).Resize(UBound(arr, 1), 8).Value = arr
    Set lo = ws.ListObjects.Add(xlSrcRange, ws.Range("A" & rowOut).Resize(UBound(arr, 1), 8), , xlYes)
    lo.Name = "tblFichaOverhaulVista"
    lo.TableStyle = ""
    lo.HeaderRowRange.Interior.Color = RGB(196, 85, 39)
    lo.HeaderRowRange.Font.Color = RGB(255, 255, 255)
    lo.HeaderRowRange.Font.Bold = True
    lo.Range.Font.Name = "Aptos"
    lo.Range.Font.Size = 8
    lo.Range.Borders.Color = RGB(217, 222, 218)
    lo.Range.Borders.LineStyle = xlContinuous
    On Error Resume Next
    lo.ListColumns("FECHA_INGRESO").DataBodyRange.NumberFormat = "dd/mm/yyyy"
    lo.ListColumns("FECHA_OPERATIVO").DataBodyRange.NumberFormat = "dd/mm/yyyy"
    On Error GoTo 0
    rowOut = rowOut + UBound(arr, 1) + 2
End Sub


Public Sub AllinFicha_LimpiarFiltros()
    With ThisWorkbook.Worksheets("Ficha Preventivo")
        .Range("B36").Value = "TODOS"
        .Range("F36").Value = "TODOS"
    End With
    AllinFicha_ActualizarPadron
End Sub


Public Sub AllinFicha_IrComponente()
    Dim wsFrom As Worksheet, wsTo As Worksheet, lo As ListObject
    Dim selectedRow As Long, componentName As String, conditionName As String, optionName As String
    Set wsFrom = ThisWorkbook.Worksheets("Ficha Preventivo")
    Set wsTo = ThisWorkbook.Worksheets("Ficha Componente")

    If ActiveSheet.Name = wsFrom.Name Then
        For Each lo In wsFrom.ListObjects
            If Left$(lo.Name, 11) = "tblFichaSis" And Not lo.DataBodyRange Is Nothing Then
                If Not Intersect(ActiveCell, lo.DataBodyRange) Is Nothing Then
                    selectedRow = ActiveCell.Row - lo.DataBodyRange.Row + 1
                    componentName = CleanText(lo.ListColumns("COMPONENTE").DataBodyRange.Cells(selectedRow, 1).Value)
                    conditionName = CleanKey(lo.ListColumns("CONDICION").DataBodyRange.Cells(selectedRow, 1).Value)
                    Exit For
                End If
            End If
        Next lo
    End If

    If Len(componentName) > 0 Then
        optionName = componentName
        If conditionName = "NUEVO" Or conditionName = "REPARADO" Then
            If FichaOptionExists(componentName & " - " & conditionName) Then
                optionName = componentName & " - " & conditionName
            End If
        End If
        wsTo.Range("B5").Value = optionName
        wsTo.Range("F5").Value = "TODOS"
        wsTo.Range("I5").Value = "TODOS"
        wsTo.Range("L5").Value = "TODOS"
    End If
    wsTo.Activate
    If Len(componentName) > 0 Then AllinFichaComponente_Actualizar
End Sub


Private Sub UpdateFichaPreventivoTop(ByVal ws As Worksheet, ByVal padron As String)
    Dim lo As ListObject, data As Variant, headers As Variant, i As Long
    Dim cPad As Long, cPlaca As Long, cStatus As Long, cFam As Long, cMarca As Long, cAnio As Long, cComb As Long, cKm As Long, cFechaKm As Long
    Dim cMp As Long, cUltMp As Long, cFechaMp As Long, cEstado As Long, cAlerta As Long, cKmDesde As Long, cRestante As Long, cKmObjetivo As Long
    Dim cPromedio As Long, cFuentePromedio As Long, cDiasMp As Long, cFechaEstMp As Long
    Dim found As Boolean, kmRestante As Variant, diasMp As Variant, alertText As String, statusText As String

    ws.Range("C7:F12").ClearContents
    ws.Range("J7:L12").ClearContents
    ws.Range("P7:R13").ClearContents
    ws.Range("A14:R15").ClearContents
    Set lo = ThisWorkbook.Worksheets("Flota").ListObjects("tblOutFlota")
    If Not lo.DataBodyRange Is Nothing Then
        headers = lo.HeaderRowRange.Value
        data = lo.DataBodyRange.Value
        cPad = HeaderIndex(headers, "PADRON"): cPlaca = HeaderIndex(headers, "PLACA"): cStatus = HeaderIndex(headers, "STATUS")
        cFam = HeaderIndex(headers, "FAMILIA_BUS"): cMarca = HeaderIndex(headers, "MARCA_UNIDAD"): cAnio = HeaderIndex(headers, "ANIO_FABRICACION")
        cComb = HeaderIndex(headers, "COMBUSTIBLE"): cKm = HeaderIndex(headers, "KM_TOTAL"): cFechaKm = HeaderIndex(headers, "FECHA_ULTIMO_KM")
        For i = 1 To UBound(data, 1)
            If CleanText(data(i, cPad)) = padron Then
                ws.Range("C7").Value = data(i, cPlaca)
                ws.Range("C8").Value = data(i, cFam)
                ws.Range("C9").Value = data(i, cMarca)
                ws.Range("C10").Value = data(i, cAnio)
                ws.Range("C11").Value = data(i, cComb)
                ws.Range("C12").Value = data(i, cStatus)
                ws.Range("P7").Value = FichaKmText(data(i, cKm))
                ws.Range("P10").Value = data(i, cFechaKm)
                found = True
                Exit For
            End If
        Next i
    End If

    Set lo = ThisWorkbook.Worksheets("Preventivo").ListObjects("tblOutPreventivo")
    If Not lo.DataBodyRange Is Nothing Then
        headers = lo.HeaderRowRange.Value
        data = lo.DataBodyRange.Value
        cPad = HeaderIndex(headers, "PADRON"): cMp = HeaderIndex(headers, "MP_ESPERADO"): cUltMp = HeaderIndex(headers, "ULTIMO_MP")
        cFechaMp = HeaderIndex(headers, "FECHA_ULTIMO_MP"): cEstado = HeaderIndex(headers, "ESTADO"): cAlerta = HeaderIndex(headers, "ALERTA")
        cKmDesde = HeaderIndex(headers, "KM_DESDE_ULTIMO_MP"): cRestante = HeaderIndex(headers, "KM_RESTANTE_MP")
        cKmObjetivo = HeaderIndex(headers, "KM_OBJETIVO_MP")
        cPromedio = HeaderIndex(headers, "PROMEDIO_DIARIO_USADO"): cFuentePromedio = HeaderIndex(headers, "FUENTE_PROMEDIO_DIARIO")
        cDiasMp = HeaderIndex(headers, "DIAS_ESTIMADOS_MP"): cFechaEstMp = HeaderIndex(headers, "FECHA_ESTIMADA_MP")
        For i = 1 To UBound(data, 1)
            If CleanText(data(i, cPad)) = padron Then
                ws.Range("J7").Value = data(i, cMp)
                ws.Range("J8").Value = data(i, cUltMp)
                ws.Range("J9").Value = data(i, cFechaMp)
                ws.Range("J10").Value = data(i, cEstado)
                ws.Range("P8").Value = FichaKmText(data(i, cKmDesde), True)
                kmRestante = data(i, cRestante)
                ws.Range("P9").Value = FichaKmText(kmRestante, True)
                diasMp = data(i, cDiasMp)
                ws.Range("J11").Value = EstimationDisplay(diasMp)
                ws.Range("J12").Value = EstimationDisplay(data(i, cFechaEstMp))
                If IsNumeric(data(i, cPromedio)) And CDbl(data(i, cPromedio)) > 0 Then
                    ws.Range("P11").Value = Format$(CDbl(data(i, cPromedio)), "#,##0.0") & " km/dia"
                Else
                    ws.Range("P11").Value = "Sin estimacion"
                End If
                ws.Range("P12").Value = EstimationDisplay(data(i, cFuentePromedio))
                ws.Range("P13").Value = FichaKmText(data(i, cKmObjetivo), True)
                alertText = CleanText(data(i, cAlerta))
                Exit For
            End If
        Next i
    End If

    If Len(alertText) = 0 Then alertText = "Sin alertas preventivas registradas."
    ws.Range("A14").Value = "Alerta preventiva: " & alertText
    statusText = CleanKey(ws.Range("C12").Value)
    ws.Range("C12:F12").Interior.Color = IIf(statusText = "OPERATIVO", RGB(226, 240, 226), RGB(222, 225, 224))
    ws.Range("C12:F12").Font.Color = IIf(statusText = "OPERATIVO", RGB(45, 105, 55), RGB(85, 90, 90))
    ws.Range("J10:L10").Interior.Color = RGB(252, 235, 216)
    ws.Range("J10:L10").Font.Color = RGB(180, 45, 28)
    If IsNumeric(kmRestante) Then
        If CDbl(kmRestante) < 0 Then
            ws.Range("P9:R9").Font.Color = RGB(180, 45, 28)
        Else
            ws.Range("P9:R9").Font.Color = RGB(45, 105, 55)
        End If
    Else
        ws.Range("P9:R9").Font.Color = RGB(95, 101, 101)
    End If
    If IsNumeric(diasMp) Then
        If CDbl(diasMp) < 0 Then
            ws.Range("J11:L11").Font.Color = RGB(180, 45, 28)
        ElseIf CDbl(diasMp) > 0 Then
            ws.Range("J11:L11").Font.Color = RGB(45, 105, 55)
        Else
            ws.Range("J11:L11").Font.Color = RGB(215, 104, 31)
        End If
    Else
        ws.Range("J11:L11").Font.Color = RGB(95, 101, 101)
    End If
    ws.Range("J9:L9,J12:L12,P10:R10").NumberFormat = "dd/mm/yyyy"
End Sub


Private Function EstimationDisplay(ByVal v As Variant) As Variant
    If IsError(v) Or IsNull(v) Or IsEmpty(v) Then
        EstimationDisplay = "Sin estimacion"
    ElseIf Len(Trim$(CStr(v))) = 0 Then
        EstimationDisplay = "Sin estimacion"
    Else
        EstimationDisplay = v
    End If
End Function


Private Function PreventivoStatePriority(ByVal stateValue As Variant) As Long
    Select Case CleanKey(stateValue)
        Case "VENCIDO": PreventivoStatePriority = 1
        Case "PROXIMO", "PRÃ“XIMO": PreventivoStatePriority = 2
        Case "SIN REGISTRO": PreventivoStatePriority = 3
        Case "SIN REFERENCIA", "SIN FRECUENCIA": PreventivoStatePriority = 4
        Case "VIGENTE": PreventivoStatePriority = 5
        Case "INOPERATIVO": PreventivoStatePriority = 6
        Case Else: PreventivoStatePriority = 7
    End Select
End Function


Private Function PreventivoKmSortValue(ByVal v As Variant) As Double
    If IsNumeric(v) Then PreventivoKmSortValue = CDbl(v) Else PreventivoKmSortValue = 1E+99
End Function


Private Sub SortPreventivoArray(ByRef arr As Variant, ByVal lastRow As Long)
    Dim i As Long, j As Long, c As Long, tmp As Variant
    Dim pi As Long, pj As Long, ki As Double, kj As Double
    Dim ci As String, cj As String
    For i = 2 To lastRow - 1
        For j = i + 1 To lastRow
            pi = PreventivoStatePriority(arr(i, 16)): pj = PreventivoStatePriority(arr(j, 16))
            ki = PreventivoKmSortValue(arr(i, 13)): kj = PreventivoKmSortValue(arr(j, 13))
            ci = CleanKey(arr(i, 1)): cj = CleanKey(arr(j, 1))
            If pj < pi Or (pj = pi And kj < ki) Or (pj = pi And kj = ki And StrComp(cj, ci, vbTextCompare) < 0) Then
                For c = 1 To 16
                    tmp = arr(i, c): arr(i, c) = arr(j, c): arr(j, c) = tmp
                Next c
            End If
        Next j
    Next i
End Sub


Private Sub FormatPreventivoSystemTable(ByVal lo As ListObject)
    Dim cell As Range, st As String, conditionText As String
    On Error Resume Next
    lo.TableStyle = ""
    lo.HeaderRowRange.Interior.Color = RGB(197, 84, 39)
    lo.HeaderRowRange.Font.Color = RGB(255, 255, 255)
    lo.HeaderRowRange.Font.Bold = True
    lo.HeaderRowRange.Font.Size = 8
    lo.Range.Font.Name = "Aptos"
    lo.Range.Font.Size = 8
    lo.Range.Borders.Color = RGB(217, 222, 218)
    lo.Range.Borders.LineStyle = xlContinuous
    lo.DataBodyRange.Interior.Color = RGB(255, 255, 255)
    lo.ListColumns("FRECUENCIA_KM").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("ULTIMO_CAMBIO").DataBodyRange.NumberFormat = "dd/mm/yyyy"
    lo.ListColumns("KM_ULTIMO_CAMBIO").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_DESDE_CAMBIO").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("VIDA_HISTORICA").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("INTERVALOS_HISTORICOS").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("VIDA_REFERENCIA").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_RESTANTE").DataBodyRange.NumberFormat = "#,##0;[Red]-#,##0"
    lo.ListColumns("DIAS_ESTIMADOS").DataBodyRange.NumberFormat = "#,##0;[Red]-#,##0"
    lo.ListColumns("FECHA_ESTIMADA_POR_KM").DataBodyRange.NumberFormat = "dd/mm/yyyy"
    For Each cell In lo.ListColumns("CONDICION").DataBodyRange.Cells
        conditionText = CleanKey(cell.Value)
        cell.Font.Bold = True
        Select Case conditionText
            Case "NUEVO": cell.Font.Color = RGB(45, 105, 55)
            Case "REPARADO": cell.Font.Color = RGB(197, 84, 39)
            Case "DOBLE SALIDA, REVISAR": cell.Interior.Color = RGB(248, 218, 214): cell.Font.Color = RGB(180, 45, 28)
            Case "SIN IDENTIFICAR", "SIN REGISTRO": cell.Font.Color = RGB(90, 96, 96)
        End Select
    Next cell
    For Each cell In lo.ListColumns("ESTADO").DataBodyRange.Cells
        st = CleanKey(cell.Value)
        cell.Font.Bold = True
        Select Case st
            Case "VENCIDO": cell.Interior.Color = RGB(248, 218, 214): cell.Font.Color = RGB(180, 45, 28)
            Case "PROXIMO", "PRÃ“XIMO": cell.Interior.Color = RGB(252, 235, 216): cell.Font.Color = RGB(197, 84, 39)
            Case "VIGENTE": cell.Interior.Color = RGB(226, 240, 226): cell.Font.Color = RGB(45, 105, 55)
            Case "SIN REGISTRO": cell.Interior.Color = RGB(232, 235, 234): cell.Font.Color = RGB(90, 96, 96)
            Case "SIN REFERENCIA", "SIN FRECUENCIA": cell.Interior.Color = RGB(228, 237, 240): cell.Font.Color = RGB(80, 104, 113)
            Case "INOPERATIVO": cell.Interior.Color = RGB(210, 214, 213): cell.Font.Color = RGB(75, 78, 78)
        End Select
    Next cell
    On Error GoTo 0
End Sub


Private Sub UpdatePreventivoStateLegend(ByVal ws As Worksheet, ByVal vencidos As Long, ByVal proximos As Long, _
    ByVal vigentes As Long, ByVal sinRegistro As Long, ByVal sinReferencia As Long, ByVal inoperativos As Long)
    Dim labels As Variant, values As Variant, colors As Variant, total As Long, i As Long, rowOut As Long
    labels = Array("Vencidos", "Proximos", "Vigentes", "Sin registro", "Sin referencia", "Inoperativos")
    values = Array(vencidos, proximos, vigentes, sinRegistro, sinReferencia, inoperativos)
    colors = Array(RGB(180, 45, 28), RGB(215, 118, 44), RGB(83, 145, 91), RGB(176, 187, 187), RGB(120, 151, 162), RGB(120, 124, 124))
    total = vencidos + proximos + vigentes + sinRegistro + sinReferencia + inoperativos
    With ws.Range("E22:H29")
        .ClearContents
        .Interior.Color = RGB(255, 255, 255)
        .Font.Name = "Aptos"
        .Font.Size = 9
        .Borders.LineStyle = xlNone
    End With
    With ws.Range("E22:H29")
        .Borders(xlEdgeLeft).LineStyle = xlContinuous
        .Borders(xlEdgeLeft).Color = RGB(198, 208, 207)
        .Borders(xlEdgeLeft).Weight = xlThin
    End With
    ws.Range("F22").Value = "Estado": ws.Range("G22").Value = "Componentes": ws.Range("H22").Value = "%"
    ws.Range("F22:H22").Font.Bold = True
    For i = 0 To 5
        rowOut = 23 + i
        ws.Cells(rowOut, 5).Value = ChrW(9632)
        ws.Cells(rowOut, 5).Font.Size = 14
        ws.Cells(rowOut, 5).Font.Color = colors(i)
        ws.Cells(rowOut, 6).Value = labels(i)
        ws.Cells(rowOut, 7).Value = values(i)
        If total > 0 Then ws.Cells(rowOut, 8).Value = CDbl(values(i)) / CDbl(total)
    Next i
    ws.Range("G23:G29").NumberFormat = "#,##0"
    ws.Range("H23:H29").NumberFormat = "0%"
    ws.Range("G23:H29").HorizontalAlignment = xlRight
    ws.Range("F29").Value = "Total": ws.Range("G29").Value = total
    If total > 0 Then ws.Range("H29").Value = 1
    ws.Range("F29:H29").Font.Bold = True
    ws.Range("F29:H29").Borders(xlEdgeTop).LineStyle = xlContinuous
    ws.Range("F29:H29").Borders(xlEdgeTop).Color = RGB(176, 187, 187)
End Sub


Private Sub AddPreventivoStateChart(ByVal ws As Worksheet)
    Dim co As ChartObject, lo As ListObject, s As Series
    On Error Resume Next
    ws.ChartObjects("chtFPDistribucion").Delete
    Set lo = ws.ListObjects("tblFPDistribucion")
    On Error GoTo 0
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Sub
    Set co = ws.ChartObjects.Add(ws.Range("A21").Left, ws.Range("A21").Top, ws.Range("A21:D32").Width, ws.Range("A21:D32").Height)
    co.Name = "chtFPDistribucion"
    co.Chart.ChartType = xlDoughnut
    co.Chart.SeriesCollection.NewSeries
    Set s = co.Chart.SeriesCollection(1)
    s.XValues = lo.ListColumns("ESTADO").DataBodyRange
    s.Values = lo.ListColumns("COMPONENTES").DataBodyRange
    co.Chart.HasTitle = True
    co.Chart.ChartTitle.Text = "Distribucion de componentes"
    co.Chart.HasLegend = False
    co.Chart.PlotVisibleOnly = False
    co.Chart.ChartArea.Format.Line.Visible = msoFalse
    co.Chart.ChartArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
    On Error Resume Next
    s.HasDataLabels = False
    co.Chart.ChartGroups(1).DoughnutHoleSize = 62
    s.Format.Line.ForeColor.RGB = RGB(255, 255, 255)
    s.Points(1).Format.Fill.ForeColor.RGB = RGB(180, 45, 28)
    s.Points(2).Format.Fill.ForeColor.RGB = RGB(215, 118, 44)
    s.Points(3).Format.Fill.ForeColor.RGB = RGB(83, 145, 91)
    s.Points(4).Format.Fill.ForeColor.RGB = RGB(176, 187, 187)
    s.Points(5).Format.Fill.ForeColor.RGB = RGB(120, 151, 162)
    s.Points(6).Format.Fill.ForeColor.RGB = RGB(120, 124, 124)
    On Error GoTo 0
End Sub


Private Sub AddPreventivoRankingChart(ByVal ws As Worksheet)
    Dim co As ChartObject, lo As ListObject
    On Error Resume Next
    ws.ChartObjects("chtFPRanking").Delete
    Set lo = ws.ListObjects("tblFPRanking")
    On Error GoTo 0
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Sub
    If Not IsNumeric(lo.DataBodyRange.Cells(1, 2).Value) Then Exit Sub
    Set co = ws.ChartObjects.Add(ws.Range("J21").Left, ws.Range("J21").Top, ws.Range("J21:R32").Width, ws.Range("J21:R32").Height)
    co.Name = "chtFPRanking"
    co.Chart.ChartType = xlBarClustered
    co.Chart.SeriesCollection.NewSeries
    With co.Chart.SeriesCollection(1)
        .Name = "KM restante"
        .XValues = lo.ListColumns("COMPONENTE").DataBodyRange
        .Values = lo.ListColumns("KM_RESTANTE").DataBodyRange
        .Format.Fill.ForeColor.RGB = RGB(180, 45, 28)
        .Format.Line.ForeColor.RGB = RGB(180, 45, 28)
        On Error Resume Next
        .ApplyDataLabels
        .DataLabels.NumberFormat = "#,##0 km"
        .DataLabels.Position = xlLabelPositionOutsideEnd
        .DataLabels.Font.Color = RGB(80, 88, 88)
        .DataLabels.Font.Size = 8
        On Error GoTo 0
    End With
    co.Chart.HasTitle = True
    co.Chart.ChartTitle.Text = "Componentes que requieren atencion"
    co.Chart.HasLegend = False
    co.Chart.PlotVisibleOnly = False
    co.Chart.ChartArea.Format.Line.ForeColor.RGB = RGB(176, 187, 187)
    co.Chart.ChartArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
    On Error Resume Next
    co.Chart.Axes(xlCategory).ReversePlotOrder = True
    co.Chart.Axes(xlCategory).TickLabels.Font.Size = 8
    co.Chart.Axes(xlCategory).TickLabels.Font.Color = RGB(255, 255, 255)
    co.Chart.Axes(xlCategory).TickLabels.Font.Bold = True
    co.Chart.Axes(xlValue).TickLabels.Font.Size = 8
    On Error GoTo 0
End Sub


Private Sub ResolveFichaComponentOption(ByVal selectedOption As String, ByRef baseComponent As String, _
    ByRef conditionFilter As String, ByRef isRepairable As Boolean)
    Dim lo As ListObject, data As Variant, i As Long
    Dim idxOption As Long, idxComponent As Long, idxCondition As Long, idxRepairable As Long
    Dim suffix As String

    baseComponent = CleanText(selectedOption)
    conditionFilter = vbNullString
    isRepairable = False
    Set lo = FindBestTable(Array("tblFichaCompCatalogo"))
    If Not lo Is Nothing Then
        If Not lo.DataBodyRange Is Nothing Then
            idxOption = ColumnIndex(lo, "OPCION")
            idxComponent = ColumnIndex(lo, "COMPONENTE")
            idxCondition = ColumnIndex(lo, "CONDICION")
            idxRepairable = ColumnIndex(lo, "TIENE_REPARADO")
            data = lo.DataBodyRange.Value
            For i = 1 To UBound(data, 1)
                If CleanKey(GetCell(data, i, idxOption)) = CleanKey(selectedOption) Then
                    baseComponent = CleanText(GetCell(data, i, idxComponent))
                    conditionFilter = CleanKey(GetCell(data, i, idxCondition))
                    isRepairable = CleanKey(GetCell(data, i, idxRepairable)) = "SI"
                    Exit Sub
                End If
            Next i
        End If
    End If

    suffix = " - REPARADO"
    If Right$(CleanKey(selectedOption), Len(suffix)) = suffix Then
        baseComponent = Trim$(Left$(selectedOption, Len(selectedOption) - Len(suffix)))
        conditionFilter = "REPARADO"
        isRepairable = True
        Exit Sub
    End If
    suffix = " - NUEVO"
    If Right$(CleanKey(selectedOption), Len(suffix)) = suffix Then
        baseComponent = Trim$(Left$(selectedOption, Len(selectedOption) - Len(suffix)))
        conditionFilter = "NUEVO"
        isRepairable = True
    End If
End Sub


Private Sub ResolveACComponentOption(ByVal selectedOption As String, ByRef baseComponent As String, ByRef conditionFilter As String)
    Dim lo As ListObject, data As Variant, i As Long
    Dim idxOption As Long, idxComponent As Long, idxCondition As Long
    Dim suffix As String

    baseComponent = CleanText(selectedOption)
    conditionFilter = vbNullString
    Set lo = FindBestTable(Array("tblACComponentCatalogo"))
    If Not lo Is Nothing Then
        If Not lo.DataBodyRange Is Nothing Then
            idxOption = ColumnIndex(lo, "OPCION")
            idxComponent = ColumnIndex(lo, "COMPONENTE")
            idxCondition = ColumnIndex(lo, "CONDICION")
            data = lo.DataBodyRange.Value
            For i = 1 To UBound(data, 1)
                If CleanKey(GetCell(data, i, idxOption)) = CleanKey(selectedOption) Then
                    baseComponent = CleanText(GetCell(data, i, idxComponent))
                    conditionFilter = CleanKey(GetCell(data, i, idxCondition))
                    Exit Sub
                End If
            Next i
        End If
    End If

    suffix = " - REPARADO"
    If Right$(CleanKey(selectedOption), Len(suffix)) = suffix Then
        baseComponent = Trim$(Left$(selectedOption, Len(selectedOption) - Len(suffix)))
        conditionFilter = "REPARADO"
        Exit Sub
    End If
    suffix = " - NUEVO"
    If Right$(CleanKey(selectedOption), Len(suffix)) = suffix Then
        baseComponent = Trim$(Left$(selectedOption, Len(selectedOption) - Len(suffix)))
        conditionFilter = "NUEVO"
    End If
End Sub


Private Function FichaOptionExists(ByVal optionName As String) As Boolean
    Dim lo As ListObject, data As Variant, i As Long, idxOption As Long
    Set lo = FindBestTable(Array("tblFichaCompCatalogo"))
    If lo Is Nothing Then Exit Function
    If lo.DataBodyRange Is Nothing Then Exit Function
    idxOption = ColumnIndex(lo, "OPCION")
    data = lo.DataBodyRange.Value
    For i = 1 To UBound(data, 1)
        If CleanKey(GetCell(data, i, idxOption)) = CleanKey(optionName) Then
            FichaOptionExists = True
            Exit Function
        End If
    Next i
End Function


Private Function FichaRangeKmText(ByVal values As Object, ByVal emptyText As String) As String
    Dim item As Variant, n As Double, minValue As Double, maxValue As Double, initialized As Boolean
    If values Is Nothing Then
        FichaRangeKmText = emptyText
        Exit Function
    End If
    If values.Count = 0 Then
        FichaRangeKmText = emptyText
        Exit Function
    End If
    For Each item In values.keys
        n = CDbl(values(item))
        If Not initialized Then
            minValue = n: maxValue = n: initialized = True
        Else
            If n < minValue Then minValue = n
            If n > maxValue Then maxValue = n
        End If
    Next item
    If values.Count = 1 Then
        FichaRangeKmText = Format$(minValue, "#,##0") & " km"
    Else
        FichaRangeKmText = "Varias: " & Format$(minValue, "#,##0") & ChrW(8211) & Format$(maxValue, "#,##0") & " km"
    End If
End Function


Public Sub AllinFichaComponente_Actualizar()
    Dim ws As Worksheet, srcWs As Worksheet, src As ListObject
    Dim selectedOption As String, comp As String, conditionFilter As String, isRepairable As Boolean
    Dim fam As String, estadoFiltro As String, sistema As String
    Dim data As Variant, headers As Variant, body() As Variant, distBody(1 To 6, 1 To 2) As Variant
    Dim rankBody() As Variant, rankPads() As String, rankVals() As Double
    Dim cPad As Long, cFam As Long, cComp As Long, cSis As Long, cFreq As Long, cKm As Long
    Dim cFecha As Long, cOT As Long, cCod As Long, cKmUlt As Long, cKmDesde As Long, cKmRest As Long, cDiasEst As Long, cFechaEst As Long
    Dim cEstado As Long, cCond As Long, cVidaHist As Long, cVidaRef As Long, cFuente As Long
    Dim cFuenteHist As Long, cIntervalosHist As Long, cVidaFlota As Long, cFleetIntervals As Long
    Dim i As Long, r As Long, nDetail As Long, nBase As Long, rankN As Long, topN As Long
    Dim st As String, rowCondition As String, historicalSource As String
    Dim baseMatch As Boolean, detailMatch As Boolean
    Dim vencidos As Long, proximos As Long, vigentes As Long, sinRegistro As Long, sinReferencia As Long, inoperativos As Long
    Dim freqValues As Object, fleetLifeValues As Object
    Dim maxFleetIntervals As Long, maxInsufficientFleetIntervals As Long
    Dim numericValue As Double, displayTitle As String
    On Error GoTo Fail
    gFichaLastError = vbNullString
    Application.ScreenUpdating = False
    Application.EnableEvents = False

    Set ws = ThisWorkbook.Worksheets("Ficha Componente")
    Set srcWs = ThisWorkbook.Worksheets("Seguimiento Vencimiento")
    Set src = srcWs.ListObjects("tblOutSeguimiento")
    selectedOption = CleanText(ws.Range("B5").Value)
    ResolveFichaComponentOption selectedOption, comp, conditionFilter, isRepairable
    fam = DefaultText(ws.Range("F5").Value, "TODOS")
    estadoFiltro = DefaultText(ws.Range("I5").Value, "TODOS")
    sistema = DefaultText(ws.Range("L5").Value, "TODOS")
    If Len(comp) = 0 Then
        MsgBox "Selecciona un componente clasificado.", vbInformation, "Ficha Componente"
        GoTo Done
    End If
    If src.DataBodyRange Is Nothing Then GoTo Done

    headers = src.HeaderRowRange.Value
    cPad = HeaderIndex(headers, "PADRON")
    cFam = HeaderIndex(headers, "FAMILIA_BUS")
    cComp = HeaderIndex(headers, "COMPONENTE")
    cSis = HeaderIndex(headers, "SISTEMA")
    cFreq = HeaderIndex(headers, "FRECUENCIA_KM")
    cKm = HeaderIndex(headers, "KM_ACTUAL")
    cFecha = HeaderIndex(headers, "FECHA_ULTIMO_CAMBIO")
    cOT = HeaderIndex(headers, "OT_ULTIMO_CAMBIO")
    cCod = HeaderIndex(headers, "CODIGO_ULTIMO_CAMBIO")
    cKmUlt = HeaderIndex(headers, "KM_ULTIMO_CAMBIO")
    cKmDesde = HeaderIndex(headers, "KM_DESDE_CAMBIO")
    cKmRest = HeaderIndex(headers, "KM_RESTANTE")
    cDiasEst = HeaderIndex(headers, "DIAS_ESTIMADOS")
    cFechaEst = HeaderIndex(headers, "FECHA_ESTIMADA_POR_KM")
    cEstado = HeaderIndex(headers, "ESTADO")
    cCond = HeaderIndex(headers, "CONDICION_INSTALADA")
    cVidaHist = HeaderIndex(headers, "VIDA_HISTORICA_SELECCIONADA_KM")
    cVidaRef = HeaderIndex(headers, "VIDA_REFERENCIA_KM")
    cFuente = HeaderIndex(headers, "FUENTE_VIDA")
    cFuenteHist = HeaderIndex(headers, "FUENTE_HISTORICA")
    cIntervalosHist = HeaderIndex(headers, "INTERVALOS_HISTORICOS")
    cVidaFlota = HeaderIndex(headers, "VIDA_HISTORICA_FLOTA_KM")
    cFleetIntervals = HeaderIndex(headers, "INTERVALOS_HIST_FLOTA")
    data = src.DataBodyRange.Value
    Set freqValues = CreateObject("Scripting.Dictionary")
    Set fleetLifeValues = CreateObject("Scripting.Dictionary")

    For i = 1 To UBound(data, 1)
        baseMatch = CleanKey(GetCell(data, i, cComp)) = CleanKey(comp)
        rowCondition = CleanKey(GetCell(data, i, cCond))
        If baseMatch And Len(conditionFilter) > 0 Then baseMatch = rowCondition = conditionFilter
        If baseMatch And fam <> "TODOS" Then baseMatch = CleanKey(GetCell(data, i, cFam)) = fam
        If baseMatch And sistema <> "TODOS" Then baseMatch = CleanKey(GetCell(data, i, cSis)) = sistema
        If baseMatch Then
            nBase = nBase + 1
            If IsNumeric(GetCell(data, i, cFreq)) Then
                numericValue = CDbl(GetCell(data, i, cFreq))
                If numericValue > 0 Then
                    If Not freqValues.Exists(CStr(numericValue)) Then freqValues.Add CStr(numericValue), numericValue
                End If
            End If
            If IsNumeric(GetCell(data, i, cFleetIntervals)) Then
                If CLng(GetCell(data, i, cFleetIntervals)) > maxInsufficientFleetIntervals Then
                    maxInsufficientFleetIntervals = CLng(GetCell(data, i, cFleetIntervals))
                End If
            End If
            If IsNumeric(GetCell(data, i, cVidaFlota)) And IsNumeric(GetCell(data, i, cFleetIntervals)) Then
                numericValue = CDbl(GetCell(data, i, cVidaFlota))
                If numericValue > 0 And CLng(GetCell(data, i, cFleetIntervals)) >= 4 Then
                    If Not fleetLifeValues.Exists(CStr(numericValue)) Then fleetLifeValues.Add CStr(numericValue), numericValue
                    If CLng(GetCell(data, i, cFleetIntervals)) > maxFleetIntervals Then
                        maxFleetIntervals = CLng(GetCell(data, i, cFleetIntervals))
                    End If
                End If
            End If
            st = CleanKey(GetCell(data, i, cEstado))
            Select Case st
                Case "VENCIDO": vencidos = vencidos + 1
                Case "PROXIMO", "PRÓXIMO": proximos = proximos + 1
                Case "VIGENTE": vigentes = vigentes + 1
                Case "SIN REGISTRO": sinRegistro = sinRegistro + 1
                Case "SIN REFERENCIA", "SIN FRECUENCIA": sinReferencia = sinReferencia + 1
                Case "INOPERATIVO": inoperativos = inoperativos + 1
            End Select
            detailMatch = estadoFiltro = "TODOS" Or st = estadoFiltro
            If detailMatch Then nDetail = nDetail + 1
            If st = "VENCIDO" And IsNumeric(GetCell(data, i, cKmRest)) Then rankN = rankN + 1
        End If
    Next i

    If nDetail > 0 Then ReDim body(1 To nDetail, 1 To 19)
    If rankN > 0 Then ReDim rankPads(1 To rankN): ReDim rankVals(1 To rankN)
    r = 0: rankN = 0
    For i = 1 To UBound(data, 1)
        baseMatch = CleanKey(GetCell(data, i, cComp)) = CleanKey(comp)
        rowCondition = CleanKey(GetCell(data, i, cCond))
        If baseMatch And Len(conditionFilter) > 0 Then baseMatch = rowCondition = conditionFilter
        If baseMatch And fam <> "TODOS" Then baseMatch = CleanKey(GetCell(data, i, cFam)) = fam
        If baseMatch And sistema <> "TODOS" Then baseMatch = CleanKey(GetCell(data, i, cSis)) = sistema
        If baseMatch Then
            st = CleanKey(GetCell(data, i, cEstado))
            detailMatch = estadoFiltro = "TODOS" Or st = estadoFiltro
            If detailMatch Then
                r = r + 1
                body(r, 1) = GetCell(data, i, cPad)
                body(r, 2) = GetCell(data, i, cFam)
                body(r, 3) = GetCell(data, i, cSis)
                body(r, 4) = GetCell(data, i, cFecha)
                body(r, 5) = GetCell(data, i, cOT)
                body(r, 6) = GetCell(data, i, cCod)
                body(r, 7) = GetCell(data, i, cCond)
                body(r, 8) = GetCell(data, i, cKm)
                body(r, 9) = GetCell(data, i, cKmUlt)
                body(r, 10) = GetCell(data, i, cKmDesde)
                body(r, 11) = GetCell(data, i, cFreq)
                If IsNumeric(GetCell(data, i, cVidaHist)) And CDbl(GetCell(data, i, cVidaHist)) > 0 Then
                    body(r, 12) = GetCell(data, i, cVidaHist)
                Else
                    historicalSource = CleanText(GetCell(data, i, cFuenteHist))
                    If CleanKey(historicalSource) = "SIN HISTORIAL SUFICIENTE" Then
                        body(r, 12) = historicalSource
                    Else
                        body(r, 12) = vbNullString
                    End If
                End If
                body(r, 13) = GetCell(data, i, cVidaRef)
                body(r, 14) = GetCell(data, i, cKmRest)
                body(r, 15) = EstimationDisplay(GetCell(data, i, cDiasEst))
                body(r, 16) = EstimationDisplay(GetCell(data, i, cFechaEst))
                body(r, 17) = GetCell(data, i, cEstado)
                body(r, 18) = GetCell(data, i, cFuente)
                body(r, 19) = GetCell(data, i, cIntervalosHist)
            End If
            If st = "VENCIDO" And IsNumeric(GetCell(data, i, cKmRest)) Then
                rankN = rankN + 1
                rankPads(rankN) = CleanText(GetCell(data, i, cPad))
                rankVals(rankN) = CDbl(GetCell(data, i, cKmRest))
            End If
        End If
    Next i

    ws.Range("A8").Value = nBase
    ws.Range("C8").Value = vencidos
    ws.Range("F8").Value = proximos
    ws.Range("I8").Value = vigentes
    ws.Range("L8").Value = sinRegistro
    ws.Range("O8").Value = sinReferencia
    ws.Range("Q8").Value = inoperativos
    If Len(conditionFilter) = 0 And isRepairable Then
        ws.Range("P1").Value = "Ver Nuevo/Reparado"
        ws.Range("P2").Value = "Ver Nuevo/Reparado"
    Else
        ws.Range("P1").Value = FichaRangeKmText(freqValues, IIf(nBase = 0, "Sin registro", "Sin frecuencia"))
        If fleetLifeValues.Count > 0 Then
            ws.Range("P2").Value = FichaRangeKmText(fleetLifeValues, "Sin registro")
            If fleetLifeValues.Count = 1 And maxFleetIntervals > 0 Then
                ws.Range("P2").Value = ws.Range("P2").Value & " | " & CStr(maxFleetIntervals) & " int."
            End If
        ElseIf maxInsufficientFleetIntervals > 0 Then
            ws.Range("P2").Value = "Insuficiente | " & CStr(maxInsufficientFleetIntervals) & " int."
        Else
            ws.Range("P2").Value = "Sin registro"
        End If
    End If

    On Error Resume Next
    ws.ListObjects("tblFichaComponenteDetalle").Delete
    On Error GoTo Fail
    ws.Range("A27:S500").Clear
    WriteTable ws, "tblFichaComponenteDetalle", "A27", _
        Array("PADRON", "FAMILIA", "SISTEMA", "ULTIMO_CAMBIO", "OT", "CODIGO_ERP", "CONDICION", "KM_ACTUAL", "KM_ULTIMO_CAMBIO", "KM_DESDE_CAMBIO", "FRECUENCIA_KM", "VIDA_HISTORICA", "VIDA_REFERENCIA", "KM_RESTANTE", "DIAS_ESTIMADOS", "FECHA_ESTIMADA_POR_KM", "ESTADO", "FUENTE", "INTERVALOS"), _
        body, nDetail, 19
    FormatFichaComponentTable ws.ListObjects("tblFichaComponenteDetalle")

    distBody(1, 1) = "Vencido": distBody(1, 2) = vencidos
    distBody(2, 1) = "Proximo": distBody(2, 2) = proximos
    distBody(3, 1) = "Vigente": distBody(3, 2) = vigentes
    distBody(4, 1) = "Sin registro": distBody(4, 2) = sinRegistro
    distBody(5, 1) = "Sin referencia": distBody(5, 2) = sinReferencia
    distBody(6, 1) = "Inoperativo": distBody(6, 2) = inoperativos
    WriteTable ws, "tblFCDistribucion", "T2", Array("ESTADO", "PADRONES"), distBody, 6, 2
    UpdateFichaStateLegend ws, vencidos, proximos, vigentes, sinRegistro, sinReferencia, inoperativos

    If rankN > 0 Then
        SortFichaRanking rankPads, rankVals, rankN
        topN = WorksheetFunction.Min(10, rankN)
        ReDim rankBody(1 To topN, 1 To 2)
        For i = 1 To topN
            rankBody(i, 1) = rankPads(i)
            rankBody(i, 2) = rankVals(i)
        Next i
        WriteTable ws, "tblFCRanking", "W2", Array("PADRON", "KM_RESTANTE"), rankBody, topN, 2
    Else
        WriteTable ws, "tblFCRanking", "W2", Array("PADRON", "KM_RESTANTE"), Empty, 0, 2
    End If
    ws.Columns("T:X").Hidden = False
    AddFichaStateChart ws
    AddFichaRankingChart ws
    displayTitle = selectedOption
    If Len(displayTitle) = 0 Then displayTitle = comp
    On Error Resume Next
    ws.ChartObjects("chtFichaDistribucion").Chart.ChartTitle.Text = "Distribucion por estado - " & LCase$(displayTitle)
    ws.ChartObjects("chtFichaRanking").Chart.ChartTitle.Text = "Padrones vencidos - " & LCase$(displayTitle)
    On Error GoTo Fail
    ws.Columns("T:X").Hidden = True
    ws.Range("A25").Value = "Detalle por padron - " & displayTitle

Done:
    ApplyVisualProfileSafe "FICHA"
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    gFichaLastError = CStr(Err.Number) & " - " & Err.Description
    Application.EnableEvents = True
    Application.ScreenUpdating = True
    If Not gFichaSilent Then
        MsgBox "No se pudo actualizar la ficha por componente." & vbCrLf & Err.Description, vbExclamation, "Allin"
    End If
End Sub


Public Sub AllinFichaComponente_Limpiar()
    With ThisWorkbook.Worksheets("Ficha Componente")
        .Range("F5").Value = "TODOS"
        .Range("I5").Value = "TODOS"
        .Range("L5").Value = "TODOS"
    End With
    AllinFichaComponente_Actualizar
End Sub


Public Sub AllinFichaComponente_ProbarTodos()
    Dim ws As Worksheet, ui As Worksheet
    Dim originalComponent As Variant, lastRow As Long, i As Long
    Dim tested As Long, failures As String, componentName As String
    Dim testErrNumber As Long, testErrSource As String, testErrDescription As String
    On Error GoTo TestFail

    Set ws = ThisWorkbook.Worksheets("Ficha Componente")
    Set ui = ThisWorkbook.Worksheets("UI Listas")
    originalComponent = ws.Range("B5").Value
    lastRow = ui.Cells(ui.Rows.Count, "P").End(xlUp).Row
    gFichaSilent = True

    For i = 1 To lastRow
        componentName = CleanText(ui.Cells(i, "P").Value)
        If Len(componentName) > 0 Then
            ws.Range("B5").Value = componentName
            AllinFichaComponente_Actualizar
            tested = tested + 1
            If Len(gFichaLastError) > 0 Then
                failures = failures & IIf(Len(failures) > 0, vbCrLf, vbNullString) & componentName & ": " & gFichaLastError
            End If
        End If
    Next i

    ws.Range("B5").Value = originalComponent
    gFichaSilent = False
    AllinFichaComponente_Actualizar
    If Len(failures) > 0 Then
        Err.Raise vbObjectError + 513, "AllinFichaComponente_ProbarTodos", _
            "Fallaron " & CStr(tested) & " pruebas:" & vbCrLf & failures
    End If
    Exit Sub

TestFail:
    testErrNumber = Err.Number
    testErrSource = Err.Source
    testErrDescription = Err.Description
    gFichaSilent = False
    On Error Resume Next
    ws.Range("B5").Value = originalComponent
    On Error GoTo 0
    Err.Raise testErrNumber, testErrSource, testErrDescription
End Sub


Private Function FichaKmText(ByVal v As Variant, Optional ByVal allowNonPositive As Boolean = False) As String
    If IsError(v) Or IsNull(v) Or IsEmpty(v) Then
        FichaKmText = "Sin registro"
    ElseIf IsNumeric(v) Then
        If CDbl(v) > 0 Or allowNonPositive Then
            FichaKmText = Format(CDbl(v), "#,##0") & " km"
        Else
            FichaKmText = "Sin registro"
        End If
    ElseIf Len(Trim$(CStr(v))) > 0 Then
        FichaKmText = CStr(v)
    Else
        FichaKmText = "Sin registro"
    End If
End Function


Private Sub SortFichaRanking(ByRef pads() As String, ByRef vals() As Double, ByVal n As Long)
    Dim i As Long, j As Long, pTmp As String, vTmp As Double
    For i = 1 To n - 1
        For j = i + 1 To n
            If vals(j) < vals(i) Then
                vTmp = vals(i): vals(i) = vals(j): vals(j) = vTmp
                pTmp = pads(i): pads(i) = pads(j): pads(j) = pTmp
            End If
        Next j
    Next i
End Sub


Private Sub FormatFichaComponentTable(ByVal lo As ListObject)
    Dim cell As Range, st As String, conditionText As String
    On Error Resume Next
    lo.Range.Font.Name = "Aptos"
    lo.Range.Font.Size = 8
    lo.ListColumns("ULTIMO_CAMBIO").DataBodyRange.NumberFormat = "dd/mm/yyyy"
    lo.ListColumns("KM_ACTUAL").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_ULTIMO_CAMBIO").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_DESDE_CAMBIO").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("FRECUENCIA_KM").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("VIDA_HISTORICA").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("VIDA_REFERENCIA").DataBodyRange.NumberFormat = "#,##0"
    lo.ListColumns("KM_RESTANTE").DataBodyRange.NumberFormat = "#,##0;[Red]-#,##0"
    lo.ListColumns("DIAS_ESTIMADOS").DataBodyRange.NumberFormat = "#,##0;[Red]-#,##0"
    lo.ListColumns("FECHA_ESTIMADA_POR_KM").DataBodyRange.NumberFormat = "dd/mm/yyyy"
    lo.ListColumns("INTERVALOS").DataBodyRange.NumberFormat = "#,##0"
    For Each cell In lo.ListColumns("CONDICION").DataBodyRange.Cells
        conditionText = CleanKey(cell.Value)
        cell.Font.Bold = True
        Select Case conditionText
            Case "NUEVO": cell.Font.Color = RGB(45, 105, 55)
            Case "REPARADO": cell.Font.Color = RGB(197, 84, 39)
            Case "DOBLE SALIDA, REVISAR": cell.Interior.Color = RGB(248, 218, 214): cell.Font.Color = RGB(180, 45, 28)
            Case "SIN IDENTIFICAR", "SIN REGISTRO": cell.Font.Color = RGB(90, 96, 96)
        End Select
    Next cell
    For Each cell In lo.ListColumns("ESTADO").DataBodyRange.Cells
        st = CleanKey(cell.Value)
        cell.Font.Bold = True
        Select Case st
            Case "VENCIDO": cell.Interior.Color = RGB(248, 218, 214): cell.Font.Color = RGB(180, 45, 28)
            Case "PROXIMO", "PRÓXIMO": cell.Interior.Color = RGB(252, 235, 216): cell.Font.Color = RGB(197, 84, 39)
            Case "VIGENTE": cell.Interior.Color = RGB(226, 240, 226): cell.Font.Color = RGB(45, 105, 55)
            Case "SIN REGISTRO": cell.Interior.Color = RGB(232, 235, 234): cell.Font.Color = RGB(90, 96, 96)
            Case "SIN REFERENCIA", "SIN FRECUENCIA": cell.Interior.Color = RGB(228, 237, 240): cell.Font.Color = RGB(80, 104, 113)
            Case "INOPERATIVO": cell.Interior.Color = RGB(210, 214, 213): cell.Font.Color = RGB(75, 78, 78)
        End Select
    Next cell
    With lo.Sort
        .SortFields.Clear
        .SortFields.Add Key:=lo.ListColumns("ESTADO").DataBodyRange, SortOn:=xlSortOnValues, Order:=xlAscending, CustomOrder:="Vencido,Proximo,Sin registro,Sin referencia,Vigente,Inoperativo"
        .SortFields.Add Key:=lo.ListColumns("KM_RESTANTE").DataBodyRange, SortOn:=xlSortOnValues, Order:=xlAscending
        .Header = xlYes
        .Apply
    End With
    On Error GoTo 0
End Sub


Private Sub UpdateFichaStateLegend(ByVal ws As Worksheet, ByVal vencidos As Long, ByVal proximos As Long, _
    ByVal vigentes As Long, ByVal sinRegistro As Long, ByVal sinReferencia As Long, ByVal inoperativos As Long)
    Dim labels As Variant, values As Variant, colors As Variant
    Dim total As Long, i As Long, rowOut As Long
    labels = Array("Vencidos", "Proximos", "Vigentes", "Sin registro", "Sin referencia", "Inoperativos")
    values = Array(vencidos, proximos, vigentes, sinRegistro, sinReferencia, inoperativos)
    colors = Array(RGB(180, 45, 28), RGB(215, 118, 44), RGB(83, 145, 91), RGB(176, 187, 187), RGB(120, 151, 162), RGB(120, 124, 124))
    total = vencidos + proximos + vigentes + sinRegistro + sinReferencia + inoperativos

    With ws.Range("E12:H19")
        .ClearContents
        .Interior.Color = RGB(255, 255, 255)
        .Font.Name = "Aptos"
        .Font.Size = 9
        .Borders.LineStyle = xlNone
    End With
    ws.Range("F12").Value = "Estado"
    ws.Range("G12").Value = "Padrones"
    ws.Range("H12").Value = "%"
    ws.Range("F12:H12").Font.Bold = True
    ws.Range("F12:H12").Font.Color = RGB(95, 101, 101)

    For i = 0 To 5
        rowOut = 13 + i
        ws.Cells(rowOut, 5).Value = ChrW(9632)
        ws.Cells(rowOut, 5).Font.Size = 14
        ws.Cells(rowOut, 5).Font.Color = colors(i)
        ws.Cells(rowOut, 5).HorizontalAlignment = xlLeft
        ws.Cells(rowOut, 6).Value = labels(i)
        ws.Cells(rowOut, 7).Value = values(i)
        If total > 0 Then ws.Cells(rowOut, 8).Value = CDbl(values(i)) / CDbl(total)
    Next i
    ws.Range("G13:G19").NumberFormat = "#,##0"
    ws.Range("H13:H19").NumberFormat = "0%"
    ws.Range("G13:H19").HorizontalAlignment = xlRight
    ws.Range("F19").Value = "Total"
    ws.Range("G19").Value = total
    If total > 0 Then ws.Range("H19").Value = 1
    ws.Range("F19:H19").Font.Bold = True
    ws.Range("F19:H19").Borders(xlEdgeTop).LineStyle = xlContinuous
    ws.Range("F19:H19").Borders(xlEdgeTop).Color = RGB(176, 187, 187)
End Sub


Private Sub AddFichaStateChart(ByVal ws As Worksheet)
    Dim co As ChartObject, lo As ListObject, s As Series, i As Long
    On Error Resume Next
    ws.ChartObjects("chtFichaDistribucion").Delete
    Set lo = ws.ListObjects("tblFCDistribucion")
    On Error GoTo 0
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Sub
    Set co = ws.ChartObjects.Add(ws.Range("A11").Left, ws.Range("A11").Top, ws.Range("A11:D23").Width, ws.Range("A11:D23").Height)
    co.Name = "chtFichaDistribucion"
    co.Chart.ChartType = xlDoughnut
    co.Chart.SeriesCollection.NewSeries
    Set s = co.Chart.SeriesCollection(1)
    s.XValues = lo.ListColumns("ESTADO").DataBodyRange
    s.Values = lo.ListColumns("PADRONES").DataBodyRange
    co.Chart.HasTitle = True
    co.Chart.ChartTitle.Text = "Distribucion por estado"
    co.Chart.HasLegend = False
    co.Chart.PlotVisibleOnly = False
    co.Chart.ChartArea.Format.Line.ForeColor.RGB = RGB(176, 187, 187)
    co.Chart.ChartArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
    On Error Resume Next
    s.HasDataLabels = False
    co.Chart.ChartGroups(1).DoughnutHoleSize = 62
    s.Format.Line.ForeColor.RGB = RGB(255, 255, 255)
    s.Format.Line.Weight = 1.25
    s.Points(1).Format.Fill.ForeColor.RGB = RGB(180, 45, 28)
    s.Points(2).Format.Fill.ForeColor.RGB = RGB(215, 118, 44)
    s.Points(3).Format.Fill.ForeColor.RGB = RGB(83, 145, 91)
    s.Points(4).Format.Fill.ForeColor.RGB = RGB(176, 187, 187)
    s.Points(5).Format.Fill.ForeColor.RGB = RGB(120, 151, 162)
    s.Points(6).Format.Fill.ForeColor.RGB = RGB(120, 124, 124)
    On Error GoTo 0
End Sub


Private Sub AddFichaRankingChart(ByVal ws As Worksheet)
    Dim co As ChartObject, lo As ListObject
    On Error Resume Next
    ws.ChartObjects("chtFichaRanking").Delete
    Set lo = ws.ListObjects("tblFCRanking")
    On Error GoTo 0
    If lo Is Nothing Or lo.DataBodyRange Is Nothing Then Exit Sub
    Set co = ws.ChartObjects.Add(ws.Range("J11").Left, ws.Range("J11").Top, ws.Range("J11:R23").Width, ws.Range("J11:R23").Height)
    co.Name = "chtFichaRanking"
    co.Chart.ChartType = xlBarClustered
    co.Chart.SeriesCollection.NewSeries
    With co.Chart.SeriesCollection(1)
        .Name = "KM restante"
        .XValues = lo.ListColumns("PADRON").DataBodyRange
        .Values = lo.ListColumns("KM_RESTANTE").DataBodyRange
        .Format.Fill.ForeColor.RGB = RGB(180, 45, 28)
        .Format.Line.ForeColor.RGB = RGB(180, 45, 28)
        On Error Resume Next
        .ApplyDataLabels
        .DataLabels.NumberFormat = "#,##0 km"
        On Error GoTo 0
    End With
    co.Chart.HasTitle = True
    co.Chart.ChartTitle.Text = "Padrones con mayor vencimiento"
    co.Chart.HasLegend = False
    co.Chart.PlotVisibleOnly = False
    co.Chart.ChartArea.Format.Line.ForeColor.RGB = RGB(176, 187, 187)
    co.Chart.ChartArea.Format.Fill.ForeColor.RGB = RGB(255, 255, 255)
    On Error Resume Next
    co.Chart.Axes(xlCategory).ReversePlotOrder = True
    co.Chart.Axes(xlCategory).TickLabels.Font.Size = 8
    co.Chart.Axes(xlValue).TickLabels.Font.Size = 8
    On Error GoTo 0
End Sub


Public Sub AllinPreventivos_FiltrarPadron()
    Dim ws As Worksheet, lo As ListObject
    Dim selectedPadron As String, fieldIndex As Long

    On Error GoTo Handler
    Set ws = ThisWorkbook.Worksheets("Seguimiento Padron")
    Set lo = ws.ListObjects("tblPrevProximoDetalle")
    selectedPadron = Trim$(CStr(ws.Range("B4").Value))

    If lo.AutoFilter.FilterMode Then lo.AutoFilter.ShowAllData
    If Len(selectedPadron) = 0 Or UCase$(selectedPadron) = "TODOS" Then
        ApplyVisualProfileSafe "PREVENTIVOS"
        Exit Sub
    End If

    fieldIndex = lo.ListColumns("PADRON").Index
    lo.Range.AutoFilter Field:=fieldIndex, Criteria1:=selectedPadron
    ApplyVisualProfileSafe "PREVENTIVOS"
    Exit Sub

Handler:
    MsgBox "No se pudo filtrar el seguimiento por padron." & vbCrLf & Err.Description, _
           vbExclamation, "Seguimiento Preventivos"
End Sub


Public Sub AllinPreventivos_MostrarTodosPadrones()
    Dim ws As Worksheet, lo As ListObject

    On Error GoTo Handler
    Set ws = ThisWorkbook.Worksheets("Seguimiento Padron")
    Set lo = ws.ListObjects("tblPrevProximoDetalle")
    ws.Range("B4").Value = "TODOS"
    If lo.AutoFilter.FilterMode Then lo.AutoFilter.ShowAllData
    ApplyVisualProfileSafe "PREVENTIVOS"
    Exit Sub

Handler:
    MsgBox "No se pudo restablecer el seguimiento por padron." & vbCrLf & Err.Description, _
           vbExclamation, "Seguimiento Preventivos"
End Sub


Private Function HeaderIndex(ByVal headerValues As Variant, ByVal headerName As String) As Long
    Dim j As Long
    For j = 1 To UBound(headerValues, 2)
        If UCase$(Trim$(CStr(headerValues(1, j)))) = UCase$(headerName) Then
            HeaderIndex = j
            Exit Function
        End If
    Next j
    Err.Raise 5, , "No se encontro la columna " & headerName
End Function


' Reaplica únicamente la presentación después de que una macro funcional
' haya reconstruido sus resultados. Los errores visuales no deben invalidar
' los cálculos ni dejar deshabilitados los eventos de Excel.
Private Sub ApplyVisualProfileSafe(ByVal profileName As String)
    Dim macroName As String
    On Error Resume Next
    Select Case UCase$(Trim$(profileName))
        Case "FICHA"
            macroName = "Visual_Ficha_Apply"
        Case "ANALISIS"
            macroName = "Visual_Analisis_Apply"
        Case "PREVENTIVOS"
            macroName = "Visual_Preventivos_Apply"
        Case "PROYECCION"
            macroName = "Visual_Proyeccion_Apply"
    End Select
    If Len(macroName) > 0 Then Application.Run "'" & ThisWorkbook.Name & "'!" & macroName
    Err.Clear
    On Error GoTo 0
End Sub

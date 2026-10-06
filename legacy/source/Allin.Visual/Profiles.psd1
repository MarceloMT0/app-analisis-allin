@{
    FICHA = @{
        FileName = 'Ficha Repuestos.xlsm'
        ActiveSheet = 'Ficha Preventivo'
        VisibleSheets = @('Ficha Preventivo', 'Ficha Componente', 'Salidas', 'Pendientes de Clasificar')
        UiSheets = @('Ficha Preventivo', 'Ficha Componente')
        RequiredSheets = @('Ficha Preventivo', 'Ficha Componente', 'Salidas', 'Pendientes de Clasificar', 'UI Listas')
        ResetMacros = @('AllinFicha_LimpiarFiltros')
        VisualMacro = 'Visual_Ficha_Apply'
        VisualModules = @('modAllinVisualShared.bas', 'modAllinVisualFicha.bas')
        LayoutVersion = '1.0.1'
        MinimumTables = 10
        MinimumCharts = 2
    }
    ANALISIS = @{
        FileName = 'Analisis Repuestos.xlsm'
        ActiveSheet = 'Analisis General'
        VisibleSheets = @('Analisis General', 'Analisis Componentes', 'Salidas Repetidas')
        UiSheets = @('Analisis General', 'Analisis Componentes', 'Salidas Repetidas', 'Detalle Analisis')
        RequiredSheets = @('Analisis General', 'Analisis Componentes', 'Salidas Repetidas', 'Detalle Analisis', 'UI Listas')
        ResetMacros = @('AllinGeneral_LimpiarFiltros', 'AllinSalidasRepetidas_LimpiarFiltros')
        VisualMacro = 'Visual_Analisis_Apply'
        VisualModules = @('modAllinVisualShared.bas', 'modAllinVisualAnalisis.bas')
        LayoutVersion = '1.4.3'
        MinimumTables = 20
        MinimumCharts = 6
    }
    PREVENTIVOS = @{
        FileName = 'Seguimiento Preventivos.xlsm'
        ActiveSheet = 'Resumen Preventivos'
        VisibleSheets = @('Resumen Preventivos', 'Seguimiento Padron', 'Seguimiento Familia', 'Historial Preventivos', 'Pendientes Verificacion')
        UiSheets = @('Resumen Preventivos', 'Seguimiento Padron', 'Seguimiento Familia')
        RequiredSheets = @('Resumen Preventivos', 'Seguimiento Padron', 'Seguimiento Familia', 'Historial Preventivos', 'Pendientes Verificacion')
        ResetMacros = @('AllinPreventivos_MostrarTodosPadrones')
        VisualMacro = 'Visual_Preventivos_Apply'
        VisualModules = @('modAllinVisualShared.bas', 'modAllinVisualPreventivos.bas')
        LayoutVersion = '1.0.1'
        MinimumTables = 5
        MinimumCharts = 0
    }
    PROYECCION = @{
        FileName = 'Proyeccion Repuestos.xlsm'
        ActiveSheet = 'Consulta Proyeccion'
        VisibleSheets = @('Consulta Proyeccion', 'Demanda Componentes', 'Detalle Codigos', 'Preventivos Proyectados', 'Demanda Historica', 'Calidad y Exclusiones', 'Metodologia')
        UiSheets = @('Consulta Proyeccion')
        RequiredSheets = @('Consulta Proyeccion', 'Demanda Componentes', 'Detalle Codigos', 'Preventivos Proyectados', 'Demanda Historica', 'Calidad y Exclusiones', 'Metodologia', 'UI Listas')
        ResetMacros = @('AllinProyeccion_Limpiar')
        VisualMacro = 'Visual_Proyeccion_Apply'
        VisualModules = @('modAllinVisualShared.bas', 'modAllinVisualProyeccion.bas')
        LayoutVersion = '1.0.1'
        MinimumTables = 10
        MinimumCharts = 5
    }
}

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SourceTableSpec:
    alias: str
    file_name: str
    table_name: str
    required_columns: tuple[str, ...]


PREVENTIVOS_SOURCE_SPECS = (
    SourceTableSpec(
        "Flota",
        "BD_Flota_Allin.xlsx",
        "tblBDFlotaAllin",
        ("PADRON", "PLACA", "STATUS", "FAMILIA_BUS"),
    ),
    SourceTableSpec(
        "Kilometraje",
        "BD_Kilometraje_Allin.xlsx",
        "tblBDKilometrajeAllin",
        ("FECHA", "PADRON", "RECORRIDO"),
    ),
    SourceTableSpec(
        "Salidas",
        "BD_SalidasERP.xlsx",
        "tblBDSalidasERP",
        (
            "Fecha Movimiento",
            "Orden Mantenimiento",
            "Codigo Producto",
            "Descripcion",
            "Cantidad",
            "Padron",
        ),
    ),
    SourceTableSpec(
        "Maestro",
        "BD_Maestro_Componentes.xlsx",
        "tblBDMaestroComponentes",
        (
            "Codigo Producto",
            "Componente Controlado",
            "Sistema",
            "Frecuencia Km",
            "Cantidad Minima Cambio",
            "Activo en Ficha",
            "GrupoComponente",
            "EXPANDE_GRUPO",
        ),
    ),
    SourceTableSpec(
        "PlanComponentes",
        "BD_Plan_Componentes_Familia.xlsx",
        "tblDetalleComponentesMP",
        ("FAMILIA", "CODIGO_PRODUCTO", "TIPOS_ACTIVIDAD", "ACTIVO_PLAN", "FRECUENCIA_KM"),
    ),
    SourceTableSpec(
        "PlanSecuencia",
        "BD_Plan_Componentes_Familia.xlsx",
        "tblSecuenciaMPFamilia",
        ("FAMILIA", "MP_ACTUAL", "MP_SIGUIENTE_BASE", "INTERVALO_KM", "ACTIVO"),
    ),
    SourceTableSpec(
        "PlanEspeciales",
        "BD_Plan_Componentes_Familia.xlsx",
        "tblEspecialesMPFamilia",
        (
            "FAMILIA",
            "MP_BASE",
            "MP_ESPECIAL",
            "KM_HITO_ESPECIAL",
            "MULTIPLO_REPETICION_KM",
            "TOLERANCIA_KM",
            "ACTIVO",
        ),
    ),
    SourceTableSpec(
        "PlanEngrase",
        "BD_Plan_Componentes_Familia.xlsx",
        "tblPlanEngraseFamilia",
        ("FAMILIA", "FRECUENCIA_KM", "ACTIVO"),
    ),
    SourceTableSpec(
        "HistoricoPreventivo",
        "BD_Historico_Preventivo_Allin.xlsx",
        "tblBDHistoricoPreventivoAllin",
        ("PADRON", "FECHA_PREVENTIVO", "TIPO_PREVENTIVO"),
    ),
    SourceTableSpec(
        "Parametros",
        "Parametros.xlsx",
        "tblParametros",
        ("Parametro", "Valor", "Tipo"),
    ),
)

PILOT_SOURCE_FILENAMES = tuple(
    dict.fromkeys(source.file_name for source in PREVENTIVOS_SOURCE_SPECS)
)

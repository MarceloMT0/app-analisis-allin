# Sistema XLSM actual

## Ubicacion de referencia

La ubicacion externa del sistema vigente se indica con `ALLIN_LEGACY_ROOT` en el `.env`
privado. Debe tratarse como referencia de solo lectura desde la nueva aplicacion. La
fotografia seleccionada del codigo se conserva en [`legacy/`](../../legacy/README.md).

## Productos

| Perfil | Archivo publicado | Hoja inicial |
|---|---|---|
| FICHA | `Ficha Repuestos.xlsm` | `Ficha Preventivo` |
| ANALISIS | `Analisis Repuestos.xlsm` | `Analisis General` |
| PREVENTIVOS | `Seguimiento Preventivos.xlsm` | `Resumen Preventivos` |
| PROYECCION | `Proyeccion Repuestos.xlsm` | `Consulta Proyeccion` |

## Flujo vigente

```text
Fuentes Excel centrales
-> Python lee, normaliza y calcula
-> XLSX/XLSM recibe tablas y caches
-> VBA funcional filtra, agrega y reconstruye vistas
-> VBA visual aplica presentacion
-> PowerShell valida, respalda y publica
```

## Fuentes de verdad

| Responsabilidad | Fuente legacy |
|---|---|
| Calculo y tablas tecnicas | `crear_ficha_local_v1.py` |
| Filtros y comportamiento visible | `modAllinV5Final_latest.bas` |
| Presentacion | `VBA_Visual/modAllinVisual*.bas` |
| Orquestacion de recalculo | `Actualizar_Ficha_Allin.ps1` |
| Orquestacion exclusivamente visual | `Actualizar_Visual_Allin.ps1` |
| Registro visual | `Allin.Visual/Profiles.psd1` |
| Pruebas permanentes | `Sistema_Allin/Tests` |

La fotografia seleccionada de estas fuentes se encuentra en `legacy/`. No debe evolucionar: sirve para rastrear de donde se extrajo cada contrato.

## Modos actuales

- `FICHA`
- `ANALISIS`
- `PREVENTIVOS`
- `PROYECCION`
- `COMPLETO`

Los modos parciales leen y calculan solamente las dependencias del perfil. La nueva aplicacion debe conservar la misma disciplina y no recalcular todos los dominios por una consulta o cambio aislado.

## Responsabilidad durante la transicion

Excel permanece como producto operativo. La web puede importar las mismas fuentes y comparar resultados, pero no se convierte en fuente de verdad por existir una pantalla equivalente. El traspaso debe aprobarse por dominio y contrato.

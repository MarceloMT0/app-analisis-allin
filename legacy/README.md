# Fotografia legacy de referencia

Esta carpeta contiene solo los archivos canónicos necesarios para entender y probar la extraccion del sistema XLSM. No contiene libros, bases, respaldos, temporales ni accesos directos.

## Contenido

- `source/crear_ficha_local_v1.py`: calculos y tablas tecnicas.
- `source/modAllinV5Final_latest.bas`: filtros y comportamiento funcional de vistas.
- `source/Actualizar_Ficha_Allin.ps1`: orquestacion de recalculo y publicacion.
- `source/Actualizar_Visual_Allin.ps1`: orquestacion visual.
- `source/Allin.Visual/`: registro y modulo visual PowerShell.
- `source/VBA_Visual/`: lenguaje visual por perfil.
- `tests/`: pruebas legacy seleccionadas.
- `validators/`: validadores de integridad utiles para paridad.
- `SHA256SUMS.txt`: identidad exacta de cada archivo copiado.

## Reglas

- Solo lectura: las nuevas reglas se desarrollan en `packages/allin_core` y sus pruebas.
- No importar estos archivos como un paquete de produccion sin extraer responsabilidades.
- No copiar rutas, COM o publicacion XLSM a la nueva arquitectura salvo que exista un adaptador transitorio justificado.
- Si cambia el sistema XLSM original, crear deliberadamente una nueva fotografia y revisar los contratos; no sobrescribir esta sin registrar el motivo.

La ubicacion viva del sistema actual se define mediante `ALLIN_LEGACY_ROOT`.


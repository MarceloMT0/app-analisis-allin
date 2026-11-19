# Control de seguimiento en la configuración del componente

Fecha: 2026-11-17. Ampliación autorizada de DEC-089.
Estado: implementado y verificado. Ver [informe](../../reviews/component-tracking-control-2026-11-17.md).

Añadir «Controlar en Ficha» en la configuración existente de Catálogo. Conserva
superficies, controles y espaciados actuales. Ofrece Sí/No y restaurar el valor
importado; muestra el ámbito Ficha, Estado de piezas y Comparar críticos.

Se necesita una columna booleana nullable `ficha_tracking` en
`operation_component_workspace`, mediante migración aditiva 0041. `NULL` conserva
el valor del Maestro, sin modificar fuentes. La identidad pertenece al sujeto
componente/sistema exactos y comparte versión, auditoría y permisos del workspace.
La operación es independiente de los estados de uso de los códigos.

El worker congela la configuración en su instantánea existente. Aplica el control
solo al documento publicado de Ficha; mantiene las hojas base que alimentan
líquidos y demanda histórica. No filtra Análisis ni modifica planes o Proyección.
Guardar encola Preventivos por el mecanismo existente; las publicaciones anteriores
conservan su contenido. No se cambiarán selecciones reales sin indicación del usuario.

Verificar herencia, valores explícitos, concurrencia, auditoría, idempotencia,
permisos, ámbitos exactos, recálculo y separación respecto de uso/analítica/demanda.
Revisar UI con API interceptada y lectura real; Ruff, Alembic, build y formato.

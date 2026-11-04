# DEC-071: excepciones técnicas de frecuencia por variante

Estado: aceptada e implementada (2026-10-27).

Productos y uso es el único editor de la estructura: nombre/sistema del componente,
variantes, códigos y compatibilidad. Frecuencias replica el HTML v12: frecuencia general,
variantes apiladas y excepciones técnicas dentro de cada variante. No hay subvariantes.
Una excepción tiene condiciones y kilometraje, sin nombre ni clasificación adicional.

El orden es excepción coincidente > variante > general > respaldo anterior. Las
características se unen con Y; varios valores de una característica, con O. Se rechazan
reglas superpuestas y condiciones que contradigan todas las alternativas de compatibilidad
de la variante. Los datos desconocidos que podrían cambiar la frecuencia dejan pendiente
el resultado. Una condición conocida falsa descarta la excepción aunque falte otro dato.
No hay prioridad manual. La frecuencia no concede compatibilidad ni cambia secuencias MP.

Usar general quita solo la frecuencia propia de la variante, conservando sus excepciones.
Eliminar una excepción vuelve a heredar. Eliminar una variante retira sus excepciones y
conserva los códigos en el componente; mover un código cambia las reglas que lo alcanzan.

0030 añade `frequency_exceptions` JSONB al workspace existente, por ID estable de variante.
Cada regla tiene UUID, condiciones del catálogo técnico y `frequency_km`. El guardado
valida versión del workspace, versión/pertenencia de variante y condiciones, y audita y
encola cálculo preventivo en una transacción. La migración no carga datos de ejemplo.

Los antiguos ajustes por código no se borran ni convierten automáticamente. Conservan su
precedencia anterior cuando no coincide una excepción técnica. Un apartado secundario
permite consultarlos y restaurar su herencia; el editor nuevo no crea otros. Se mantiene
la API anterior como adaptador de transición. Sin ajustes antiguos, la jerarquía nueva
es exactamente excepción > variante > general.

`allin_core.component_workspace` comparte evaluación entre simulación y worker. El
adaptador prepara bases por código y resultados técnicos por (padrón, código).
`component-progress-v5` alimenta Ficha, paquetes y Proyección. Los controles y el análisis
actual usan la misma selección por vehículo; los hechos/publicaciones históricos no
cambian. El manifiesto captura reglas, perfiles efectivos y frecuencias utilizadas.
Las firmas de fases incluyen esos resultados y conservan los orígenes reutilizados.

Corregir/restaurar datos técnicos o alias encola también cálculo preventivo si existen
excepciones. Se mantiene la publicación anterior hasta completar el trabajo. La simulación
es de solo lectura, versionada, por código y paginada (25, máximo 100); usa el mismo
respaldo anterior que la configuración. El cliente no muestra vistas previas cuyo borrador
o versiones cambiaron. HTTP 409 conserva el formulario; los guardados no se reintentan.

Verificación: núcleo, API, progreso por padrón, migración aditiva, alembic check y pruebas
de interfaz en escritorio/móvil cubren herencia, restauración, condiciones conjuntas,
desconocidos, solapamientos, versiones y conservación de configuraciones previas.

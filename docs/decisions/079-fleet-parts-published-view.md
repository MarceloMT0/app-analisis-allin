# DEC-079: Estado de piezas sobre una publicación fija

Fecha: 2026-11-04. Estado: aprobada al autorizar la implementación de Estado de piezas.

Flota → Estado de piezas presenta la consulta publicada por componente/sistema y por
bus. Reúne búsqueda de componente o código, estados, último registro, kilómetros,
porcentaje de recorrido y kilómetros restantes, con evidencia y enlaces canónicos.
La consulta conserva los resultados y las reglas del núcleo. Los porcentajes comparan
recorrido con frecuencia; una salida ERP no acredita instalación física.

El índice y el detalle admiten `calculation_id` opcional para fijar el mismo resultado
preventivo publicado. La omisión conserva la lectura de la última publicación. Se
rechazan identificadores inexistentes, fallidos o de otro tipo de cálculo. La web
fija la publicación recibida en URL y mantiene esa fuente al buscar, filtrar, paginar
y abrir evidencia. Al detectar otra, ofrece actualización explícita.

`GET /ficha/componentes?search_codes=true` incorpora códigos al buscador. Filtra antes
de contar y paginar mediante `allin_core.text_search`, conservando `*` y los filtros
exactos. Devuelve `matched_codes` por identidad y `code_search_available` en metadatos.
La lectura prepara un índice pequeño a partir de resúmenes y opciones publicados,
con caché acotada a dos publicaciones. No descarga todas las fichas a React, no lee
Salidas ERP por consulta y no realiza una consulta por vehículo. La ruta anterior
sin `search_codes` conserva su lector existente. Publicaciones antiguas conservan
su adaptador; la UI distingue si falta la representación de usos exactos por código.

El filtro de código conserva el último uso y reemplazo exactos. Su duración se muestra
separada del recorrido y estado actuales del componente. No se calcula un porcentaje
para ese intervalo con la frecuencia actual. Sin frecuencia o evidencia válida se
muestran las ausencias del resultado, sin porcentajes ficticios.

La evidencia reutiliza los componentes existentes, extraídos a `ComponentEvidence`.
En Estado de piezas se abre en modo de consulta; la Ficha anterior conserva sus
operaciones. Las reglas del producto se editan desde Catálogo y la ficha de un bus
mantiene su URL canónica. Un retorno interno validado conserva publicación, filtros,
página y evidencia tras recargar; no se recuerda como filtro del menú.

Ampliación autorizada el 2026-11-05: debajo de la evidencia se consultan las cinco
salidas netas más recientes del componente/sistema y bus, incluso de otros códigos.
El lector acotado reutiliza `DerivedAnalysisMovement` y el origen inmutable de
`analysis` referenciado por la publicación preventiva visible. No consulta fuentes
ERP completas, no se filtra por el código seleccionado, no recalcula ni interpreta
esas salidas como cambios. Vacío se omite y los fallos permiten reintentar. Se
conservan los índices y esquema existentes.

No cambian tablas, frecuencias, clasificaciones, cálculos, fuentes, auditorías ni
publicaciones históricas. No se encolan recálculos ni se crean movimientos. Esta es
una entrega parcial de la etapa 5, adelantada por el usuario: Catálogos técnicos y
los otros recorridos pendientes del plan conservan su estado.

Ver [entrega y comprobaciones](../reviews/fleet-parts-2026-11-04.md).

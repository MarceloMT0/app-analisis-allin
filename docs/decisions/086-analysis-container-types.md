# DEC-086: contenedores intercambiables del Panel de análisis

Fecha: 2026-11-12. Estado: implementada.

El usuario aprueba cuatro tipos de contenedor: Indicadores, Gráficos, Tablas y
matrices, y Cronologías y calendarios. Gráficos conserva un único contenedor y
organiza su selector en Comparación, Evolución, Composición y cobertura,
Distribución y Relación. Se reutilizan las categorías y visualizaciones del
catálogo vigente; no se añaden cifras ni lectores de negocio.

Cada cabecera permite Cambiar contenido dentro del mismo tipo. Cambiar tipo es
una acción explícita con vista previa. Personalizar abre un borrador vacío.
Editar distribución parte de las tarjetas visibles. Ambos usan un único botón
**+ Añadir contenido** para abrir el selector de los cuatro tipos. No se duplican
contenidos ya visibles ni se crean espacios vacíos persistidos.

El reemplazo mantiene coordenadas, tamaño y huecos del diseño existente. Cuando
el mínimo del nuevo contenido exige más espacio, el selector lo avisa antes de
aplicar: amplía el contenedor y desplaza hacia abajo únicamente a sus vecinos en
colisión. Conserva los límites de doce columnas y no compacta el resto del diseño.

Se mantienen publicación y filtros globales. Los filtros locales se transfieren
solo cuando el nuevo contenido admite su significado y control: componente y
sistema exactos, condiciones, horizonte y demás campos compatibles. Estados de
dominios distintos, identidades de casos de otra fuente y unidades de distinta
base no se reinterpretan. La vista previa enumera los campos conservados y los
retirados; la página del contenido nuevo comienza al inicio. Un alcance inválido
impide aplicar en lugar de ampliar silenciosamente la consulta.

En consulta, Aplicar guarda la distribución en este navegador. Si el almacenamiento
falla, conserva el estado anterior y ofrece aplicar solo durante la sesión.
En edición, tanto el reemplazo como sus filtros quedan en el borrador:
Guardar los confirma juntos y Cancelar recupera el estado original. Las métricas
y preferencias propias de cada contenido conservan su contrato existente.

El tipo se deriva del catálogo. Se mantiene sin migración el formato
`allin.analysis.layout.v1` y sus identificadores existentes. Buscar admite `*`
según DEC-075; elegir opciones no solicita sus datos. El selector se carga de
forma diferida. Las categorías se navegan a la izquierda (desplegable en móvil)
y solo la categoría activa monta sus opciones. El detalle de la selección está
a la derecha en escritorio y debajo de la lista en móvil, con una miniatura
hecha con datos de ejemplo locales. **Mayor número de salidas** admite seis variantes en **Ver por** y aplica el identificador existente
elegido. La búsqueda cruza categorías y conserva conteos por contenido del catálogo.
Cada ID tiene una explicación breve mantenida en el catálogo de textos del
selector, con cobertura comprobada en las pruebas del panel.
Solo el contenido aplicado activa sus lectores; la animación de retirada no conserva lectores
obsoletos. No cambian esquema, reglas, resultados publicados ni datos operativos.

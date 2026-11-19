# DEC-075: Comodín de texto en todos los buscadores

Estado: aprobado por solicitud del usuario el 2026-11-04; implementación local.

Todos los buscadores de texto de la aplicación, incluidos los desplegables y las
vistas futuras, admiten `*` como cero o más caracteres. Los fragmentos conservan su
orden. Sin asterisco inicial o final, ese extremo queda fijado al campo consultado:
`0108*` busca prefijos, `*.N` sufijos y `*aceite*motor*` fragmentos en cualquier posición.
Varios asteriscos consecutivos equivalen a uno. `~*` busca un asterisco literal y
`~~` una tilde literal. `%`, `_`, `?` y operadores de expresiones regulares son literales.

Sin comodín se conserva el comportamiento de cada consulta: texto contenido o
padrón exacto donde ya era exacto. Los desplegables mantienen búsqueda sin tildes
y palabras en cualquier orden cuando no hay comodines; con `*` el orden sí cuenta.
Buscar solo `*` equivale a no restringir el texto, conservando los demás filtros.
Un patrón se aplica a los campos consultables de la vista; no habilita consultas
por campos nuevos ni cambia las opciones seleccionadas.

La autoridad del contrato está en `allin_core.text_search`. Persistencia transforma
el patrón en parámetros LIKE escapados y aplica el filtro antes del conteo y de
la paginación; las consultas preparadas y sus alternativas conservan equivalencia.
React usa el adaptador de presentación `apps/web/src/textSearch.ts` para las listas
ya cargadas. Ambos adaptadores se comprueban con los mismos casos de
`tests/fixtures/text-search.json`; no se admiten regex del usuario ni se descargan
listas completas para filtrar páginas en el navegador.

Se incluye Catálogo, mesa de componentes, Flota/Ficha, Preventivos/Programación,
Proyección/Previsión, Alertas, búsqueda de padrón en trabajos, actividades de planes
y buscadores de opciones de todas las áreas. Los criterios exactos de Análisis,
históricos y líquidos conservan sus valores; sus desplegables incorporan el comodín.

Los nombres, códigos y padrones que se guardan en formularios siguen siendo valores
exactos. Las palabras clave operativas de asociación de componentes ya tenían su
propio contrato de patrones; esta decisión no modifica esas reglas, las simulaciones,
el cálculo, los datos ni el esquema. No se actualiza oficina ni otra instalación.

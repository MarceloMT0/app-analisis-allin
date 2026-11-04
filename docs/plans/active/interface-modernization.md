# Plan de mejora visual de appAllin

Fecha: 2026-10-01. Estado: implementado y verificado localmente. Dirección elegida por el usuario: evolución sobria, más pulida y moderna, manteniendo la identidad Allin.

El objetivo es que las pantallas se lean con menos esfuerzo, tengan una apariencia coherente y aprovechen mejor el espacio. Se conserva la jerarquía implementada de Inicio, módulo, consulta y detalle. La modernización se apoya en tipografía, proporciones, superficies y estados de interacción compartidos.

La revisión se basa en los estilos y componentes actuales, el contrato de navegación y las capturas recientes de Inicio y Ficha en escritorio y móvil. Las propuestas para los demás módulos se apoyan en su código y deberán contrastarse con sus pantallas durante el piloto. No hay mediciones de uso ni pruebas visuales con usuarios que permitan prometer mejoras cuantificadas.

**Problemas que orientan el trabajo**

- La interfaz distingue muchos bloques mediante bordes, fondos y recuadros anidados. El contenido principal y sus controles compiten por atención.
- Tablas, etiquetas y textos secundarios utilizan con frecuencia tamaños de 11 a 13 px. Se necesita una jerarquía más legible que siga permitiendo comparar datos.
- Filtros, contadores y resúmenes tienen variantes visuales por módulo. La misma interacción puede verse diferente según la pantalla.
- En la captura móvil de Ficha, cabecera, navegación y filtros ocupan casi toda la primera pantalla; el encabezado de la tabla aparece cerca del borde inferior.
- Algunas vistas repiten título y explicación dentro de una cabecera global y otra interna.
- La hoja de estilos conserva reglas de navegación anterior y numerosas variantes locales. Unificar los patrones requiere revisar su uso y la cascada de CSS.

**Dirección visual propuesta**

| Elemento | Decisión de diseño |
| --- | --- |
| Identidad | Conservar logotipo y naranja Allin. Usar el acento para la selección activa y la acción principal. |
| Superficies | Fondo neutro muy claro, contenido blanco y separación principalmente mediante espacio. Borde suave para límites útiles; sombra discreta en menús y diálogos. |
| Tipografía | Mantener una familia de sistema coherente. Punto de partida: títulos de 28–32 px, subtítulos de 18–20 px y datos/controles de 14 px; comprobar densidad con contenido real. |
| Espaciado | Escala común de 4, 8, 12, 16, 24 y 32 px. Espacio amplio entre grupos y menor entre datos relacionados. |
| Formas | Radios moderados: aproximadamente 8 px en controles y 12 px en superficies y diálogos. |
| Estados | Texto y color con significado constante. Distinguir advertencias, vencimientos y selección de navegación. |
| Iconos | Continuar con Lucide, con tamaños y grosor consistentes. Etiquetas visibles en las acciones que lo necesitan. |
| Movimiento | Transiciones breves de foco, selección y apertura; respetar la preferencia de movimiento reducido. |

Los valores son una base para el piloto. El contraste, la lectura de nombres largos y la densidad de las tablas decidirán sus ajustes finales.

**1. Definir y probar el patrón en Ficha**

Preparar una propuesta aislada, con datos ficticios, de tres superficies: lista de vehículos, ficha de un vehículo y detalle de componente. Incluir escritorio y móvil. Estas pantallas reúnen navegación, búsqueda, multiselección, tablas, estados, agrupaciones y diálogos.

En la lista, reunir búsqueda, filtros y cantidad de resultados en una zona compacta. En móvil, mostrar búsqueda y un botón Filtros con el número de condiciones activas; su panel debe permitir editar todas las selecciones, cerrarse con teclado y devolver el foco. La lista conservará un resumen de los filtros activos, eliminables individualmente, y Limpiar filtros cuando corresponda.

En el detalle, dar prioridad a identidad, estado y datos relevantes. Agrupar la evidencia secundaria mediante títulos y espaciado, reduciendo recuadros dentro de otros recuadros. Conservar el significado de frecuencia, recorrido y último registro.

Resultado: una referencia concreta para revisar la dirección visual antes de extenderla a los cinco módulos. La siguiente implementación debería comenzar por este piloto, conforme al trabajo aislado previsto en DEC-025.

**2. Crear la base visual compartida**

Una vez revisado el piloto, centralizar colores, tamaños, espaciado, radios, alturas y sombras en variables CSS. Definir patrones reutilizables para cabecera de página, barra de consulta, filtros activos, resumen de indicadores, estado, tabla, mensaje vacío y diálogo.

Reutilizar `MultiSelectFilter`, `Modal`, `Badge`, `Empty` y `ErrorBox`, ampliándolos donde haga falta. Una barra de filtros compartida debe presentar los controles que recibe; cada módulo conserva su estado de consulta y sus llamadas actuales.

Revisar selectores de pestañas y modos anteriores antes de retirarlos. Migrar estilos por patrón y módulo, comprobando la cascada en cada paso. La primera entrega puede resolverse con las dependencias actuales de React, Radix y Lucide.

Resultado: una base visual que evite volver a diseñar botones, filtros o indicadores en cada pantalla.

**3. Aplicar el lenguaje visual por módulo**

| Orden | Pantallas | Cambios principales |
| --- | --- | --- |
| Primero | Inicio y contenedor común | Pulir proporciones del selector, estado activo del menú, ruta de ubicación y cabecera. Compactar los controles móviles y evitar títulos repetidos. |
| Piloto | Ficha | Unificar listas y filtros; hacer más claras las agrupaciones por sistema; simplificar la presentación del detalle y la comparación crítica. |
| Después | Preventivos | Dar más peso al estado y al próximo mantenimiento; aligerar los resúmenes del lote; unificar alertas, detalle y formularios. |
| Después | Componentes | Mejorar lectura de códigos y descripciones; separar con claridad los campos relacionados del editor; homogeneizar planes, detalle de actividad e historial. |
| Después | Análisis | Unificar tarjetas de indicadores, paleta y tipografía de gráficos; mejorar leyendas, cifras, periodos y filtros; evitar cabeceras redundantes. |
| Después | Proyección | Aplicar los mismos indicadores y tablas; mantener visible el alcance de demanda del lote y vehículos filtrados. |

Los cinco módulos mantienen funciones, estados y navegación definidos en el [contrato de navegación](../../reference/navigation.md). Los cambios de presentación deben conservar filtros múltiples, paginación, enlaces directos, recarga y regreso con contexto.

**4. Pulir interacciones y adaptación móvil**

Establecer una respuesta consistente al pasar el cursor, enfocar, seleccionar y esperar datos. Al actualizar una consulta, conservar el espacio de los resultados y mostrar progreso sin saltos de distribución. Los mensajes de error deben quedar junto a la tarea y mantener disponibles sus acciones de recuperación.

Revisar tablas con nombres largos, estados múltiples y muchas columnas. Conservar la comparación tabular donde sea necesaria; en móvil, priorizar las columnas esenciales y ofrecer acceso claro al detalle completo. Cuando una tabla necesite desplazamiento horizontal, contenerlo dentro de ella.

En formularios extensos, mantener identificable la acción de guardar y la de cancelar durante el desplazamiento. Comprobar que el teclado móvil y las barras de acciones no tapen campos, errores ni controles.

**5. Validar y desplegar por etapas**

Comparar el piloto y cada módulo migrado con su captura anterior usando los mismos datos y tamaño de pantalla. Cubrir 390 px, un ancho intermedio y escritorio; incluir filtros abiertos, estados vacíos, carga, error, detalles y formularios.

Criterios de aceptación:

- La ruta, el título y la acción principal permiten reconocer la tarea actual.
- El contenido esencial conserva legibilidad y jerarquía con nombres largos y datos faltantes.
- En móvil, la búsqueda, el acceso a filtros y el inicio de los resultados aparecen antes que en la referencia actual de Ficha.
- Los filtros activos se reconocen con el panel cerrado y se pueden quitar sin perder otras selecciones.
- Los estados se distinguen por texto además de color; foco y contraste son legibles.
- Teclado, Escape, retorno del foco, desplazamiento y zoom al 200 % permiten completar las tareas.
- La página no presenta desbordamiento horizontal; las tablas que lo requieren tienen desplazamiento propio.
- Se mantienen enlaces directos, recarga, Atrás/Adelante y recuperación de filtros y paginación.
- Guardar, cancelar, errores y confirmaciones conservan el comportamiento operativo existente.

Ejecutar las pruebas de navegador pertinentes, `npm run build` y `npm run format:check` en la integración. Añadir pruebas solamente para los cambios de interacción, como el panel móvil de filtros y su recuperación de foco. Comprobar con datos locales en modo de consulta cuando sea necesario y mantener sus capturas fuera de Git. Si una implementación futura modifica contratos o esquema, aplicar las verificaciones correspondientes del proyecto.

**Alcance técnico y entrega**

El trabajo se concentra en `apps/web/src/styles.css`, los componentes comunes, `App.tsx` y las vistas de los módulos. Los cambios se organizarán por base visual, piloto y módulo para poder revisar o revertir una etapa de forma independiente. La documentación de uso se actualizará únicamente cuando cambie una interacción visible.

La implementación aplica la dirección visual a Inicio y los cinco módulos. La base compartida se documenta en [Interfaz de appAllin](../../reference/interface-design.md).

Referencias: [handoff](../../00_HANDOFF.md), [decisiones](../../decisions/README.md), [navegación](../../reference/navigation.md) y [auditoría estructural](../../reviews/information-architecture.md). La referencia opcional `allin-excel-ui` no está disponible en esta instalación; se tomó como identidad de partida la web actual.


## Implementación y evidencia

### Interacción común de filtros múltiples el 2026-10-02

Todos los desplegables de `MultiSelectFilter` incluyen búsqueda de opciones por nombre,
también con listas pequeñas. Las coincidencias ignoran mayúsculas y tildes y conservan las
selecciones fuera de la búsqueda. Toda la fila permite marcar o desmarcar; el menú permanece
abierto y evita el cierre por pérdida temporal de foco al pulsar una etiqueta.

La suite de 42 pruebas pasó y se añadió y verificó una prueba adicional de toque en móvil
(43 en total). La cobertura incluye clic en el texto y el espacio libre de una fila,
selección múltiple sin cierre, búsqueda sin tildes, palabras en distinto orden, ausencia
de coincidencias y conservación de selecciones. Build y formato pasan. Sin cambios de
contratos, esquema, datos ni reglas de negocio.

### Barra lateral automática y logo enlazado el 2026-10-02

Referencia historica: el comportamiento automatico descrito abajo fue sustituido por
la solicitud del usuario del 2026-10-22. La barra actual queda abierta en escritorio,
con boton discreto de plegado y preferencia persistente. Referencia de interaccion:
[navegacion de Atlassian](https://support.atlassian.com/navigation/docs/navigation-best-practices/).
Se conserva la navegacion movil y la identidad visual Allin.

La barra se oculta en escritorio y se despliega al acercar el cursor al borde izquierdo.
Se superpone a la consulta sin cambiar su ancho y conserva el acceso mediante un botón,
teclado, Escape y cierre exterior. En móvil se mantiene la navegación por toque existente.
El logo oficial enlaza a Inicio tanto en módulos como en la portada.

Las 41 pruebas de navegador pasan, incluidas nuevas comprobaciones de apertura y cierre
por cursor, ancho estable del contenido, teclado y regreso mediante el logo en escritorio
y móvil. Build y formato pasan. La ficha del padrón 828 se revisó con datos locales;
capturas en `data/local`, excluidas de Git. Sin cambios de API, esquema, reglas ni fuentes.

### Extensión del lenguaje visual el 2026-10-02

Se aplicaron cabeceras compactas con iconos, navegación local ilustrada y un componente
común de resúmenes a las consultas de Preventivos, Análisis, Proyección y pendientes de
Componentes. Los paneles exteriores redundantes se eliminaron en Análisis y Proyección.
Se unificaron superficies de gráficos, listas de alertas, planes y detalles; las tablas de
comparación conservan su función. Preventivos prioriza identidad, estado y próximo MP en
su lista móvil y conserva el resto de los datos en el detalle.

Verificación: las 39 pruebas de navegador pasan, además del build y el formato. Se revisaron
ocho vistas con datos locales a 390, 900 y 1440 px: resumen de Análisis, salidas repetidas,
vehículos de Preventivos, componentes controlados, planes, pendientes, Proyección y Ficha.
No hubo desbordamiento horizontal de la página ni imágenes faltantes. Las capturas se guardan
en `data/local`, excluido de Git. Se comprobó de nuevo la lista móvil de Preventivos después
de compactar sus columnas. Este ajuste no modifica API, reglas, esquema PostgreSQL, datos
operativos, fuentes privadas ni referencias legacy.

- Variables comunes en `styles/tokens.css` y aplicación visual en `styles/modern.css`, después de los estilos específicos. Controles de 44 px, títulos y datos más legibles, superficies neutras y estados con la identidad naranja Allin.
- `FilterToolbar` en las consultas de Ficha, Preventivos, Componentes, Análisis y Proyección, incluidas actividades de planes y filtros de detalle. En móvil se conservan búsqueda y selecciones visibles; Escape cierra el panel y recupera el foco. Las etiquetas permiten quitar selecciones múltiples y periodos explícitos de Análisis por separado.
- Cabecera móvil compacta, Inicio con tarjetas de módulos, descripciones específicas por consulta y eliminación de la cabecera duplicada de Componentes. Ficha prioriza estado y atención en la tabla móvil y aligera los recuadros del detalle.
- Indicadores, tablas, gráficos, menús y diálogos comparten tratamiento visual. Las acciones de los editores en diálogo permanecen visibles al desplazarse. Los estados de carga, error y confirmación mantienen sus contratos.
- 38 pruebas de navegador pasan. Se ampliaron las comprobaciones de filtros móviles, Escape/foco, eliminación sin borrar otras categorías y eliminación individual de fechas. Build TypeScript/Vite y formato pasan. Alembic no detecta nuevas operaciones.
- Revisión con respuestas ficticias interceptadas en el navegador: lista y detalle de Ficha, Componentes, Análisis y Proyección a 390, 900 y 1440 px, sin desbordamiento de la página. Tablas extensas conservan desplazamiento interno. Se inspeccionó el editor móvil y casos con nombres largos, lista vacía y error a 390 y 720 px.
- 720 px cubre la distribución disponible al ampliar al 200 % una ventana de 1440 px. Esto no sustituye una prueba de zoom real ni de teclado virtual en un dispositivo físico; tampoco hubo evaluación con usuarios.
- Capturas y auxiliares de revisión se conservan en `data/local`, excluidos de Git. La aplicación integrada quedó encendida; Docker se recuperó con autorización del usuario, conservando sus datos. Esta entrega modifica presentación e interacción de filtros; no añade reglas de negocio ni contratos API.

## Ajuste de Inicio aprobado el 2026-10-01

### Ficha modular integrada el 2026-10-02

La opción 4 aprobada incorpora el bus individual y los SVG del kit visual en la ficha real.
El resumen compacto precede a los módulos de sistemas con conteos del snapshot y una lista
común de componentes por atender. Abrir un módulo conserva `focusedSystem` en la URL;
recarga y regreso al resumen mantienen la consulta. La búsqueda incluye todos los estados
coincidentes y cada componente conserva el diálogo de evidencia existente.

Las 39 pruebas de navegador y el build TypeScript/Vite pasan. Se revisó la ficha del padrón
828 a 390, 900 y 1440 px, incluida la apertura de Motor, carga de recursos y ausencia de
desbordamiento horizontal en móvil. Las capturas permanecen en `data/local`. El cambio es
de presentación: no modifica contratos API, esquema, reglas ni fuentes privadas o legacy.

Actualización de Ficha: entrada directa al último bus consultado de la sesión, con alternativa
al primer padrón disponible, selector por padrón exacto y lista secundaria. La ficha elimina
la cabecera global duplicada y compacta la ruta de ubicación. Build, formato y las 39 pruebas
de navegador pasan. Se revisó el padrón 828 a 390 y 1440 px y su apertura directa desde la
ruta de Vehículos. Capturas en `data/local`; sin cambios de esquema, reglas ni fuentes legacy.

Se implementó la fusión de los mockups 1 y 5 con fondo simple: bienvenida breve, cinco tarjetas ilustradas en una fila de escritorio, cuadrícula intermedia y tarjetas horizontales en móvil. El logo oficial entregado por el usuario se incorporó sin modificar a Inicio y a la cabecera común de los módulos. Los recursos y prompts se documentan en [Recursos visuales de Inicio](../../reference/home-assets.md).

Build y formato pasan, al igual que las 38 pruebas de navegador existentes. Se inspeccionaron capturas de Inicio a 390, 900 y 1440 px y del logo en Ficha a 390 y 1440 px. En móvil se verificaron carga de las seis imágenes, ausencia de desbordamiento horizontal y entrada real desde la tarjeta Ficha. Las capturas permanecen en `data/local`; los únicos nuevos recursos de producción son el logo y las cinco ilustraciones. Este ajuste no modifica reglas, contratos, esquema PostgreSQL ni referencias legacy.

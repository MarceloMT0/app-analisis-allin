# Interfaz de appAllin

La evolución visual de octubre de 2026 mantiene el naranja Allin y la navegación por módulo. Utiliza un fondo neutro, superficies blancas y títulos, espaciado y controles consistentes. Las tablas siguen disponibles para comparar datos.

## Base compartida

Desde 2026-11-04 la reorganización optativa conserva esta identidad: logo oficial,
naranja Allin, tipografía y tokens existentes. `styles/reorganization.css` da una
superficie ligeramente más oscura a la navegación, controles hundidos y encabezados
compactos a las páginas de Componentes y Código ERP. Se reutiliza el tablero de
Productos y uso y los formularios aprobados; el menú móvil se despliega en una
columna. El acceso **Navegación anterior** permite revisar la distribución previa.
El Inicio nuevo conserva el acceso a áreas. El ajuste aprobado del 2026-11-11
organiza tarjetas horizontales: Flota/Catálogo, Mantenimiento/Datos y Alertas a todo
el ancho. Las cinco ilustraciones usan un mismo estilo de dibujo, paleta y fondo;
cada tarjeta tiene un título, una descripción breve y una flecha decorativa.
Toda la tarjeta es un enlace con foco visible. En anchos pequeños forman una sola
columna. No incorpora indicadores nuevos; el resumen operativo sigue pendiente.

El ajuste de Catálogo del 2026-11-04 retira Familia de sus filtros y el indicador fijo
de estado en Por clasificar. Código ERP permite asignar componente, sistema y una variante existente opcional,
sin origen ni pestañas Uso/Frecuencia. Componente controlado usa un desplegable de
la propia app, con búsqueda independiente del valor elegido, comodines, palabras sin
tildes, navegación por teclado, estados de carga/error y creación explícita de nombre.
Sistema se completa cuando es único, ofrece un selector cuando hay varios y admite
vacío cuando el componente no tiene sistema. Cambiar componente limpia la elección
anterior; el formulario espera la lectura de asociaciones antes de habilitar Guardar.

- `apps/web/src/styles/tokens.css` define colores, espaciado, radios, altura de controles y sombras.
- `styles/modern.css`, cargado después de los estilos de las vistas, aplica esa base a los cinco módulos. Los estilos específicos conservan sus distribuciones de datos.
- `FilterToolbar` compone los controles existentes. Cada vista conserva sus consultas, selección, paginación y estado en la URL. Los filtros múltiples usan OR dentro de una categoría y AND entre categorías.
- Todos los buscadores, incluidos los futuros, admiten `*`: `*aceite*motor*` ignora texto entre fragmentos, `0108*` fija el comienzo y `*.N` el final. Usar `textSearch.ts` para filtrar contenido cargado; las consultas remotas filtran en el servidor antes de paginar. El campo ofrece la ayuda del contrato en su título. Sin `*`, se conserva el comportamiento vigente. Ver [DEC-075](../decisions/075-text-search-wildcards.md).
- `MultiSelectFilter` permite seleccionar pulsando cualquier parte de la fila. El menú permanece
  abierto al marcar, desmarcar o quitar selecciones; se cierra al pulsar fuera, volver al botón
  o usar Escape. Todos estos filtros incluyen búsqueda por nombre, con coincidencias parciales
  mientras se escribe, sin distinguir mayúsculas ni tildes. Sin comodines, las palabras
  pueden aparecer en distinto orden; con `*` respetan el patrón de DEC-075. La búsqueda
  solo acota las opciones visibles y conserva las selecciones;
  al volver a abrir el menú se muestran todas las opciones. Tab recorre búsqueda y casillas.
- `Modal`, `Badge`, `Empty` y `ErrorBox` conservan sus contratos. Los estados incluyen texto y los movimientos respetan la preferencia de reducir animaciones.

La extensión del 2026-10-02 añade `Visuals.tsx` y `styles/workspaces.css`, cargado después
de los estilos específicos. Las cabeceras de consulta utilizan un icono y una descripción
breve; la navegación local identifica sus vistas con los mismos iconos. `SummaryStrip`
reúne indicadores en una superficie común con separaciones suaves, etiquetas, valores y
contexto: Preventivos, Análisis general y por componente, Salidas repetidas, pendientes de
Componentes y Proyección. Los valores y sus alcances proceden de las consultas existentes.

Análisis y Proyección presentan filtros, indicadores y zonas de trabajo sobre el fondo
neutro sin un panel exterior adicional. Proyección distingue demanda por código y próximos
mantenimientos mediante títulos con iconos. Listas de alertas, planes, detalles y gráficos
mantienen sus interacciones y reciben el mismo tratamiento de superficies y tipografía.

## Inicio e identidad

Alertas adopta el patrón compartido desde 2026-11-11: encabezado único con icono,
navegación local Bandeja/Criterios, contadores y lista sobre panel blanco. Las filas
completas abren una ventana con magnitud principal, contexto, evidencia plegada,
atención e historial. Los criterios separan ámbito, tipos, umbrales y previsualización;
casillas y texto se alinean en una fila. Los estilos quedan en `alerts-workspace.css`,
limitados a la sección. Se conserva foco y protección de borradores.

Inicio aplica la fusión de las opciones 1 y 5 aprobada por el usuario: fondo neutro simple, bienvenida breve y cinco tarjetas ilustradas con el mismo peso. En escritorio se presentan en una fila; en pantallas intermedias usan una cuadrícula y en móvil una lista de tarjetas compactas. Toda la tarjeta abre el módulo correspondiente y conserva los enlaces y la recuperación de contexto existentes.

El logo oficial AllinGroup Javier Prado sustituye la marca anterior en Inicio y en la cabecera de cada módulo, sin modificar sus proporciones ni transparencia. `ModuleHome.tsx` y `module-home.css`, cargado al final de los estilos globales, definen la presentación del selector. La procedencia de los recursos y los prompts se registran en [Recursos visuales de Inicio](home-assets.md).

El logo permite volver a Inicio. `AutoSidebar.tsx` y `styles/auto-sidebar.css` presentan
la navegacion como una barra fija, abierta inicialmente en escritorio, con un pequeno
control para plegar/desplegar y preferencia persistente. El contenido se adapta al ancho
disponible y la barra no se superpone ni se activa por hover. Los botones conservan
acceso por teclado y foco visible; en movil se mantiene la cabecera compacta.
Ver [interacciones de navegación](navigation.md).

## Consultas en móvil

En el Panel de análisis, cada tarjeta avanzada tiene una sola zona de
desplazamiento para sus datos; el título y la paginación permanecen visibles.
Tablas y matrices delegan el desplazamiento en esa zona, también cuando precisan
recorrido horizontal. La ventana «Ver datos» mantiene el mismo criterio, sin
barras verticales anidadas. En anchos estrechos se acota la altura de la tarjeta
sin sobrescribir la geometría guardada de escritorio ni quitar filas.

La ficha canónica de Flota adopta Resumen, Historial y Datos técnicos. Por preferencia
del usuario se recupera la cabecera anterior en una franja: ilustración del bus,
padrón, placa/familia, marca/año/combustible, estado operativo y preventivo, junto
a kilometraje/lectura, próximo mantenimiento/km restantes, componentes, por atender
y «Datos al» con la fecha de corte publicada. Usa los recursos existentes y conserva
Cambiar padrón desplegable dentro de la identidad. En móvil se redistribuye la
misma información sin desbordamiento. En las filas del resumen destaca únicamente
el nombre del componente controlado; la descripción del código y sus identificadores
quedan en el detalle al abrir la fila. Las tablas son paginadas y desplazables
dentro de su contenedor en móvil. Técnicos reutiliza los campos y sus correcciones;
los borradores permanecen montados al cambiar sección y se protegen al salir.
Por preferencia del usuario, Resumen recupera las tarjetas de sistemas de la vista
anterior: icono, cantidad de componentes y estados publicados. Reutiliza las
tarjetas de `VehicleModules`, con tres columnas en escritorio y una en móvil.
Debajo aparece «Por atender en toda la ficha», con cabecera cálida y borde suave.
Abrir un sistema sustituye las tarjetas por sus componentes, incluidos los vigentes;
«Todos los sistemas» recupera la vista general y el foco en las tarjetas. La tabla
conserva métricas, paginación y evidencia actuales, con la descripción del producto
reservada al detalle. Las
búsquedas y filtros activos muestran todos los resultados coincidentes. No se
restauran frecuencias ni valores históricos de las capturas de referencia.
Datos técnicos presenta directamente los grupos y sus acciones Editar, sin
instrucciones generales, franja «Actualizado», detalle de publicación ni fecha
de fuente al pie. Los avisos de actualización pendiente, cálculo o fallo siguen
visibles cuando corresponden. El origen, las correcciones y la restauración del
dato de Excel permanecen dentro del editor de cada campo.
Los datos publicados y las operaciones actuales muestran su alcance por separado.
El salto directo a otro padrón se despliega desde «Cambiar padrón», junto al título;
el campo no ocupa una franja independiente. Se cierra con Escape o al salir del
control y conserva la navegación exacta sin tratarla como borrador operativo.
La cabecera de la ficha omite la franja de fecha de publicación y la nota genérica
de operaciones actuales; la procedencia se consulta en las secciones pertinentes.

Historial aplica la primera propuesta compacta aprobada: título y acceso «Gestionar
trabajos», pestañas «Salidas ERP»/«Trabajos» y buscador en una misma barra de
escritorio. Salidas usa tres columnas: Fecha/OT, Producto y Cantidad, con apertura
desde toda la fila o el botón del producto por teclado. El primer segmento de la
descripción identifica el producto; los demás, separados por `|` en el origen,
aparecen debajo con menor peso, sin eliminar referencias. Componente, sistema y
código quedan en el detalle. Se omiten las explicaciones generales y los rótulos
redundantes; búsqueda con `*`, paginación y publicación fija se conservan. En móvil
el buscador ocupa su propia línea y la tabla se desplaza dentro del panel.

Comparar críticos usa una sola cabecera, selector desplegable de hasta 20 identidades
componente/sistema y selección visible en etiquetas. El catálogo del selector se
pagina y admite `*`. Comienza cerrado, enfoca el buscador al abrir y se cierra con
Listo, Escape, Tab hacia fuera o clic exterior, sin perder selección. La opción
de planes está en el campo «Origen», junto al selector en escritorio y debajo
en móvil; sustituye la casilla aislada dentro de la lista. Los componentes
disponibles solo aparecen al abrir el desplegable, con altura acotada y scroll.
La tabla de buses muestra familia/estado operativo, situación, mayor exceso en km
y mayor desfase porcentual. Abrir una fila despliega sus componentes con producto,
estado, recorrido/frecuencia, vida consumida y saldo. No repite placa ni código ERP.
La cabecera del bus abierto y su desglose comparten un contorno naranja continuo,
con esquinas redondeadas. La cabecera usa un tono cálido suave y el área interior
un fondo verde grisáceo con sangría, para distinguir sus componentes de los otros
buses. Al cerrar, se recupera el estilo de fila normal.
Las filas de componentes abren la evidencia compartida con descripción y últimas
salidas. En móvil los filtros se pliegan y las tablas se desplazan internamente.
No se muestran barras saturadas ni bloques de instrucciones generales.

La lista de Estado de piezas recupera tarjetas horizontales como la consulta
anterior: icono, componente/sistema, padrones relacionados, por atender, frecuencia
publicada y estados en etiquetas de color. Toda la tarjeta abre el componente y
es accesible por teclado; conserva búsqueda con `*`, coincidencias de código,
publicación fija, paginación y retorno. En anchos intermedios se reorganiza en dos
filas y en móvil se apila sin desplazamiento horizontal. Los datos y frecuencias
son actuales, sin restaurar los valores de las capturas antiguas.
Estado de piezas omite la franja «Publicado el… / Datos calculados · consulta de
solo lectura»; se conserva la actualización explícita cuando hay otra publicación.

El detalle de Estado de piezas adopta el diseño elegido el 2026-11-05: cabecera
sin icono, estado, exceso de recorrido o km restantes como cifra principal,
recorrido y frecuencia como referencias secundarias, y último registro debajo.
Cada valor aparece una vez; el detalle no repite el porcentaje de la tabla.
La descripción del producto identifica el registro, con el código ERP más pequeño
debajo. Admite varios productos y descripciones ausentes explícitas. Los avisos
operativos se conservan; Salidas por debajo del mínimo se omite si está vacío y
se despliega bajo demanda cuando tiene contenido. En móvil se ajustan tamaños y
columnas sin truncar descripciones ni perder las acciones o el cierre por teclado.
El detalle de evidencia del componente se cierra al pulsar el fondo exterior,
además de Escape y el botón de cierre, y devuelve el foco a la fila de origen.
Este comportamiento se limita a la consulta de evidencia; los formularios
conservan su protección frente al cierre accidental.
Su tabla de buses incorpora la descripción del producto y abre el detalle desde
cualquier parte de la fila. Hover/foco resaltan la fila; el padrón conserva una
acción nativa de teclado. Se retira la columna «Ver evidencia». El acceso a la
ficha del bus permanece en el detalle.
El estilo de fila aprobado agrupa padrón/familia/estado y destaca el producto sobre
fecha/OT. Omite placa y código ERP. Recorrido y frecuencia comparten columna; el
porcentaje no usa una barra saturada y el saldo distingue restantes de exceso
positivo en rojo. Una flecha al final indica apertura del detalle. Los datos
ausentes y los avisos relevantes conservan su significado.

La ficha modular reúne bus e identidad en un resumen compacto con cinco indicadores. Los
sistemas se presentan como accesos con iconos, cantidades y estados, en tres columnas de
escritorio, dos en ancho intermedio y una en móvil. Abrir un sistema sustituye los módulos
por sus componentes; **Todos los sistemas** recupera el resumen. Una lista común muestra
los componentes por atender, o todos los resultados cuando hay filtros activos. Los recursos
y su procedencia se documentan en [Kit visual de Ficha modular](ficha-modular-assets.md).

La ficha de un vehículo elimina el título y la descripción globales duplicados. Mantiene
la ruta de ubicación compacta, un selector de padrón, acceso secundario a la lista y
actualización, seguidos de la identidad y los datos del bus. La entrada al módulo abre
directamente una ficha según el [contrato de navegación](navigation.md).

La búsqueda permanece visible. **Filtros** despliega los controles adicionales en la misma pantalla y muestra el número de selecciones. El cambio se aplica de inmediato, igual que en escritorio. **Cerrar filtros** o Escape cierran el panel; Escape devuelve el foco al botón. Si hay un menú de opciones abierto, el primer Escape cierra ese menú y el siguiente cierra el panel.

Las selecciones múltiples aparecen como etiquetas fuera del panel. Cada etiqueta permite quitar solo su valor. Los periodos explícitos de Análisis también se muestran y se pueden quitar por separado. El orden y las búsquedas conservan sus controles propios.

La lista móvil de Ficha muestra padrón/placa, estado preventivo y cantidad por atender. Abrir la ficha permite consultar marca, familia y los demás datos. Las tablas extensas de análisis, códigos y planes mantienen desplazamiento horizontal dentro de su contenedor.

La lista móvil de Preventivos muestra padrón/placa, estado y próximo MP; familia y kilómetros
restantes se consultan al abrir el vehículo. Los resúmenes comunes se distribuyen en dos
columnas en móvil, y la cobertura de Análisis ocupa una cuadrícula compacta de dos por dos.

## Edición

Los formularios extensos en diálogo mantienen sus acciones de cancelar y guardar al pie durante el desplazamiento. El contenido y los controles conservan sus validaciones, errores, confirmación y auditoría existentes.

La verificación se describe en el [plan de modernización](../plans/active/interface-modernization.md). No acredita paridad adicional con Excel ni una evaluación de usabilidad con personas.


## Actualización de los datos

La barra superior sustituye «Entorno local» por un botón de información `(i)`.
Al pasar el cursor, recibir foco o tocarlo muestra las fechas de los últimos
registros publicados de Salidas y Kilometraje. Escape, salida del cursor/foco
o un toque exterior cierran el mensaje. Conserva acceso en móvil.

La consulta se realiza al abrirlo y respeta la publicación fijada en Estado de
piezas, ficha del vehículo, comparación de críticos y Vida histórica de componentes.
No añade consultas al sondeo periódico. Si faltan fechas muestra «Sin fecha disponible»; si falla la
consulta muestra «Fechas no disponibles». La fecha representa el registro más
reciente de cada fuente publicada, no una garantía de cobertura por vehículo.

## Vida histórica de componentes

Flota conserva los tokens, paneles blancos y acento naranja de Estado de piezas.
El selector de componente/sistema permanece plegado e incorpora búsqueda `*` y
teclado; no ofrece creación de componentes. Los filtros exactos y agrupación
reinician la página. El resumen evita repetir el global en la comparación por
condición; si solo hay una condición, se omite esa comparación.

Las tarjetas abren la consulta de intervalos y su evidencia individual. El
listado de grupos usa tarjetas horizontales como Estado de piezas: icono de historial,
familia/condición, mediana destacada, cantidad de intervalos/buses, frecuencia y
exclusiones. Toda la tarjeta es un botón; en móvil sus métricas se distribuyen en
dos columnas sin desplazamiento horizontal. La tabla se conserva dentro del detalle.
Los filtros activos del histórico ocupan una fila inferior propia, alineada con
los controles y separada por un borde y espacio; se conserva su eliminación individual.
Selector, filtros e indicadores usan iconos Lucide coherentes con Flota; Nuevo y
Reparado se distinguen con destellos y herramienta sobre fondo naranja suave.
Los iconos son decorativos y conservan los nombres accesibles de los controles.
El producto y código se consultan en el detalle de las dos salidas. Escape o el fondo
exterior cierran solo el diálogo superior y devuelven el foco a su fila. Los criterios
extensos y las tasas históricas de líquidos se despliegan bajo demanda. En móvil,
filtros plegables, resumen en dos columnas y desplazamiento interno de las tablas.

La evidencia individual compara las dos salidas en tarjetas numeradas, con fecha,
descripción principal y código secundario; OT y kilometraje comparten una línea.
La condición inicial aparece en la primera tarjeta. En intervalos excluidos destaca
el motivo y el recorrido registrado tiene menor jerarquía, conservando ceros y
valores ausentes. La identificación del evento y la nota de procedencia se consultan
en «Sobre este intervalo». En móvil las tarjetas se apilan.

## Consumo de líquidos

Flota usa los mismos paneles, iconos y tarjetas horizontales que Estado de piezas.
Destaca padrón/familia, galones de la ventana y promedios de familia/flota con su
muestra y diferencia; omite placa y evita repetir cantidad y tasa cuando la ventana
es completa. Por revisar conserva motivos y «Sin tasa comparable». Los indicadores
son ventana, buses comparables y buses por revisar, sin sumar únicamente la página.

Los filtros activos se alinean en una fila inferior separada. En móvil la búsqueda
permanece visible y Filtros despliega el resto; las tarjetas reorganizan referencias
en dos columnas. El detalle compartido muestra resumen, gráfico y tabla de cierres
mensuales; cualquier celda del mes abre sus salidas. Las descripciones ERP destacan
sobre el código. Escape/fondo exterior cierran la consulta y restauran el foco a la
tarjeta, también tras recargar. Los criterios extensos se consultan bajo demanda.
El indicador global `(i)` respeta `liquidCalculation`.

El gráfico de líquidos incorpora consulta por mes con cursor, toque y teclado.
Resalta los puntos y una guía vertical; una ficha reúne padrón, promedio familiar
y promedio de flota, con unidad, corte, indicador de cierre parcial y ventana del
bus. Los valores ausentes no se dibujan como cero ni se unen mediante líneas.
Flechas/Home/End recorren meses y Escape cierra primero la ficha, conservando el
diálogo. En móvil la ficha aparece debajo del gráfico y 12 meses permiten desplazar
el área del gráfico sin desbordar la página. La tabla mensual sigue disponible.

## Intervenciones y campañas

La página conserva un único título global. Campañas e Intervenciones registradas
son superficies separadas, con encabezados de 18 px y sus acciones locales alineadas.
El buscador de padrón tiene ancho acotado y los estados vacíos son compactos. La
paginación solo aparece con más páginas. Las campañas agrupan identidad/trabajos y
acciones; en móvil se apilan y la tabla mantiene desplazamiento horizontal interno.
Se reutilizan tokens Allin y controles de 44 px, sin alterar reglas ni formularios.

Registrar trabajo, crear/editar campaña y registrar su ejecución comparten un
formulario de dos columnas: Bus o Campaña sobre fondo suave a la izquierda y Trabajo
a la derecha. La cabecera es compacta, con iconos de bus/campaña y llave. Componente
y cantidad comparten fila, Reparación/Reemplazo son dos opciones visibles y la vida
asignada aparece junto a la frecuencia y Personalizar. Producto/observación y nota
general son plegables. Cancelar/Guardar permanecen al pie. En móvil se apilan columnas
con desplazamiento interno.

Los selectores de padrón, componente y producto admiten escritura desde el control,
búsqueda DEC-075, flechas/Enter y Escape sin cerrar el formulario. Una coincidencia
exacta tiene prioridad frente a coincidencias parciales. El producto usa descripción
principal y código secundario; las opciones provienen del catálogo activo.

## Programación: secciones compactas

Programación usa dos pestañas de igual ancho, Buses y Demanda de repuestos, unidas
al panel de contenido. Altura de 54 px, iconos de 19 px y franja naranja para la
sección activa. Cabecera de página de 24 px y títulos interiores de 18 px. Los
conteos globales de buses y por atender comparten una línea compacta dentro de Buses;
no se repite la franja antigua de lote/alertas/fecha por encima de la página.
Los accesos de horizonte usan 30/60/90 días. Demanda comparte la misma superficie,
sin una tarjeta exterior adicional. En tamaños intermedios, las filas de demanda se
redistribuyen para conservar cantidad, alcance y costo sin desbordar la página.

## Planes preventivos

La opción 1 aprobada se combina con el ciclo existente: familia arriba, nodos MP y
transiciones con km editables, retorno al comienzo y extraordinarios separados.
La estructura ocupa una superficie blanca compacta; no hay tarjetas de KPI adicionales.
El contenido usa selector MP/Todos, búsqueda y tipo, seguido de Repuestos e Inspecciones
y otros trabajos, con iconos y divisiones suaves. El componente controlado identifica
el repuesto; descripción y código quedan en el despliegue de la fila, sobre fondo
suave y borde naranja. Cantidad/unidad y referencia se conservan sin reinterpretación.
En móvil las filas apilan sus campos y el ciclo mantiene desplazamiento interno.
Los editores existentes conservan motivo, restauración, versiones y borradores.

## Salidas ERP

La opción 1 elegida usa una tabla a ancho completo sobre superficie blanca. Fecha/OT,
producto, bus y cantidad/unidad tienen columnas propias; la descripción se divide
visualmente en nombre principal y especificaciones secundarias sin perder contenido.
No se muestran códigos, placas ni tarjetas de KPI por encima de la lista. Movimientos,
Resumen y Por componente forman una navegación local compacta.

Buscar, fechas, componente y padrón permanecen visibles; Más filtros despliega familia,
sistema y orden. Los paneles tienen margen interior de 24 px y las ventanas de detalle
también, reducido a 20 px en móvil. El código queda debajo del producto en el detalle,
con el componente como título y padrón/sistema como contexto. Cantidad registrada es
el dato principal, junto a fecha y OT; Producto registrado forma una sección separada,
seguida de familia y kilometraje. En móvil se apilan los bloques y fecha/OT conservan
dos columnas compactas. La fila completa abre la ventana;
el control accesible tiene foco visible. Tabla con desplazamiento interno, sin ensanchar
la página. El CSS está limitado a la nueva vista y su navegación local.

## Repeticiones

Cabecera compacta con icono y Actualizar datos. Búsqueda/fechas en la primera fila;
componente, padrón, tipo y acciones en la segunda. Más filtros despliega familia,
prioridad y orden. Lista blanca de componente, bus, motivo, prioridad y resultado;
la descripción de producto y el código se reservan para la evidencia del detalle.
Los niveles usan texto y color, sin depender solo del tono.

La ventana comparte la jerarquía de Flota: componente y padrón/sistema, motivo y
prioridad, magnitud principal y referencias secundarias. Salidas comparadas usa una
línea de tiempo discreta con fecha, OT, cantidad, descripción principal, código debajo,
km y condición. Datos incompletos tienen bloque propio; la referencia extensa se pliega.
Márgenes de 24/26 px y 20 px en móvil, sin controles pegados al borde. Las tablas se
desplazan dentro de su panel y la ventana dentro de la pantalla. CSS limitado a esta
presentación; el acceso clásico conserva su distribución.

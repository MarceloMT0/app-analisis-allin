# Interfaz de appAllin

La evolución visual de octubre de 2026 mantiene el naranja Allin y la navegación por módulo. Utiliza un fondo neutro, superficies blancas y títulos, espaciado y controles consistentes. Las tablas siguen disponibles para comparar datos.

## Base compartida

- `apps/web/src/styles/tokens.css` define colores, espaciado, radios, altura de controles y sombras.
- `styles/modern.css`, cargado después de los estilos de las vistas, aplica esa base a los cinco módulos. Los estilos específicos conservan sus distribuciones de datos.
- `FilterToolbar` compone los controles existentes. Cada vista conserva sus consultas, selección, paginación y estado en la URL. Los filtros múltiples usan OR dentro de una categoría y AND entre categorías.
- `MultiSelectFilter` permite seleccionar pulsando cualquier parte de la fila. El menú permanece
  abierto al marcar, desmarcar o quitar selecciones; se cierra al pulsar fuera, volver al botón
  o usar Escape. Todos estos filtros incluyen búsqueda por nombre, con coincidencias parciales
  mientras se escribe, sin distinguir mayúsculas ni tildes. Las palabras pueden aparecer en
  distinto orden. La búsqueda solo acota las opciones visibles y conserva las selecciones;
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

Inicio aplica la fusión de las opciones 1 y 5 aprobada por el usuario: fondo neutro simple, bienvenida breve y cinco tarjetas ilustradas con el mismo peso. En escritorio se presentan en una fila; en pantallas intermedias usan una cuadrícula y en móvil una lista de tarjetas compactas. Toda la tarjeta abre el módulo correspondiente y conserva los enlaces y la recuperación de contexto existentes.

El logo oficial AllinGroup Javier Prado sustituye la marca anterior en Inicio y en la cabecera de cada módulo, sin modificar sus proporciones ni transparencia. `ModuleHome.tsx` y `module-home.css`, cargado al final de los estilos globales, definen la presentación del selector. La procedencia de los recursos y los prompts se registran en [Recursos visuales de Inicio](home-assets.md).

El logo permite volver a Inicio. `AutoSidebar.tsx` y `styles/auto-sidebar.css` presentan
la navegacion como una barra fija, abierta inicialmente en escritorio, con un pequeno
control para plegar/desplegar y preferencia persistente. El contenido se adapta al ancho
disponible y la barra no se superpone ni se activa por hover. Los botones conservan
acceso por teclado y foco visible; en movil se mantiene la cabecera compacta.
Ver [interacciones de navegación](navigation.md).

## Consultas en móvil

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


## Intervenciones y campañas

La página conserva un único título global. Campañas e Intervenciones registradas
son superficies separadas, con encabezados de 18 px y sus acciones locales alineadas.
El buscador de padrón tiene ancho acotado y los estados vacíos son compactos. La
paginación solo aparece con más páginas. Las campañas agrupan identidad/trabajos y
acciones; en móvil se apilan y la tabla mantiene desplazamiento horizontal interno.
Se reutilizan tokens Allin y controles de 44 px, sin alterar reglas ni formularios.

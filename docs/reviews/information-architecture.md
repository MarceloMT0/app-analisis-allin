# Auditoría de arquitectura de información de appAllin

Fecha: 2026-10-01. Estado: propuesta autorizada e implementada el 2026-10-01; este documento conserva el diagnóstico previo. Método: skill `information-architecture`, adaptada a una aplicación operativa local.

El mapa, las recomendaciones y la secuencia siguientes documentan la propuesta en el momento
de la auditoría. Para el comportamiento ya implementado, consultar el
[contrato de navegación](../reference/navigation.md).

La interfaz ofrece los cinco módulos, sus vistas y acciones en varias capas simultáneas, pero no representa de forma persistente el lugar actual. La recomendación es una entrada común a los módulos y un espacio de trabajo con navegación propia para cada uno. El cambio principal es la jerarquía de acceso; cambiar bordes, tarjetas o espaciado por sí solo no resuelve los problemas identificados.

## Alcance y evidencia

Se revisaron las capturas aportadas, el montaje de la interfaz y sus estados en React, la publicación estática en FastAPI, el handoff y los contratos de los módulos. Las referencias de código al final permiten comprobar los hallazgos. Las consecuencias sobre orientación y esfuerzo son inferencias de diseño; no son resultados de pruebas con usuarios.

No se realizaron entrevistas, card sorting, tree testing, mediciones de uso ni una prueba de accesibilidad completa. No se dispone de una clasificación medida de las tareas más frecuentes. Los nombres propuestos y la preferencia por una navegación contextual necesitan validación. La observación directa del usuario sí confirma que las divisiones y accesos simultáneos resultan abrumadores.

Se mantienen una aplicación, los cinco módulos y la separación entre consulta, cálculo y operación editable. Componentes permanece como módulo transversal según DEC-031. No se reestructura la base, se alteran reglas de negocio ni se modifica Excel. No se incluyen funcionalidades futuras como si ya estuvieran implementadas.

## Hallazgos de la auditoría previa

Las prioridades indican orden recomendado de intervención, no una escala de severidad medida.

| Prioridad | Evidencia actual | Consecuencia inferida | Recomendación |
| --- | --- | --- | --- |
| Alta | Menú global, ruta superior, cabecera del módulo y pestañas internas conviven en Ficha. Componentes añade además un selector Por componente / Por código. | Los controles tienen jerarquías visuales parecidas aunque cambian cosas distintas. | Un menú local por módulo y un único control para cambiar de módulo. |
| Alta | La ruta superior muestra Operaciones y el módulo; Operaciones no es un destino navegable y no incluye vista ni entidad. | No explica el recorrido ni permite recuperar el nivel anterior. | Ruta con ancestros reales, enlazados, que llega hasta la entidad seleccionada. |
| Alta | `App.tsx` y los módulos cambian vistas mediante estados locales; no hay router en el montaje. El título HTML es Allin · Preventivos. | La URL no identifica la pantalla; recargar vuelve al estado inicial y Atrás del navegador no recorre estas selecciones. El título no identifica los otros módulos. | Rutas de interfaz, historial del navegador y título por pantalla. |
| Alta | Ficha, Análisis y Componentes usan Por componente para consultar estado, analizar salidas y administrar clasificaciones respectivamente. | El objeto es reconocible, pero la tarea y las consecuencias del acceso quedan poco claras. | Precisar la tarea en navegación local, descripción y enlaces entre módulos. |
| Media | Comparar componentes críticos está dentro de Por componente en Ficha. Historial es una acción en Componentes y mantiene seleccionada la pestaña Componentes. | Tareas propias quedan como acciones secundarias y la ubicación activa es incompleta. | Componentes críticos e Historial como destinos locales identificables. |
| Media | Al cambiar de módulo se desmontan vistas con estado local; los filtros de Preventivos viven en App y los de otros módulos en sus vistas. | El regreso puede conservar o perder contexto según el módulo. | Contrato uniforme de regreso, filtros y paginación por vista. |
| Media | Actualizar invalida consultas, mientras Importaciones carga nuevas fuentes. Registrar MP aparece en las distintas vistas de Preventivos. | Acciones con alcance distinto se presentan al mismo nivel; el registro puede aparecer fuera de su tarea inmediata. | Actualizar vista como utilidad; Importar archivos como destino; Registrar MP junto a la tarea de mantenimiento. |
| Media | En Proyección, familia y búsqueda filtran vehículos; demanda y sus resúmenes se calculan sobre `data.demand`. | El usuario podría interpretar que toda la pantalla comparte el filtro. | Explicitar el alcance de cada bloque: vehículos filtrados frente a demanda del lote completo. |

## Audiencia y modelo mental

Hipótesis derivada de las funciones existentes: quienes consultan flota necesitan encontrar un vehículo o componente, quienes coordinan mantenimiento necesitan revisar vencimientos y registrar ejecuciones, y quienes gestionan datos necesitan corregir códigos y planes. Son conjuntos de tareas, no perfiles de permisos nuevos ni productos separados.

El modelo propuesto es **módulo → tarea o consulta → entidad → detalle o acción**. Familia, sistema, estado y fecha sirven para acotar una consulta. No deberían crear nuevos niveles del menú.

Tareas representativas para validar: consultar un vehículo; ver un componente en la flota; comparar componentes críticos; revisar alertas; registrar un MP; importar archivos; corregir un código; editar un plan por familia; analizar salidas repetidas; consultar una proyección.

## Mapa propuesto

Los cinco módulos permanecen al mismo nivel. Cada entrada abre directamente su consulta inicial; no se añade una portada obligatoria dentro de cada módulo. Inicio sirve para elegir o cambiar de módulo, y los enlaces directos permiten omitirlo.

```mermaid
flowchart TD
    I[Inicio · selector de módulos] --> F[Ficha]
    I --> A[Análisis]
    I --> P[Preventivos]
    I --> C[Componentes]
    I --> R[Proyección]
    F --> FV[Vehículos · lista]
    FV --> FD[Vehículo · detalle]
    F --> FC[Componentes en flota · lista y detalle]
    F --> FK[Componentes críticos · comparación]
    A --> AG[Resumen de salidas · informe]
    A --> AC[Salidas por componente · informe]
    A --> AR[Salidas repetidas · lista y caso]
    P --> PV[Vehículos · lista y próximo MP]
    P --> PA[Alertas · lista y detalle]
    P --> PI[Importar archivos · revisión y confirmación]
    C --> CC[Componentes controlados · lista y edición]
    C --> CE[Códigos ERP · lista y edición]
    C --> CP[Planes por familia · plan y actividades]
    C --> CQ[Pendientes de clasificación · lista]
    C --> CH[Historial · lista]
    R --> RP[Proyección preventiva · informe]
    FC -. Consultar salidas .-> AC
    FC -. Gestionar componente .-> CC
```

Los enlaces punteados son propuestas de acceso contextual entre módulos, no funciones que se hayan implementado en esta auditoría. En Proyección, En 90 días y Revisar permanecen como cambios de la lista, sin convertirse en módulos. En Análisis, dimensión del ranking, métrica y tipo de gráfico siguen siendo controles del informe.

## Navegación

**Principal:** en Inicio se muestran los cinco módulos con una descripción de su tarea. Dentro de un módulo se muestra su nombre y el control Cambiar módulo. El selector se abre bajo demanda, conserva el módulo activo y ofrece las cinco entradas. No es necesario regresar a Inicio para cambiar.

**Secundaria:** una sola columna lateral con las vistas del módulo actual, según el mapa. Al abrir una entidad se conserva seleccionada su vista de origen. Componentes puede tener cinco entradas locales sin añadir otro selector de modos encima del contenido.

**Ruta:** `Inicio > Ficha > Vehículos > Vehículo seleccionado`. Inicio abre el selector; Ficha abre su vista inicial; Vehículos recupera la lista con sus filtros. La entidad actual no es un enlace. Se elimina Operaciones de la ruta salvo que posteriormente se defina como página real.

**Utilidades:** Actualizar vista, contexto de usuario y entorno tienen tratamiento secundario. Importar archivos sigue dentro de Preventivos en esta propuesta, conforme al alcance actual; no se inventa un módulo Datos. Registrar MP se ofrece en el recorrido de mantenimiento, con selección del vehículo cuando haga falta.

**En móvil:** selector de módulo compacto, navegación local desplegable y ruta que conserva el padre inmediato. Cambiar módulo, Atrás y acciones principales deben ser accesibles sin depender de hover. Menús con teclado, foco visible, cierre con Escape y estado activo anunciado. No se necesita un pie con un segundo mapa completo en esta aplicación operativa.

**Detalle y edición:** consulta de una entidad como destino; formularios breves pueden permanecer en diálogo. Guardar, cancelar y volver tienen significados distintos. El diálogo de edición no añade otra jerarquía permanente ni serializa borradores en la URL.

## Rutas y tipos de contenido

Todas las rutas siguientes son propuestas de interfaz. El prefijo `/app` evita competir con los endpoints HTTP existentes, que comparten origen. FastAPI monta actualmente `StaticFiles`; antes de adoptar estas rutas hay que implementar una respuesta de entrada para rutas de interfaz y conservar las respuestas y errores de la API.

| Tipo | Patrón propuesto | Contexto mínimo |
| --- | --- | --- |
| Selector | `/app` | Módulos y descripción |
| Lista de vehículos | `/app/ficha/vehiculos` | Filtros, orden, página y resultados |
| Detalle de vehículo | `/app/ficha/vehiculos/:padron` | Identidad, corte del resultado y regreso |
| Componentes en flota | `/app/ficha/componentes` | Sistema y componente, filtros y resultados |
| Detalle por componente | `/app/ficha/componentes/detalle?system=…&component=…` | Identidad compuesta completa y vehículos relacionados |
| Comparación | `/app/ficha/componentes-criticos` | Selección y criterio comparado |
| Informe de análisis | `/app/analisis/resumen`, `/app/analisis/por-componente`, `/app/analisis/salidas-repetidas` | Periodo, filtros, resultados y detalle de caso |
| Mantenimiento | `/app/preventivos/vehiculos`, `/app/preventivos/alertas` | Estado, vehículo y detalle del MP |
| Importación | `/app/preventivos/importaciones` | Archivo, revisión, confirmación y resultado |
| Gestión | `/app/componentes/controlados`, `/app/componentes/codigos`, `/app/componentes/planes`, `/app/componentes/pendientes`, `/app/componentes/historial` | Entidad, operación disponible y trazabilidad |
| Proyección | `/app/proyeccion/preventiva` | Horizonte, lote y alcance de filtros |

La selección de componente conserva sistema y componente para evitar confundir homónimos. No se sustituyen identificadores reales por slugs ambiguos. Para otras entidades se deben definir rutas de detalle con identificadores estables de los contratos existentes, sin inventarlos en la interfaz.

Filtros multiselección mediante parámetros repetidos, fechas, orden y página reproducibles. Al cambiar un filtro se reinicia la página. Regresar de un detalle recupera la consulta anterior. No se serializan archivos, secretos ni campos de formularios. Una URL inválida debe explicar qué no se encontró y enlazar a su lista; no devolver silenciosamente otra pantalla. El título debe identificar módulo y vista o entidad.

## Taxonomía y búsqueda

Módulo y vista son la estructura. Padrón, placa, familia, sistema, componente controlado, código ERP, estado y periodo son atributos del dominio. Estado operativo, estado preventivo y estado de clasificación se nombran por separado porque describen situaciones diferentes.

Familia, sistema, estado y otros atributos categóricos admiten varias selecciones donde sus contratos lo permitan. Se conserva OR dentro de un filtro y AND entre filtros. La identidad única que abre una entidad sigue siendo una selección única. No se crea un sistema libre de etiquetas ni nuevas categorías de negocio para resolver la navegación.

Las opciones provienen de los contratos y catálogos actuales. Una etiqueta visible no cambia el significado de un campo o sus códigos internos. Las correcciones de clasificación pertenecen a Componentes y mantienen su auditoría.

Búsqueda dentro de la lista actual, con alcance explícito: padrón o placa en vehículos; componente y sistema en su catálogo; código o descripción en códigos ERP. No se propone un buscador universal sin un contrato de tipos de resultado. Un estado vacío conserva filtros y permite limpiarlos. Se mantiene la paginación vigente; la auditoría no justifica cambiar tamaños de página ni incorporar scroll infinito.

## Etiquetas propuestas

Son hipótesis pendientes de prueba con usuarios. Se conservan los nombres de módulos reconocidos del sistema.

| Contexto | Etiqueta actual | Propuesta | Motivo |
| --- | --- | --- | --- |
| Ficha | Por vehículo | Vehículos | Destino de consulta |
| Ficha | Por componente | Componentes en flota | Distinguir estado de gestión |
| Ficha | Comparar componentes críticos | Componentes críticos | Destino visible; la pantalla explica la comparación |
| Análisis | General | Resumen de salidas | Explicitar qué resume |
| Análisis | Por componente | Salidas por componente | Explicitar la tarea |
| Componentes | Por componente | Componentes controlados | Diferenciar entidades de códigos |
| Componentes | Por código | Códigos ERP | Diferenciar códigos de componentes |
| Componentes | Pendientes | Pendientes de clasificación | Evitar confundir con mantenimientos pendientes |
| Utilidad | Actualizar | Actualizar vista | Describir recarga de datos mostrados |
| Preventivos | Importaciones | Importar archivos | Describir la tarea |

## Recorridos para validar

| Tarea | Recorrido propuesto | Criterio de comprobación |
| --- | --- | --- |
| Consultar vehículo | Inicio → Ficha → lista inicial → vehículo | Reconoce ubicación y recupera filtros al volver |
| Consultar componente en toda la flota | Ficha → Componentes en flota → componente | No entra por error en la administración |
| Corregir un código | Componentes → Códigos ERP → código → editar | Identifica que la operación modifica datos |
| Revisar vencimientos y registrar | Preventivos → Alertas → vehículo → registro de MP | El registro conserva el contexto elegido |
| Comparar críticos | Ficha → Componentes críticos | Encuentra la tarea sin explorar otro catálogo |
| Investigar reiteraciones | Análisis → Salidas repetidas → caso | Distingue caso calculado de edición de reglas |
| Estimar demanda | Proyección → informe | Explica qué cifras responden a los filtros |

Antes de decidir, realizar una prueba de árbol y de primer clic con personas que hacen estas tareas. Registrar elección inicial, destino alcanzado, retrocesos y explicación del usuario, sin presentar resultados antes de obtenerlos. Verificar especialmente las etiquetas Componentes en flota, Componentes controlados y Pendientes de clasificación. Comprobar que ocultar el menú global no dificulta alternar módulos con frecuencia.

## Entrega y secuencia de implementación

1. Revisar la jerarquía y las etiquetas con el usuario mediante el [wireframe conceptual](information-architecture-wireframe.html). Sus datos son ficticios y no consulta la API.
2. Definir rutas y contrato de preservación del estado; resolver el servicio de rutas `/app` sin interferir con endpoints.
3. Implementar el contenedor con selector de módulo, navegación local y ruta de ancestros, empezando por Ficha. Conservar identidad visual y acciones disponibles.
4. Aplicar el patrón a los demás módulos; añadir enlaces contextuales solamente cuando origen y destino compartan la identidad necesaria.
5. Comprobar enlaces directos, recarga, Atrás/Adelante, retorno con filtros y paginación, foco, teclado y móvil. Ejecutar las pruebas y build pertinentes cuando haya implementación.

El wireframe muestra Inicio y el espacio de Ficha para revisar la jerarquía. No constituye una especificación visual final ni una decisión aprobada de arquitectura. No se modifican documentos de decisiones vigentes por presentar esta propuesta.

## Fuentes y límites de cierre

- [Handoff](../00_HANDOFF.md), [arquitectura](../../ARCHITECTURE.md), [requisitos](../requirements.md) y [decisiones](../decisions/README.md), especialmente DEC-025, DEC-031 y DEC-036.
- Contratos de [Ficha](../modules/ficha.md), [Análisis](../modules/analysis.md), [Componentes](../modules/components.md) y [Preventivos](../modules/preventivos/interface.md).
- Código: [contenedor y navegación global](../../apps/web/src/App.tsx), [Ficha](../../apps/web/src/Ficha.tsx), [Componentes](../../apps/web/src/Components.tsx), [Análisis](../../apps/web/src/Analysis.tsx), [Proyección](../../apps/web/src/Projection.tsx), [título inicial](../../apps/web/index.html) y [servicio de interfaz](../../apps/api/src/allin_api/main.py).

Auditoría documental y estructural; no acredita equivalencia con Excel ni usabilidad medida. No requiere migración de esquema ni build porque no cambia código de la aplicación. Pendientes: validación de etiquetas, preferencia por selector contextual frente a menú persistente, y detalle de rutas de entidades al implementar.

Registro: 2026-10-01, auditoría inicial y propuesta conceptual. Aprobación de implementación: solicitud expresa del usuario «implementa esta esquema».

Implementación: Inicio, navegación local, rutas bajo `/app`, estado de filtros por URL,
regreso por vista, ruta de ancestros, títulos y enlaces contextuales. Los detalles por
componente usan `entity_component` y `entity_system` para separar identidad de filtros.
Los formularios y diálogos internos conservan el flujo operativo existente. El contrato
vigente se describe en [navegación](../reference/navigation.md). La validación de nombres
con personas sigue pendiente; las pruebas funcionales no la sustituyen.

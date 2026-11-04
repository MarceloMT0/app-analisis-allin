# Auditoria de ficha tecnica y compatibilidad

Revision del 2026-10-19 solicitada por el usuario tras la primera implementacion.
Alcance: encontrar, consultar y editar un dato del padron; definir y revisar las
condiciones de uso de un codigo ERP. Se inspeccionaron el codigo, los contratos y la
app local con datos actuales, sin modificar operaciones durante la revision real.
La jerarquia final incorpora la correccion solicitada por el usuario: reglas integradas
en los codigos del componente y resultados contextuales al consultar un componente del bus.

## Hallazgos y resolucion

| Problema observado | Cambio aplicado |
| --- | --- |
| Dos desplegables nuevos interrumpian la ficha de estado; consulta y configuracion compartian una pagina extensa. | Dos pestanas: Estado de componentes y Datos tecnicos. La compatibilidad se consulta en el detalle de un componente del bus. |
| Catorce tarjetas equivalentes repetian origen, valor y auditoria y separaban marca de su modelo. | Grupos por sistema con filas compactas. Valor y Editar son prioritarios; origen y cambios se despliegan durante la edicion. |
| Para crear un valor faltante habia que abandonar la edicion y entender los alias globales. | Crear y seleccionar en el propio atributo; administracion de equivalencias queda secundaria y explicita su alcance global. |
| Aplicabilidad estaba dentro del formulario de clasificacion y frecuencias, con dos guardados de alcance distinto. | Resumen y acciones en Codigos asociados; dialogo propio por codigo para editar su regla sin perder el borrador del componente. |
| El usuario entraba a un editor de condiciones sin ver primero que reglas existian. | Cada fila de codigo muestra descripcion y resumen legible, con Editar/Definir regla y Ver vehiculos. |
| Edicion, consulta publicada, simulacion, exclusiones y seleccion masiva se acumulaban. | Editor en dos pasos; revisar resultados antes de guardar. Consulta de vehiculos separada. Exclusiones y operaciones masivas son secundarias. |
| El vocabulario exigia entender alternativas y condiciones conjuntas. | Puede usarse cuando, otra condicion (Y), otra opcion (O); resumen con nombres de valores. |
| Se ofrecian filtros de motor/caja/chasis al consultar un unico bus. | Codigo y estado en el padron; filtros tecnicos adicionales solo en la consulta de flota. |
| Para ir de un resultado o del Codigo ERP a su regla habia que buscar otra vez el componente. | Accesos contextuales al mismo componente y codigo. Las pestanas de Ficha admiten enlaces directos. |
| Lote e identificadores internos competian visualmente con la tarea. | Estado breve siempre visible, detalle de publicacion desplegable. |

## Jerarquia adoptada

```text
Ficha > Vehiculo
  Estado de componentes > detalle de componente > compatibilidad con ese bus
  Datos tecnicos > sistema > atributo > editar / restaurar

Componentes > Componente
  Datos del componente
  Codigos asociados > codigo, descripcion, compatible con
    Editar/Definir regla > condiciones > revisar y guardar
    Ver vehiculos > filtros > resultados y explicacion
  Frecuencias y controles existentes
```

Se mantiene la propiedad de cada tarea: el padron conserva sus datos y el componente
conserva sus reglas. No se crea un sexto modulo ni se duplica la gestion. Las pestañas
mantienen el borrador al alternar dentro de la entidad y admiten flechas, Inicio/Fin,
foco visible y paneles identificados. La revision masiva indica los codigos afectados y
que la simulacion corresponde a uno de ellos. Las reglas de negocio, publicaciones,
datos corregidos, planes y frecuencias mantienen su autoridad actual.

## Evidencia y limites

Se usan las pruebas de `apps/web/tests/technical-compatibility.spec.ts` para correccion,
restauracion, conflicto concurrente, borradores, enlaces, teclado, alta contextual y
revision/guardado. El smoke `npm run smoke:compatibility` consulta la flota real y simula
sin guardar, en escritorio (1440 px) y movil (390 px). Las capturas y resultados reales
se conservan en `apps/web/test-results`, excluido de Git.

Esta es una inspeccion de experiencia y una validacion funcional/visual. No se han
realizado entrevistas, card sorting ni pruebas de tareas con usuarios; no se atribuyen
mejoras de tiempos o tasas de exito a una medicion inexistente.

## Revision del 2026-10-20: maqueta simplificada aplicada

La implementacion actual sustituye el editor extenso y los dos pasos por tres pestanas
de componente, formularios independientes y simulacion automatica en contexto. El
usuario aprobo eliminar explicaciones repetidas y la confirmacion redundante de
asociacion. Etiquetas, resultados, origen y errores concretos conservan su informacion.

La agrupacion real utiliza declaraciones guardadas identicas, sin crear variantes
por descripcion. Las variantes con nombre y herencia de la maqueta y sus excepciones
ampliadas no se confunden con capacidades persistidas: siguen pendientes de un cambio
de modelo. Los contratos de frecuencia y consumo actuales conservan su autoridad.


## Ajuste posterior: variantes reales (2026-10-20)

Sustituye la limitacion de la revision anterior: Productos y uso ahora persiste
variantes con nombre y codigos que heredan su uso o declaran excepciones propias.
Editar uso en la tarjeta cambia solo la regla compartida; editar el codigo permite
seleccionar variante y modo. Nuevo codigo admite variante en un solo guardado.
Se conservan las tres pestanas, los formularios puntuales y la previsualizacion en
contexto. No se agregan parrafos instructivos ni la casilla de confirmacion eliminada.
Las frecuencias conservan el alcance componente/familia del plan y las excepciones
independientes existentes; no se declara paridad funcional total con la maqueta.

La revision con los datos reales detecto listas demasiado largas: las variantes
quedan plegadas inicialmente para mostrar los productos antes que sus codigos.

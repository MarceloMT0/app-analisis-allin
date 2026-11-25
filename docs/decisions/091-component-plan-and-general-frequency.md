# DEC-091 — Plan del componente y excepciones de frecuencia general

Aceptada. La ficha es el punto de edición de las actividades preventivas del componente.
El alcance usa componente, sistema, familia y MP exactos. Un ajuste afecta un MP de una
fila importada aunque la fila aplique a varios. Conservar sus demás MP, cantidades y
procedencia evita que una edición local cambie otros paquetes.

Quitar solo desactiva las actividades de ese alcance. Volver a incluir restaura las
actividades y cantidades vigentes del plan importado y las asociaciones guardadas en
Allin. Para asociar una actividad se puede elegir una existente en la familia o crear
una nueva. El usuario elige el código y los MP, e indica cantidad para un cambio.
Reutilizar un nombre y tipo de actividad conserva su significado sin copiar cantidades
ni repuestos de otro componente. Una misma asociación a varios MP se guarda con las
versiones de todos ellos, en una transacción, con auditoría y una solicitud de recálculo.

Las entradas manuales tienen una identidad estable distinta de las filas de Excel para
que puedan figurar en listas de ejecución. Conservar las filas importadas permite
revisar su procedencia y restaurarlas. El catálogo y el worker proyectan el mismo plan
efectivo. El worker congela los ajustes y usa las filas resultantes en las firmas de
cálculo existentes. Las publicaciones anteriores conservan su contenido. La capa de
ajustes evita reconstruir el catálogo de clasificaciones cuando no hay cambios activos.

Las excepciones técnicas de la frecuencia general se evalúan por padrón solo cuando el
código hereda esa frecuencia. Se mantiene la prioridad de las excepciones técnicas de
variante y de los valores explícitos por código o variante. Un perfil con datos faltantes
para decidir una excepción queda pendiente. La jerarquía evita que una regla general
desplace una configuración específica. Familia y MP pertenecen a las actividades del
plan. El retiro de excepciones de frecuencia por familia de DEC-076 sigue vigente.

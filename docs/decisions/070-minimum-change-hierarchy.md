# DEC-070: mínimos de cambio con herencia

Fecha: 2026-10-24. Estado: implementada. Amplía DEC-069.

Cantidad mínima en Componentes → Consumo usa la misma estructura que Frecuencias:
general del componente, ajustes por variante y excepciones por código. Las listas de
códigos empiezan cerradas e indican cuántas excepciones propias contienen.

La precedencia es código exacto > variante actual > componente/sistema > Maestro.
Sin ajuste operativo se mantiene el mínimo importado, incluido su respaldo previo
de 1 para vacío/cero. Un valor uniforme de Excel puede mostrarse como mínimo general
sin crear ajustes. Si los valores son distintos o contradictorios, no se elige una
mayoría ni se reescriben: se muestran para revisión. Los ajustes explícitos prevalecen
sobre Excel y se aplican también a códigos nuevos del mismo componente/sistema.

«Usar variante», «Usar general» y «Usar dato de Excel» quitan únicamente el ajuste del
nivel seleccionado. Las excepciones de los hijos permanecen. No existe herencia por
familia ni conversión de unidades: la comparación usa la unidad original de cada salida.
La presentación no atribuye una unidad común a valores con unidades distintas.

## Persistencia y operaciones

0029 agrega `operation_component_minimum_settings`: PK/FK al sujeto estable de componente
y sistema, mínimo general Numeric(18,6), ajustes por ID de variante, versión, actor y fecha.
Los códigos conservan su tabla y auditoría de 0028. La migración no incorpora datos
privados ni transforma mínimos o correcciones existentes. Renombrar un componente o
variante conserva sus ajustes. Eliminar una variante quita su mínimo, preserva los
códigos en el componente y conserva sus excepciones propias por código.

GET no crea sujetos o ajustes. PUT conserva el código como scope predeterminado para
clientes anteriores; admite component/variant/code. Valida lote, clasificación, versión
del ajuste y versión de variante al editarla. Un formulario obsoleto conserva su borrador
ante 409 y no reintenta escrituras automáticamente. Audita component_minimum_quantity
y avanza la revisión específica en la misma transacción.

El núcleo resuelve cantidades y orígenes. El worker captura ambos niveles operativos en
su instantánea consistente y aplica los mínimos efectivos a una copia de Maestro antes
de evaluar eventos. La asignación actual de variante solo vale si coincide con la identidad
clasificada del código. Un cambio de asociación solicita cálculo preventivo si cambia el
mínimo heredado; una excepción propia del código evita trabajo innecesario. Se conserva
el resultado publicado hasta completar el cálculo; no se reinterpreta histórico publicado.

Las frecuencias, compatibilidad y consumo siguen siendo configuraciones independientes.

## Verificación

Suite Python (278 casos) y pruebas focalizadas adicionales de movimiento/importación;
72 pruebas web y tres recorridos específicos de mínimos, incluidos restauración,
borrador ante 409 y edición en móvil. Ruff, formato, build y Alembic check conformes.
El worker sintético verifica publicación desde los tres niveles y conservación de la
evidencia de cálculos anteriores. API comprueba que un ajuste general persiste entre
lotes y cubre códigos nuevos, y que mover un código no recalcula si su excepción propia
mantiene el mínimo efectivo.

Smoke local de HIDROLINA en 1440/390 px y de las dos variantes de ACEITE MOTOR, con
edición/cancelación y sin escrituras operativas. Los nueve mínimos de HIDROLINA se
conservan: hay valores 2 y 1, y unidades GLN/LTR; el general aparece sin definir hasta
elegirlo expresamente. La tabla nueva y la de excepciones por código permanecen vacías.
Evidencia privada excluida de Git en data/local/minimum-hierarchy-20261024.

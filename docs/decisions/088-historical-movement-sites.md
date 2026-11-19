# DEC-088: Sede histórica de las salidas y alcance de stock

Fecha: 2026-11-13. Estado: aceptada.

## Significado

`Salidas.Sede` identifica la sede del bus al registrar ese movimiento. No establece
su ubicación actual, el depósito emisor ni el destino de una necesidad futura.
Flota, Programación, MP, demanda preventiva y adicional histórico siguen globales.
No se modifica el cálculo de exposición ni se reconstruye permanencia por sede.

El registro compartido `allin_contracts/site_registry.json` contiene nombres,
alias explícitos, capacidades de consulta y correspondencias: COGORNO/D001,
BERLIN/D008, MANCHAY/D011, CANTA/D007, CAMIONETA/D009. Un nombre nuevo se conserva;
no se aproxima a otro ni se le atribuye un depósito. Ausencia o vacío se representa
con identidad `__none__` y texto «Sin sede». La columna es opcional para conservar
la compatibilidad de los Excel anteriores. El original nunca se modifica.

## Preparación y consultas

La conciliación de anulaciones ocurre antes de atribuir y filtrar. Se conservan
las claves y agrupaciones operativas. Una tabla derivada separa contribuciones
netas por sede (cantidad, número de filas supervivientes, costo y procedencia)
sin dividir ni duplicar el evento operativo.

Los lectores de movimientos agregan las contribuciones seleccionadas por identidad
del movimiento antes de paginar. El contador existente de eventos, como los
conteos distintos, no es aditivo entre sedes cuando un evento participa en varias.
Las cantidades, el campo de movimientos de origen y los costos sí reconcilian
con sus hechos de origen; un costo ausente no se convierte en cero.

Repeticiones, intervalos y ventanas de líquidos se seleccionan por participación
de al menos una salida en las sedes elegidas. Se conserva la observación completa,
sus límites, validez, kilómetros, referencias y evidencias de otras sedes. Una
selección múltiple nunca duplica una observación. Sus conteos no son aditivos entre
sedes. En líquidos se indica «Ventanas con salidas en …»; no es consumo exclusivo
ni se recalculan los promedios de comparación por sede.

Cada publicación conserva sus atribuciones y el registro utilizado. Las firmas
incluyen las fuentes y la versión del registro. Los lectores resuelven productos
reutilizados; nunca enriquecen una publicación vieja durante HTTP ni la sustituyen.
Una publicación anterior sin este producto mantiene su consulta global; un filtro
de sede devuelve 409 con una explicación y requiere actualización explícita.

## Interfaz

El filtro repetible `site` se combina con OR dentro de la selección y AND con los
demás filtros. Se conserva en URL, claves de caché y regreso. Sus opciones admiten
`*` según DEC-075. La distribución del Panel permanece intacta y las tarjetas
incompatibles señalan «Global · Sede no aplica», sin recibir el filtro.

La sede de Flota se limita al historial de salidas y no cambia su resumen. Las
últimas salidas compartidas por Flota, Programación y Catálogo muestran el dato
histórico. No se añade a los formularios operativos.

## Stock

Ajuste de presentación acordado el 2026-11-13: Stock muestra solo Sede, sin
selectores de Depósito ni Sector. Los códigos conocidos se nombran según la
correspondencia declarada, y los desconocidos permanecen como opciones
individuales con su código. Se conservan los originales y lectores por depósito;
no se modifica el significado de la sede histórica de Salidas.

Sede selecciona un conjunto declarado de depósitos, congelado en la publicación
de cobertura. Los alcances se preparan desde posiciones, no sumando saldos ya
calculados. Las incidencias de otros depósitos no contaminan la selección.

La demanda permanece global. La interfaz indica «Stock de COGORNO · Demanda de
toda la flota». Seis filtros frente a diez previstos representan cuatro faltantes
para cubrir la demanda global usando ese stock, no una necesidad local de COGORNO.
No se asignan alternativas, reservas ni traslados. «Sin salidas en 90 días» sigue
siendo global por código, porque la sede de una salida no identifica su almacén.

La migración 0040 es aditiva. No rellena históricos, no carga archivos privados y
no asigna sedes vigentes a vehículos.

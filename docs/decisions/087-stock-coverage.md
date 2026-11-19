# DEC-087: Stock y cobertura con fuentes fijadas

Fecha: 2026-11-12. Estado: implementada.

Datos incorpora `/app/datos/stock`, con Cobertura, Existencias y Por revisar.
La cobertura es por código exacto y unidad verificable frente al próximo MP más
el adicional histórico de DEC-085; no suma nuevamente el histórico total.

Las posiciones conservan las once columnas originales, signo y multiplicidad.
La identidad incluye código, unidad, depósito, sector, serie y atributo. Varias
filas con esa identidad son ambiguas; ninguna se elimina o suma automáticamente.
Negativos, cantidades inválidas y unidades sin conversión quedan por revisar.
El campo Equivalente del ERP no autoriza sustituciones.

Solo una captura declarada completa para el alcance permite afirmar stock completo
o interpretar ausencia como cero. Un depósito completo no declara completo el
conjunto de almacenes. Una incidencia en otro depósito no contamina la consulta
limitada a un depósito válido. Las cantidades desconocidas no son cero.

Los códigos nuevos y reparados activos pueden aparecer como alternativas, con
compatibilidad confirmada por destinatario usando reglas congeladas. No se
asignan, no se descuentan del faltante y no se contabiliza repetidamente su stock
compartido. Los usados permanecen consultables como existencias. La proyección
continúa preparando nuevos: diez previstos, seis nuevos y cuatro reparados
compatibles mantienen cuatro de faltante y una alternativa disponible.

La captura de stock y la publicación preventiva son entradas explícitas del
producto independiente `stock_coverage`. Se conserva la fecha de ambas y se avisa
si difieren, sin reconstruir movimientos intermedios. No hay reservas, compras,
ajustes de almacén ni cambios en reglas de mantenimiento.

Importaciones añade una captura manual independiente con fecha/hora/zona y alcance
declarados. Reutiliza la revisión, confirmación, auditoría y el worker; no cambia
el lote preventivo ni otras fuentes. El puente automático conserva sus contratos;
las capturas sin alcance acreditado se tratan como parciales.

Acuerdo del 2026-11-14: el usuario confirma que el Excel manual de Stock contiene
siempre todas las existencias de todas las sedes. La carga manual asume `all` y
retira el selector de alcance; el contrato también adopta ese valor por defecto.
La fecha real continúa declarándose y se aceptan las advertencias antes de guardar.
Los alcances históricos explícitos se mantienen. La captura inicialmente parcial
se corrigió mediante una declaración nueva con el mismo archivo y fecha, sin
reescribir la publicación anterior ni duplicar cantidades. A igual fecha de captura,
prevalece la declaración más reciente por creación, no el orden aleatorio de UUID.

Se reutilizan las tablas de capturas, trabajos y resultados publicados existentes;
no hay migración. La publicación es atómica, recuperable y fijada mediante
`stockCalculation`. Los lectores no evalúan compatibilidad ni recorren ERP crudo.
Familia y padrón filtran solo el desglose, sin reducir el saldo global.

La adaptación de la captura diaria reconoce códigos compactos ERP como la misma
referencia con puntos, manteniendo sufijo y valor original. Las reglas v2 no
reinterpretan productos ni alteran publicaciones v1. Los nombres de depósitos
aportados por el usuario son etiquetas; nunca reemplazan su código en filtros,
alcances ni agrupaciones.

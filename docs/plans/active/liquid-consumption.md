# Consumo de líquidos en Ficha

Estado: implementado y publicado en la app local el 2026-11-02.

Acceso: `/app/ficha/consumo-liquidos`.

## Decisiones aprobadas

- Nueva vista Ficha → Consumo de líquidos, sin modificar Vida histórica ni alertas.
- Cambio aprobado: ranking por galones de los últimos 15.000 km, sin filtro de días.
- Referencias por promedio de otros buses con ventana completa; incluir ceros
  válidos y excluir el propio padrón. No extrapolar historiales insuficientes.
- Cambio aprobado el 2026-11-02: mostrar solo galones US y convertir litros y alias
  reconocidos usando 3,785411784 L/GLN; conservar originales y no convertir UN o vacíos.
  No mezclar cantidades desconocidas con cero. Respetar mínimo de muestra configurado.
- Histórico de seis meses, opciones tres/doce, mes actual parcial. Cantidad y tasa.
- Todos los cambios y rellenos ERP cuentan; confirmaciones MP no son consumo.

## Avance comprobado

`allin_core.liquid_consumption` incorpora evaluación determinista sobre hechos diarios,
referencias independientes de familia/flota, exclusión del propio padrón, cobertura,
calendario mensual, calidad y orden estable. Once pruebas de núcleo aprobadas.
El evaluador de periodos recibe buses elegibles y hechos de un único líquido y
publicación. La preparación compartida resuelve clasificación y procedencia antes.

## Entrega integrada

1. Preparación compartida de hechos líquidos desde la conciliación ERP por unidad,
   con anulaciones, evidencia, atribución sin duplicación y salidas inferiores al mínimo.
2. Migración aditiva desde la cabecera real (actualmente 0033): cantidades diarias,
   kilómetros diarios y evidencia tipados, índices, FK y unicidad.
3. Fase reutilizable `liquid_consumption` del worker: entradas capturadas, firma de
   dependencias, producto de origen explícito, marcador completo y publicación atómica.
4. Contratos Pydantic/TypeScript y cuatro GET bajo `/ficha/consumo-liquidos`:
   opciones, ranking, padrones/{padron}, padrones/{padron}/salidas. Publicación fijada,
   periodos 1–365 días, histórico 3/6/12 meses, paginación máxima 100, caché acotada.
5. Interfaz conservando identidad Allin: filtros, ranking 25 buses, Por revisar,
   histórico con tres series y tabla; detalle y evidencia cargados al abrir.
6. Pruebas persistencia/API/worker/web, migración y esquema, build, formato, smoke
   real, comparación de evidencia y mediciones (150 kB inicial; mediana caliente
   objetivo <300 ms). Publicación nueva antes de declarar disponibilidad.

Los seis puntos anteriores están implementados. La migración 0034 está aplicada y
`alembic check` no detecta diferencias. La publicación preventiva
`e83f12de-7908-4734-b582-2977e8175a4a` incorpora los cinco líquidos configurados y sus
unidades originales. El corte conjunto disponible termina el 2026-10-28.

Validación: suite Python completa (321 pruebas en ese pase), 77 pruebas web,
pruebas adicionales de parámetros HTTP del histórico y cantidad conocida en
grupos parcialmente inciertos, Ruff, build, formato y comprobación de esquema.
Recorrido real en navegador: ranking, gráfico, evidencia y móvil sin errores JS
ni desbordamiento de documento. Las capturas e informes son privados en data/local.

Medición real inicial de 20 peticiones: mediana ranking 28,5 ms; histórico 61,7 ms.
Opciones 1.264 bytes y mayor página de ranking 13.613 bytes, sin compresión.
Cantidades y kilómetros de una selección contrastados con evidencia/hechos diarios.
Las 309 fichas conservan sus valores; solo avanza el corte de 2026-10-29 a 2026-11-02.
Se verificaron intactas la publicación anterior y las operaciones editables.

Las nuevas lecturas no consultan filas importadas. Los grupos diarios inciertos
conservan el subtotal conocido mediante una consulta agrupada de evidencia preparada,
sin consulta adicional por bus. Las referencias continúan excluyendo esos grupos.
La tasa de Vida histórica y sus resultados no se han sustituido ni alterado.

La revisión `liquid-volume-us-gallon-v1` transforma los subtotales preparados en el
núcleo antes de calcular tasas/medianas. Reutiliza la publicación existente, preserva
la evidencia original y no altera tablas ni requiere otro cálculo preventivo.
Ranking, histórico y salidas usan GLN. El selector de unidad fue retirado de la UI.

## Revisión por recorrido y promedio

`liquid-last-15000-km-mean-v1` sustituye el periodo por días y las medianas. El lector
recupera kilómetros por bloques ampliables y agrega cantidades mediante una unión
de límites por padrón, sin consultas por bus. El núcleo conserva un borde estricto
al kilometraje de cierre del día, sin prorratear OT ni inventar horas. Ventanas
incompletas o con datos inválidos quedan Por revisar; una ventana puede abarcar más
de un año. El histórico muestra ventanas al cierre mensual, no la suma del mes.

DEC-092 aplica `liquid-last-15000-km-mean-v2` a las lecturas sobre esos mismos
hechos diarios. Los días sin registro aportan 0 km. Las ventanas siguen exigiendo
15.000 km de recorrido disponible y los registros inválidos siguen Por revisar.

Validación real: Aceite motor tiene 260 buses comparables y 48 por revisar. Se
contrastaron todos los promedios de pares, la suma de evidencia y el borde de km.
Medianas calientes de 20 consultas: ranking 27,5 ms; histórico 62,1 ms. Primera
carga fría: 923 ms y 3,86 s. Los informes privados conservan valores exactos y origen.

## Optimización posterior de cargas

El índice compacto compartido de distancias elimina lecturas y ordenaciones
repetidas por líquido/mes. El histórico copia solo el padrón consultado. Se
mantienen los resultados exactos, las ventanas y las referencias. La auditoría
de carga del 2026-11-02 documenta metodología, límites, pruebas y antes/después:
histórico de seis meses 2,52 s → 0,78–1,29 s en primera carga y 52 ms → 12–19 ms
en caliente. No requiere migración ni recálculo de publicaciones existentes.

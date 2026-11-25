# Datos locales privados

Este directorio contiene datos de ejecucion local y esta excluido de Git, salvo este documento.

Los lotes de fuentes se guardan en:

```text
data/local/sources/batches/<ID_LOTE>/
```

Cada lote es inmutable y contiene solamente los siete XLSX aprobados para el piloto de Preventivos y un manifiesto con hashes. No guardar aqui la unica copia de una fuente, no editar los XLSX desde la aplicacion y no forzar su incorporacion a Git.

Ver la [política de retención local](../../docs/retencion-local.md) para pruebas,
entregas, publicaciones de PostgreSQL y medición del espacio libre en Windows.

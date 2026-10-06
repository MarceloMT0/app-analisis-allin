# Fixtures privadas

Esta carpeta puede contener copias controladas de los cuatro XLSM y de fuentes necesarias para pruebas locales de equivalencia. Su contenido esta excluido de Git.

No coloques aqui la unica copia de una fuente. Usa datos anonimizados para pruebas ordinarias y reserva las bases reales para validaciones controladas.

Archivos de referencia esperados cuando una prueba completa los requiera:

- `Ficha Repuestos.xlsm`
- `Analisis Repuestos.xlsm`
- `Seguimiento Preventivos.xlsm`
- `Proyeccion Repuestos.xlsm`

La ubicacion puede cambiar mediante `ALLIN_PRIVATE_FIXTURES` en `.env`.


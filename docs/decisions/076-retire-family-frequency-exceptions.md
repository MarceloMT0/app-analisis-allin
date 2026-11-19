# DEC-076: Retirar las excepciones de frecuencia por familia

Fecha: 2026-11-04. Estado: aprobada por solicitud del usuario; aplicación local.

Las excepciones heredadas por familia y código de `family_frequencies` pertenecen
al modelo anterior. Se retiran de la configuración operativa y de su editor. El
resolutor las ignora incluso si recibe un JSON antiguo; una ausencia en esa capa
ya no impide utilizar una frecuencia general válida. Se conserva la prioridad de
excepción técnica de variante > ajuste de código > variante > componente > respaldo
anterior, sin crear valores generales a partir de las excepciones retiradas.

La API rechaza la acción retirada `family_frequency` y no publica sus valores.
Las excepciones técnicas nuevas no admiten la condición `family`; sus demás
características y validaciones continúan vigentes. Las URL antiguas con
`frequencyFamily` se limpian sin abrir un formulario ni cambiar datos. Las futuras
vistas no deben recrear la edición o la resolución de excepciones por familia.
La adaptación histórica no puede volver a generarlas; si necesitara esa capa,
aborta y requiere definir una frecuencia de los niveles actuales.

El retiro de datos se realiza mediante
`scripts/retire_family_frequency_exceptions.py`, limitado a
`localhost:5434/allin_analisis`. Primero exporta un archivo privado con todos los
campos de las configuraciones afectadas y SHA-256. Para aplicar, exige que el
estado coincida con el respaldo, bloquea las filas, vacía solo esa capa, incrementa
versiones y audita cada configuración. Conserva los demás campos y encola los
recálculos existentes. La operación completa es transaccional e idempotente.
El modo predeterminado solo genera la revisión; `--apply` realiza el retiro.

La columna se mantiene vacía por compatibilidad de esquema; no se introduce una
migración de datos privados en Alembic. Los respaldos, auditorías y publicaciones
históricas conservan la evidencia anterior. No se modifican fuentes importadas,
planes, secuencias de MP ni reglas de compatibilidad. La frecuencia del plan sigue
siendo respaldo cuando no existe un ajuste operativo; retirarla sería otra decisión.
No se actualiza oficina, la otra instalación ni repositorios remotos.

Esta decisión sustituye únicamente la capa de excepciones por familia/código y su
adaptación de DEC-073. El resto de esa decisión y los contratos del plan continúan
vigentes. Ver [registro de aplicación y comprobaciones](../reviews/retire-family-frequencies-2026-11-04.md).

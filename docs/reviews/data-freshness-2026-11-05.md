# Fechas de Salidas y Kilometraje en la barra superior

Se sustituye «Entorno local» por un icono de información con las fechas de los
últimos registros publicados de Salidas y Kilometraje. Abre con cursor, foco o
toque; cierra con Escape, al salir o mediante un toque exterior. Se retira la
franja «Publicado el… / Datos calculados · consulta de solo lectura» de Estado de
piezas, conservando su publicación fija y actualización manual.

La consulta HTTP se realiza bajo demanda. Respeta `partsCalculation`,
`vehicleCalculation` y `criticalCalculation`; sin selección usa la publicación
actual. Reutiliza resultados preparados y el origen del producto Analysis cuando
corresponde. No lee todas las salidas o lecturas originales, no recalcula ni
escribe operaciones. Una fecha ausente se mantiene ausente; estas fechas máximas
no garantizan cobertura de todos los buses hasta ese día.

## Verificación

- Dos pruebas API aisladas aprobadas: fechas, origen reutilizado, publicación
  fija, ausencia de fechas y errores de identificador. Se comprueba que no haya
  escrituras ni consultas a las fuentes masivas.
- 59 pruebas web aprobadas de Ficha, Compatibilidad técnica y el nuevo icono,
  incluidos carga bajo demanda, teclado, móvil, errores y publicación fija.
- Ruff, build, formato y `alembic check` aprobados; sin cambios de esquema.
- Navegador real en 8002 a 1440 y 390 px: apertura con cursor, teclado y toque,
  Escape, consulta bajo demanda, publicación fija y ajuste sin desbordamiento.
  Ambas fuentes mostraron 28 oct. 2026 en la publicación consultada. Sin errores
  JavaScript ni solicitudes de escritura.

La ampliación de las pruebas detectó una respuesta simulada sin `publications`
en pruebas de Compatibilidad técnica. Se reprodujo con y sin el nuevo icono y se
protegió la lectura opcional de ese campo para mantener visible la aplicación.

Evidencias privadas excluidas de Git: `data/local/data-freshness-20261105/` y
`data/local/parts-cards-20261105/`. Reinicio y verificación limitados a esta copia:
API/web 8002, PostgreSQL 5434, base `allin_analisis`. No se modifican datos
operativos, legacy, otra instalación, oficina ni repositorios remotos.

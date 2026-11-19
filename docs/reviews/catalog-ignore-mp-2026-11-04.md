# Catálogo sin comparación de clasificación con MP — 2026-11-04

El usuario pidió dejar de comparar el catálogo con los MP y reducir su protagonismo.
DEC-077 retira la comparación de palabras entre componente y actividad del plan.
Se eliminan la heurística, sus auxiliares y el tipo `activity_mismatch` de los
contratos HTTP/TypeScript. La regla deja de generar avisos, estados pendientes y
contadores tanto en navegación nueva como anterior; no se oculta solo en React.

Se conservan los conflictos reales del maestro y los avisos de configuración
operativa. Las referencias importadas y las asignaciones permanecen intactas.
Las pruebas de navegación usan un conflicto real de clasificación; un enlace
antiguo del aviso retirado muestra que ya no está vigente y conserva el regreso.
AGENTS.md, requisitos, módulo, API, traspaso y plan registran la decisión para
futuras vistas. Las etapas restantes del plan conservan su estado.

## Comprobaciones

- 74 pruebas Python aprobadas: 51 de núcleo/configuración y 23 de regresión de
  catálogo, compatibilidad, planes, clasificación y búsquedas. Se comprueba que
  diferencias de actividad no generan revisión; los conflictos reales conservan
  su lugar en la cola antes de paginar. Las lecturas no crean auditoría, trabajos
  ni correcciones y conservan el contenido importado.
- 64 pruebas web aprobadas: 63 de Catálogo y el caso adicional de enlace MP antiguo.
- Build, formato, Ruff y `git diff --check` aprobados.
- Alembic sin diferencias: `0039_alert_query_indexes`, sin migración.
- API/web real 8002: el ejemplo queda Correcto y conserva 80.000 km, componente,
  sistema, versión y referencias del plan. Con observaciones pasa de 48 a 10
  códigos; los restantes contienen `frequency_current_missing`. No se emite el
  tipo retirado. El código del ejemplo queda fuera de esa cola.
- Navegador real, escritorio y móvil: estado y frecuencia correctos, enlace antiguo
  resuelto y regreso a la consulta conservado, sin escrituras ni errores JavaScript.
  El favicon devolvió un 404 ajeno a esta regla en la apertura inicial.
- Huellas de 39 tablas operativas y secuencias idénticas antes/después. No se
  modificaron datos, clasificaciones, frecuencias, planes ni publicaciones. No se
  encolaron recálculos: el aviso se generaba al consultar y se renovó al reiniciar
  la API. La app queda encendida con sus scripts propios y la preparación vigente.

Trabajo limitado a esta copia (8002, PostgreSQL 5434/allin_analisis). Sin cambios en
legacy, XLSM, fuentes originales, oficina, otra instalación ni remotos. Se conservaron
los cambios previos del árbol; no se crearon commits ni referencias nuevas.
Evidencia privada excluida de Git: `data/local/catalog-ignore-mp-20261104/`.

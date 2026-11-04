# Pendientes autorizados — Ficha y frecuencias (2026-11-02)

El usuario autorizó aplicar todos los pendientes acumulados:

1. Quitar Familia únicamente de Pendientes de clasificación.
2. Quitar del detalle Ficha la explicación de salida ERP/verificación física.
3. Atajo «Componente ↗» al componente correspondiente.
4. Mostrar km recorridos junto a cada porcentaje de vida en Ficha, especialmente críticos.
5. Intervención por padrón/componente sin salida ERP: reparación, vida renovada desde
   kilometraje de intervención; 50 % de frecuencia nueva por defecto, editable y observación.
6. Campañas reutilizables con varios componentes, nuevos o reparados, y ejecución por
   padrón/fecha/km. Nuevo 100 %, reparación 50 %, editable. Sin movimientos ficticios
   contables ni cantidades de consumo. Auditoría, versiones, anulación y publicación worker.
7. Integrar frecuencias de todos los componentes en general/variante/excepciones. Preservar
   diferencias actuales por familia/código y ambigüedades. Quitar «Ver valores anteriores».

Estado: implementados los siete pendientes. Migración 0035 aplicada. Frecuencias
adaptadas en 964 componentes/sistemas con 458.281 comparaciones iguales. Repetición
idempotente: cero cambios. Publicación real completada: 3449e43b-99e4-4599-a147-10309a30e60b.
No se crearon campañas ni intervenciones reales: sus altas, ejecuciones y anulaciones
se probaron con datos sintéticos aislados; el navegador real operó en modo de solo lectura.


Diseño de integración: operaciones persistentes con migración aditiva desde 0034,
captura en manifiesto existente, reglas core para elegir última evidencia entre ERP/MP
e intervención, misma publicación para todas las vistas de Ficha. Las intervenciones
no alteran Salidas ni consumo/histórico ERP. Cada reparación renueva desde su km;
una evidencia posterior real sustituye su vigencia. Conservar intervención/auditoría.

Frecuencias: revisar valores efectivos por familia y código antes de convertirlos.
No asignar una frecuencia válida a casos actualmente ambiguos ni perder ajustes editados.
La forma de representar excepciones heredadas debe mantenerse editable y trazable.

Validación: core y API de intervenciones/ejecuciones, concurrencia 409, idempotencia,
campañas por varios padrones, prevalencia de evidencias y equivalencia de frecuencias;
web pertinente, Ruff, formato, build, migración y alembic check. Publicación real mediante
worker y smoke read-only de los módulos, fuentes privadas excluidas de Git.


## Evidencia de cierre

- Suite completa: 352 pruebas Python aprobadas. Incluye publicación de intervención,
  anulación y conservación de los resultados previos con el worker real sobre SQLite.
- 48 pruebas web aprobadas de Ficha/Componentes/compatibilidad/campañas, creación y ejecución múltiple.
- Smoke de 22 recorridos reales y revisión visual adicional de formulario móvil y
  frecuencias integradas; sin errores de página ni desbordamiento del documento.
- Ruff, formato web, build, alembic check; datos y capturas privados fuera de Git.
- Informe privado de adaptación en data/local/frequency-adaptation-20261102-applied.json;
  prueba de idempotencia y smoke en data/local. Auditorías persistentes con origen.

El modo conserva condiciones por familia/código cuando sustituirlas por atributos
no garantiza equivalencia; la vida general usa el valor conocido más frecuente,
con menor valor en empate. Nuevas configuraciones sin excepción heredan la general.

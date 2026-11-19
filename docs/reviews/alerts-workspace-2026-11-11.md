# Alertas — 2026-11-11

Presentación de Bandeja y Criterios de severidad con los patrones aprobados de
Flota/Datos. Reutiliza los lectores, simulaciones, acciones, estados y versiones.
No cambia detección, umbrales, activación, episodios ni cálculo del worker.

- Bandeja: contadores globales por tipo, búsqueda con `*`, componente, atención,
  vistas rápidas y páginas de 25. Conserva el orden del servidor.
- Detalle: toda la fila abre magnitud, contexto, enlaces canónicos, evidencia bajo
  demanda, formulario versionado e historial. Cierre fuera/Escape, foco y borrador
  protegido. Respuesta incierta bloquea otro envío.
- Criterios: ámbito, tipos, umbrales y previsualización antes de guardar; conserva
  motivo y borrador ante conflicto, protege cambio de ámbito y navegación.
- Navegación atómica: abrir/cerrar conserva `offset`; `alertsCalculation` y
  `alert_case` recuperan la consulta al recargar. `alertsReturn` valida ruta interna.
- API aditiva: `GET /alertas/resumen?calculation_id=…` consulta esa publicación y
  su lote, con 422/404 para identificadores inválidos. Sin parámetro conserva su
  comportamiento. No hay migración.

## Verificación

La línea base de cuatro pruebas de atención, filtros/páginas y configuración
pasaba antes de editar. Se verifican 11 recorridos de navegador con API interceptada:
evidencia bajo demanda, motivo obligatorio, conflicto, permisos, filtros, segunda
página, recarga, retorno/foco, borradores al salir/cambiar ámbito, respuesta incierta,
publicación inválida, actualización explícita y recuperación con comentario.

16 pruebas de API/reglas aprobadas, incluyendo resumen fijado A tras publicar B y
rechazo de cálculo inexistente/mal formado/de otro tipo. Build, formato, Ruff y
`alembic check` verificados; sin cambios de esquema.

Comprobación real solo GET/HEAD: bandeja, detalle, evidencia y criterios. Anchos
1440, 1024, 390 y 320 px sin desbordamiento horizontal; un título principal.
Capturas privadas en `data/local/reports/alerts-2026-11-11`. Se conserva la base
operativa y no se ejecutan acciones ni simulaciones reales para demostrar la vista.

Límite: Inicio conserva el selector visual aprobado; su resumen operativo y el
cierre transversal de la etapa 7 siguen pendientes. Los cálculos y declaraciones
técnicas conservan sus publicaciones y autoridad propias; el detalle no afirma
instalación física a partir de una salida ERP.

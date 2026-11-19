# Tres vistas sectoriales del Panel

Entrega local del 2026-11-12 en web/API 8002, PostgreSQL 5434 y `allin_analisis`.

El selector Vista añade tres presentaciones sobre los lectores publicados:

| Vista | Indicadores | Gráficos y detalle |
| --- | --- | --- |
| Flota y componentes | Buses afectados; posiciones vencidas, próximas y sin último cambio | Estado operativo por familia, vencimientos por componente y tabla de prioridades |
| Mantenimiento | Por atender, vencidos, próximos y por revisar | Estados por familia, siguientes MP por semana y programación por bus |
| Repuestos | Necesidades preventivas, costo conocido, por resolver y padrones involucrados | Costos preventivo/histórico, necesidades por semana, total por producto/unidad y pendientes |

Las necesidades son las publicadas por sus respectivos contratos. No se suman
cantidades de unidades distintas ni demanda histórica total y preventiva. Un costo
conocido no se presenta como presupuesto completo. Los ámbitos temporales siguen
visibles en las tarjetas: período, corte y horizonte según el lector.

Las plantillas son geometrías de presentación, no respuestas cacheadas ni nuevas
reglas de negocio. No usan tarjetas dependientes de productos aún no migrados.
Conservan los filtros globales/locales y las métricas aplicadas; no introducen
restricciones ocultas ni cambian automáticamente la publicación.

Mi distribución conserva `allin.analysis.layout.v1`. Alternar plantillas no escribe
esa preferencia. `dashboardView=fleet|maintenance|supplies` conserva la vista en URL.
Personalizar o intercambiar contenido de una plantilla inicia un borrador; Guardar
lo confirma como Mi distribución y Cancelar vuelve a la plantilla original.
Cambiar de vista protege cambios pendientes mediante el guard existente. Se retira
el acceso aislado Usar resumen ejecutivo, sustituido por el selector común.

## Verificación

- 31 escenarios aprobados de contenedores, vistas, rejilla y panel. Incluyen
  geometrías válidas, vuelta al diseño personal, recarga, filtros/publicación,
  borrador protegido y guardado explícito de una plantilla.
- Build TypeScript/Vite, formato y `alembic check` aprobados; sin migración.
- 22 pruebas de núcleo/API de demanda histórica aprobadas. La revisión real
  encontró un fallo previo al agregar un adicional desconocido junto a un MP
  conocido. Se evita convertir `None` a Decimal: conserva el MP, el adicional y su
  costo siguen nulos y el grupo se marca parcial. La cascada respeta esos nulos.
  Se cubren indicador, tabla, costo y cascada; no cambia la tasa ni la proyección.
- Navegación real con métodos distintos de GET/HEAD bloqueados: tres vistas,
  lectores correctos, sin errores JavaScript ni escrituras tras aplicar la corrección.
- Revisión de 1440, 1024, 390 y 320 px sin desbordamiento horizontal. Los indicadores
  usan tres filas, o cuatro en Repuestos, para que título, valor y cobertura sean legibles.
- Evidencia y capturas privadas en `data/local/dashboard-views/`, ignorado por Git.

Sin endpoints nuevos ni cambios de worker, reglas, datos operativos, legacy o instalación de oficina.
Se reinició únicamente el supervisor de esta copia para cargar la corrección del lector.
Sin commits, ramas, etiquetas o remotos.

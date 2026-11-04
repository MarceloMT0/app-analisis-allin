# Alertas severas

DEC-074 añade una sección principal con Bandeja y Configuración. La ruta anterior
`/app/preventivos/alertas` abre la misma bandeja filtrada por vencimientos de MP.
Los endpoints anteriores y sus casos legacy permanecen disponibles.

## Reglas

Solo se publican incidentes demostrables de buses operativos. Configuración global
y por identidad estable componente/sistema, sin excepciones por código o variante:

| Tipo | Umbral inicial |
| --- | --- |
| Incompatibilidad | Salida neta positiva expresamente incompatible o excluida |
| Consumo de líquidos | Al menos 2 veces el promedio comparable de otros buses |
| Salidas próximas | Menos del 20% de vida; varias unidades al menos 2 veces el cupo |
| Vencimiento | Al menos 150% de la vida efectiva |

Consumo usa el mismo lector preparado y evaluador de Ficha: 15.000 km completos,
galones US, promedio familiar con muestra suficiente o flota como respaldo,
exclusión del propio padrón y ceros válidos. No usa la mediana de Salidas repetidas.
Una referencia cero o cantidad/kilometraje inciertos no genera un caso severo.

Salidas reutiliza los casos publicados, concilia anulaciones y agrupa códigos del
mismo par de OTs. La coincidencia de líneas o proximidad por días no basta.
El inicio es 30 días inclusivos hasta el corte de activación; no es una ventana
móvil que borre pendientes. Los líquidos se tratan en Consumo, sin doble aviso.

Vencimientos usa la vida efectiva publicada de componentes e intervenciones.
Los MP extraordinarios comparan exceso con el intervalo de repetición o primer
hito nominal; no usan el odómetro total como denominador. Faltantes no son vencimientos.

## Compatibilidad prospectiva

La activación crea una referencia técnica/declaraciones y vigencia desde el primer
día completo siguiente en Lima. Los cambios posteriores conservan valores anteriores.
Una corrección con known_since comienza el siguiente día completo en Lima; un cambio descubierto en una
importación cierra la referencia anterior en su último corte observado y deja el
intervalo incierto sin evaluar. Las declaraciones nuevas comienzan el siguiente
día completo. Cada ocurrencia referencia una instantánea inmutable.

Se evalúan únicamente movimientos netos publicados, nunca cruces de todo el Maestro.
Sin regla, perfil desconocido o asociación contradictoria, el resultado es indeterminado.
La activación no acusa incompatibilidades históricas con el motor actual.

## Atención y episodios

AlertCase y DerivedAlertOccurrence se amplían mediante 0037–0038; 0039 completa los
índices por componente y referencias sin reescribir migraciones ya aplicadas. AlertAction conserva
su historial. La condición detectada/no detectada/indeterminada es independiente de
Pendiente/Revisada/En curso/Resuelta/Descartada. Resolver o descartar requiere motivo.
Guardar exige versión y publicación vigentes, con 409 y conservación del borrador.

Un recálculo no borra acciones ni reabre hechos idénticos. Consumo y vencimientos
abren un episodio nuevo tras desaparición comprobada y reaparición con datos nuevos,
o un nuevo anclaje de mantenimiento. Una interrupción de datos no prueba desaparición.
Las atendidas muestran «La condición persiste» cuando corresponda. Las claves usan
identidad estable del componente y datos semánticos de eventos, no lote ni fila Excel.

## Publicación y operación

`operational_alerts` es un trabajo específico del worker con bloqueo y recuperación
existentes. Congela revisiones, reglas y referencias a productos preparados. Espera
dependencias vigentes y publica transaccionalmente; un fallo conserva el resultado
anterior. Las simulaciones son trabajos asíncronos aislados, sin crear incidentes ni
modificar publicaciones. Guardar exige una simulación del mismo borrador y versiones.

La revisión classification distingue cambios técnicos de clasificación de la revisión
catalog, que también contiene disponibilidad. Palabras clave y disponibilidad por sí
solas no invalidan productos de Alertas. Atender cambia solo la revisión alerts.

Activación local, separada de Alembic e idempotente:

```powershell
uv run alembic upgrade head
uv run python scripts/activate_operational_alerts.py
uv run python scripts/activate_operational_alerts.py --apply
```

El script está limitado a 5434/allin_analisis. La revisión sin --apply revierte sus
cambios; la aplicación crea la configuración inicial y solicita publicaciones al
worker. No es un instalador ni una actualización de oficina.

La bandeja pagina 25 casos (máximo 100), fija calculation_id y carga evidencia solo
al abrirla. El estado pequeño de publicaciones informa de una versión nueva; el
usuario actualiza la vista completa. Evidencia de líquidos lee hechos preparados;
ningún endpoint consulta import_source_rows. Solo administradores escriben según
la autenticación y permisos existentes. No incluye correo ni WhatsApp.

El worker prepara la búsqueda por códigos, descripciones ERP y OTs desde los
resúmenes y evidencia publicada, también para consumo de líquidos. Las consultas
de bandeja no recorren movimientos para completar esa búsqueda.
La preparación del worker asigna identidad persistente a componentes nuevos presentes
en Ficha y espera la compatibilidad correspondiente antes de publicar sus alertas.

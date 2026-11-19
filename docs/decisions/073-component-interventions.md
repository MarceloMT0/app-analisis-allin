# DEC-073 — Intervenciones externas, campañas y frecuencias integradas

Fecha: 2026-11-02. Estado: aceptada por el usuario.

Ficha admite reparar o reemplazar un componente sin salida ERP. Es una operación
de mantenimiento explícita; no crea movimientos de almacén, costes ni cantidades
de consumo. Se identifica por padrón, componente y sistema, con código opcional.

La vida se renueva desde fecha y kilometraje de la intervención: nuevo usa el 100 %
de la frecuencia de nuevo y reparación el 50 %, salvo km expresamente asignados.
Falta de frecuencia válida exige introducir una vida positiva, no inferirla. Una
reparación posterior no vuelve a dividir automáticamente la vida ya reparada.

Campañas guardan plantillas versionadas de trabajos por componente. Su ejecución
admite varios padrones y fechas/kilometrajes individuales. Cada resultado conserva
condición, vida, base, observaciones y nombre de campaña; editar la plantilla no
modifica ejecuciones anteriores. La auditoría identifica su versión y cálculo base.

La consulta nueva de Campañas (2026-11-10) separa Definición, Buses e Historial.
No existe asignación previa de participantes: solo lista padrones con registros
de la campaña, incluidos anulados para conservar acceso histórico. El núcleo compara
la definición actual por componente/sistema/condición exactos con el último registro
activo. Cuenta presencia de componentes, sin afirmar cumplimiento de cantidades.
Los cambios de plantilla no reescriben registros anteriores. Registrar o anular
conserva las mismas operaciones y protecciones existentes.

Registros y anulaciones usan actor, auditoría, versión y cola existentes. La ejecución
es atómica e idempotente por petición; no repite movimientos al reenviarse. Anular
conserva el registro y solicita otra publicación. No se elimina historia.

El worker captura estas operaciones en su manifiesto MVCC. Ficha y paquetes usan
la última evidencia válida entre ERP, confirmaciones MP e intervenciones. Una
evidencia posterior sustituye la intervención vigente; empates fecha/km favorecen
la intervención explícita en el progreso, mientras que intervalos de código mantienen
la revisión por orden ambiguo. Reemplazo externo cierra el uso del código previo;
reparación renueva vida sin inventar un cambio físico de código.

No se reescriben Análisis, vida histórica ERP ni Consumo de líquidos. Los porcentajes
de Ficha se acompañan de kilómetros recorridos. El detalle enlaza «Componente ↗»
y ofrece registrar la intervención; la gestión transversal está en
Ficha → Intervenciones y campañas.

Las frecuencias heredadas se presentan en general/variante/excepciones. Una carga
operativa separada de Alembic conserva ajustes explícitos, usa el valor conocido más
frecuente como general (menor valor en empate) y conserva diferencias/ausencias por
familia y código como excepciones. Se exige equivalencia antes de guardar; ambiguos
siguen Por revisar. Los grupos de excepciones admiten editar/restaurar general con
control de versión. Una general nueva puede aplicar a configuraciones futuras sin
excepción; las conocidas con ausencia quedan explícitamente pendientes.

Persistencia aditiva: migración 0035 desde 0034; tablas de campañas/intervenciones
y JSON tipado de excepciones por familia/código en la configuración existente.

La capa de excepciones por familia/código descrita arriba fue retirada por
[DEC-076](076-retire-family-frequency-exceptions.md). El resto de esta decisión sigue vigente.

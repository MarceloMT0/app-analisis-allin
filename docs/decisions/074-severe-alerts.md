# DEC-074: Alertas severas transversales

Estado: aprobada por el usuario; implementación local.

Una única sección principal reúne incompatibilidades prospectivas, consumo alto,
posibles salidas duplicadas/próximas y vencimientos severos. Los umbrales iniciales
son 2 veces el promedio de líquidos, 20% de vida para repetición, 2 veces el cupo
y 150% de vida para vencimiento. Reutiliza reglas y hechos existentes; datos
insuficientes no se elevan a alertas graves.

Configuración versionada global y por componente/sistema. Worker dedicado y
simulación asíncrona con el mismo evaluador. La publicación referencia sus productos
inmutables; no se combinan lotes o dependencias desactualizadas.

La vigilancia de compatibilidad comienza el siguiente día completo de Lima después
de activar, con referencias temporales prospectivas. El inicio de salidas próximas
es 30 días inclusivos hasta el corte de activación. Se conserva el histórico de Análisis.

Atención humana y condición calculada son independientes. Cerrar no altera las
fuentes ni reabre automáticamente en cada cálculo. Se amplían casos, ocurrencias
y acciones existentes, conservando sus versiones anteriores. No se actualiza oficina.

Contrato y comandos: [Alertas](../modules/alerts.md).

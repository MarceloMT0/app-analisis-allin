# Ficha tecnica y compatibilidad por padron

Contrato de la primera entrega, aprobado en DEC-062 y ampliado por DEC-067. La familia
conserva planes y ciclos MP; la frecuencia actual admite componente/variante/codigo.
La configuracion tecnica decide la compatibilidad actual de cada codigo;
no valida retrospectivamente salidas ni bloquea registros de MP.

## Datos y autoridad

Los atributos se leen de Flota en `import_source_rows`: motor, modelo, chasis, marca/tipo
y modelo de caja, direccion, diferencial, corona, combustible, marca y familia.
No se extraen caracteristicas interpretando el nombre de una familia.

`technical_values` y `technical_aliases` identifican valores por atributo. Solo se
normalizan espacios y mayusculas automaticamente; otras equivalencias son alias
explicitos. Los alias deben permanecer dentro de un atributo y no pueden formar ciclos.
Las declaraciones y correcciones conservan su significado al resolver un alias.

La administración compartida de valores y alias está en
`/app/catalogo/tecnicos`: búsqueda con `*`, filtro de atributo y páginas de 50
valores. Reutiliza el editor y las operaciones existentes; el perfil de consulta
solo ve el listado. Datos técnicos del bus conserva sus correcciones y ofrece
un enlace contextual al catálogo con regreso seguro mediante `technicalReturn`.
La creación puntual de un valor faltante dentro de la corrección sigue compartiendo
la misma operación; no es otro editor de equivalencias. Los borradores no salen
de memoria y la navegación requiere descarte explícito.

`operation_vehicle_technical_corrections` superpone un atributo de un padron, nunca
una fila importada. Conserva valor, estado (informado, desconocido o no aplica), motivo,
version, actor, fecha y comienzo de conocimiento. La correccion activa prevalece sobre
cada nuevo Excel; las diferencias quedan visibles. Restaurar desactiva la correccion,
sin borrar auditoria. Las versiones obsoletas devuelven HTTP 409.

Esta entrega conoce configuraciones actuales. No inventa fechas historicas de montaje
ni aplica la configuracion de hoy a salidas de anos anteriores.

## Declaraciones

Un sujeto estable en `operation_compatibility_subjects` identifica componente y sistema,
y guarda las exclusiones compartidas. `operation_compatibility_policies` identifica una
declaracion por codigo, sus alternativas, evidencia y version. Renombrar el componente
conserva ese sujeto. Reclasificar un codigo no traslada automaticamente su aprobacion:
su resultado queda en Conflicto hasta que se revise y guarde su nueva asociacion.

- Alternativas: OR; condiciones dentro de cada alternativa: AND; valores de una
  condicion: OR. Las condiciones referencian valores de catalogo o padrones explicitos.
- Un codigo configurado es incompatible cuando todas sus alternativas pueden
  descartarse. Otro motor o modelo no queda autorizado por semejanza o por exclusion.
- Una alternativa verdadera basta aunque falten datos de otra alternativa.
- Una condicion falsa descarta su alternativa aunque otra condicion carezca de datos.
- Las exclusiones verdaderas producen No aplica. Conflictos de asociacion quedan
  visibles. Sin declaraciones activas: Sin regla definida. Si faltan datos relevantes:
  Pendiente de datos. Los otros resultados son Compatible e Incompatible.
- Las equivalencias de clasificacion, sustitutos, plan y frecuencias no implican
  compatibilidad. Las politicas existentes por familia se conservan separadas.

El editor permite guardar varios codigos en una sola transaccion y encola un unico
trabajo. Una version obsoleta revierte toda esa operacion. La simulacion evalua un
codigo en la flota actual, devuelve conteos y pagina resultados sin escribir operaciones.

## Publicacion

El evaluador puro vive en `allin_core.compatibility`. El trabajo
`component_compatibility` reutiliza la cola y bloqueo asesor del worker; no recalcula
vida historica ni preventivos. `CalculationRun` usa un tipo propio y los resultados
se guardan en `derived_technical_profiles` y `derived_component_compatibility`.

El worker captura entradas consistentes y sus versiones antes de calcular. Publica
todos los perfiles y cruces de codigos configurados en una transaccion. Un fallo
mantiene el calculo anterior. Las consultas de compatibilidad seleccionan su propio
tipo de calculo y exclusivamente el lote publicado vigente. Una importacion terminada
encola su compatibilidad; durante esa espera se muestra Pendiente de calculo y nunca
se presentan resultados de otro lote como actuales.

La interfaz distingue datos guardados de resultados publicados y muestra Actualizacion
pendiente, Calculando, Actualizado o fallo. Las consultas por codigo sin declaracion
explican Sin regla definida sin materializar todo el Maestro por toda la flota.

## Aceites: inicializacion autorizada

Solo para clasificacion efectiva ACEITE MOTOR / MOTOR:

- 15W40: motor FPT.
- 10W40: las marcas actuales Cummins, Weichai y MWM convertido, declaradas una por una.
- Inicialmente el combustible electrico se excluia. DEC-067 sustituye esa excepcion:
  Electrico se selecciona como otra opcion; sin seleccion es incompatible si la regla
  puede descartarse con los datos disponibles.

Se reconocen guiones, espacios y mayusculas. Se utilizan las descripciones ERP y,
cuando no existen, la del Maestro. Viscosidades distintas o contradictorias quedan
pendientes. No se cambian clasificacion, descripciones, frecuencias ni Excel.

Primero revisar el informe privado; luego aplicar con los mismos comandos:

```powershell
uv run python scripts/seed_oil_compatibility.py --report data/local/technical-compatibility/oil-preview.json
uv run python scripts/seed_oil_compatibility.py --apply --report data/local/technical-compatibility/oil-applied.json
```

La inicializacion es idempotente y nunca sobrescribe una politica existente, aunque
este desactivada o cambie la descripcion. Codigos nuevos y descripciones modificadas
se muestran como propuestas pendientes junto a Codigos asociados. El usuario puede completar
manualmente las compatibilidades de cualquier otro componente.

## Interfaz y API

Ficha > Vehiculo tiene dos pestanas: Estado de componentes (entrada inicial) y Datos
tecnicos. Datos tecnicos agrupa motor, caja/chasis, direccion,
diferencial/corona e identificacion. Cada dato se edita en su contexto; permite crear
un valor faltante y seleccionarlo antes de guardar la correccion. El origen y la auditoria
se consultan dentro de la edicion. Las equivalencias globales quedan en un apartado
secundario de administracion, separado de las correcciones del padron.

Componentes > detalle organiza Productos y uso, Frecuencias y Consumo. En Productos
y uso, las variantes con nombre contienen varios codigos ERP. La regla compartida
se mantiene en la variante; cada codigo elige Uso compartido o Compatibilidad especifica.
Cambiar una variante no sobrescribe las excepciones. Seleccionar Sin variante conserva
una declaracion propia cuando se guarda. Las exclusiones de No aplica siguen siendo
del componente/sistema y el editor identifica expresamente ese alcance.

`operation_component_variants` conserva identidad, sujeto, nombre normalizado, alternativas,
estado, actor, fecha y version. Cada politica tiene una asociacion opcional por FK y
`inherit_variant`; una restriccion impide heredar sin variante. `allin_core.resolve_variant`
resuelve la regla efectiva antes de evaluar. El worker congela nombre, identidad y version
de variante junto a la declaracion; las publicaciones previas no cambian. Asociaciones
entre sujetos distintos se rechazan. Renombrar componente conserva sujeto y variantes.
Los cambios y asignaciones se auditan y solicitan solo el calculo de compatibilidad.
Una version obsoleta devuelve 409, tambien al simular uso heredado.

La migracion 0020 es aditiva y no contiene datos. `scripts/organize_oil_variants.py`
revisa y organiza solo las declaraciones iniciales de aceite sin ediciones (version 1),
con evidencia de la carga autorizada y reglas identicas dentro de cada viscosidad.
Requiere informe en data/local y --apply explicito; no cambia compatibilidades, no
sobrescribe variantes editadas y es idempotente. Los demas codigos quedan Sin variante.

El editor de uso presenta condiciones y previsualizacion en una sola pantalla. Para
catalogos cortos usa casillas visibles; para listas largas, el selector multiple con
busqueda. La simulacion se solicita con una demora de 300 ms y queda asociada a una
instantanea de las condiciones, versiones y pagina. Una respuesta anterior no habilita
Guardar uso para un borrador cambiado. Cambiar entre Regla de uso y Ver vehiculos
conserva las condiciones. Se bloquea el guardado hasta obtener una simulacion vigente;
un error de simulacion o de concurrencia conserva el formulario para corregir o reintentar.

Mas opciones contiene exclusiones compartidas del componente, estado, motivo y copia
explicita a otros codigos. Si se seleccionan varios, muestra los codigos cuyas reglas
se reemplazaran; los totales de simulacion corresponden al codigo abierto. La interfaz
conserva el estado de publicacion y las propuestas de aceite pendientes en un desplegable.
Las explicaciones de negocio y procedencia siguen en el detalle de los resultados.

Ver vehiculos consulta exclusivamente el codigo de la fila elegida, con filtros adicionales
por motor, caja y chasis. En Ficha, el detalle de un componente del bus muestra únicamente
el atajo «Compatibilidad en Componentes» a su detalle en Productos y uso. No monta ni
consulta resultados, filtros o editores de compatibilidad dentro del bus.
Los resultados describen la configuracion tecnica actual, separada de la evidencia
historica de movimientos. El detalle de Codigo ERP tambien permite Gestionar compatibilidad.
Los codigos nuevos deben guardarse antes de definir su compatibilidad. Renombrar el
componente actualiza el identificador del dialogo en la URL y conserva las politicas.
Historial incorpora datos tecnicos, catalogos y declaraciones; las rutas y regresos se
mantienen.

El diagnostico y los limites de validacion se registran en la
[auditoria de experiencia](../reviews/technical-compatibility-ux.md).

- `GET/POST /ficha/catalogo-tecnico`: catalogos y alta de valores.
- `POST /ficha/catalogo-tecnico/alias`: alta/cambio versionado de un alias.
- `GET/PATCH /ficha/padrones/{padron}/datos-tecnicos`: procedencia y correccion parcial.
- `POST /ficha/padrones/{padron}/datos-tecnicos/restaurar`: atributo y version a restaurar.
- `GET/POST /preventivos/componentes/compatibilidades`: consulta y alta.
- `PUT /preventivos/componentes/compatibilidades/{id}`: edicion versionada.
- `POST /preventivos/componentes/compatibilidades/lote`: declaraciones atomicas.
- `POST /preventivos/componentes/compatibilidades/simular`: simulacion sin guardar.

La consulta filtra componente, sistema, codigo, padron, estado, motor, caja y chasis; pagina
con offset/limit (maximo 100). Devuelve estado de publicacion, reglas guardadas,
evidencia del resultado y versiones. La API no ejecuta importaciones ni calculos masivos
en HTTP. El alcance sigue siendo local, un usuario, sin nueva autenticacion.

## Verificacion

Pruebas sinteticas en `tests/core/test_compatibility.py`,
`tests/api/test_compatibility_api.py` y `apps/web/tests/technical-compatibility.spec.ts`.
Cubren motores y cajas, logica de alternativas, desconocidos, electricos, versiones,
restauracion, alias, simulacion, operaciones atomicas, cambios de lote, reclasificacion
y fallos sin publicacion parcial. Las migraciones 0018 y 0019 son aditivas; no contienen
datos privados. Los respaldos, informes y capturas reales permanecen en rutas excluidas.


Las palabras clave de variante son una ayuda de clasificacion independiente
(DEC-066). No se usan en el evaluador tecnico ni conceden compatibilidad por coincidencia.
Al asociar explicitamente un codigo sugerido, se asigna su variante con herencia de
la declaracion compartida vigente; las otras declaraciones no se modifican.

DEC-067 agrega compatibilidad general por componente en `operation_component_workspace`.
Sin declaracion propia ni variante, un codigo del mismo sujeto la hereda. Los resultados
virtuales usan `version=0` e `inherited_component=true`; al crear una excepcion, el
cliente envia `expected_version=null`, no cero. No se materializa una politica propia
para cada codigo. La simulacion usa `inherit_component=true` para evaluar esa herencia;
un borrador vacio que elimina la regla general no simula la regla anterior.
El electrico se ofrece junto a los motores mediante una alternativa explicita de
combustible ELECTRICO; no hay exclusion automatica de aceite por electrico. El proceso
`scripts/normalize_electric_oil_usage.py` revisa/aplica solo la exclusion inicial exacta
ACEITE MOTOR/MOTOR, preserva las demas exclusiones y registra auditoria.


### Alternativas de repuesto en Programación

Por solicitud del usuario, el detalle de repuesto de Programación consulta una lista
compacta de alternativas vigentes para un único bus/componente/sistema. No monta el
editor ni la matriz de compatibilidad. Usa resultados publicados del mismo lote de la
consulta preventiva y comprueba revisiones técnicas, reglas y clasificación; omite códigos
retirados. Ver `preventivos/next-maintenance.md` y el lector `repuestos-compatibles` en
`../reference/api.md`. La evidencia histórica de instalación permanece separada.

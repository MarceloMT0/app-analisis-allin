# Stock completo para todas las sedes

El usuario confirmó que el reporte actual y los Excel de Stock futuros incluyen
todas las existencias de todas las sedes. StockImport envía `scope.kind=all` sin
selector; el contrato usa `all` cuando se omite ese campo. La confirmación mantiene
la fecha y las advertencias. Se conserva la lectura de alcances explícitos anteriores.

El archivo ya cargado se procesó por el flujo auditado como una nueva declaración
completa, manteniendo los bytes, fecha, filas y signos originales. La publicación
parcial anterior permanece consultable y no se agregan entre sí las cantidades de
capturas distintas. La preparación automática elige la declaración creada más
recientemente si coincide la fecha de captura. No cambia el esquema ni las reglas
de unidades, conciliación, compatibilidad, alternativas o demanda.

## Comprobaciones

- 31 pruebas de núcleo, captura, API y Stock aprobadas. Cubren el valor por defecto,
  idempotencia frente a `all` explícito, corrección de alcance sin reescritura de
  capturas, selección de la declaración más reciente y preservación de incidencias.
- 14 pruebas de navegador aprobadas; la carga interceptada comprueba el envío
  automático de `all`, confirmación de fecha, advertencias y ausencia del selector.
- Build TypeScript/Vite, formato, Ruff y Alembic check correctos.
- Revisión real a 1440, 390 y 320 px: formulario sin desbordamiento, alcance legible,
  aviso de captura parcial retirado en la nueva publicación, cero errores JS.
  Navegación real limitada a GET/HEAD. Detector visual del archivo modificado sin hallazgos.

La advertencia de fechas distintas conserva su significado: declarar un reporte
completo no cambia su fecha ni reconstruye los movimientos posteriores. Posiciones
ambiguas, negativas y unidades no convertibles siguen por revisar. Las pestañas
fijadas a una publicación anterior requieren Actualizar datos o el enlace nuevo.
Evidencia privada en `data/local/stock-complete-20261114/`, ignorada por Git.

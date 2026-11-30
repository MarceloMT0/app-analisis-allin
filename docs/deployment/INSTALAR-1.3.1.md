# Instalar Allin 1.3.1 con los datos compactados

La versión 1.3.1 usa el índice existente en la pantalla «Por revisar». El
paquete de datos compactados reúne la misma información de Stock histórica
en el formato compartido que usa la aplicación para las publicaciones nuevas.

## Archivos de traslado

- `appAllin-Oficina-1.3.1-win-x64.zip` y su archivo `.sha256`.
- `appAllin-Datos-Compactos-2026-11-30.zip` y su archivo `.sha256`.

Copia los cuatro archivos juntos usando un medio privado. Sigue los pasos de
[instalación en Windows](INSTALAR-1.3.0.md) con esos nombres de archivo. Conserva
el parámetro `-PreserveData` en `Instalar.ps1`. El agente de la laptop puede
retirar la instalación anterior después de verificar las huellas y el espacio.

## Capacidad para el uso previsto

El instalador comprueba un mínimo de 40 GiB libres en la unidad de Allin. Deja
margen para descomprimir el volcado, construir los índices y alojar las fuentes
y el programa. Puedes conservar los ZIP en otra unidad durante la instalación.

En modo oficina, el worker comprueba por separado el espacio libre antes de
procesar importaciones y recálculos. La reserva vigente es el doble del
tamaño de PostgreSQL más 8 GiB, con un mínimo de 16 GiB libres. El informe
`shared\capacity.json` calcula la reserva con la base de esa laptop. El
servidor web puede servir los datos publicados mientras el worker espera espacio.

Tras instalar, ejecuta `Verificar.ps1`. Compara una publicación reciente y
otra histórica de Stock, con filtros y paginación. Para usar la página desde
otros equipos, distribuye el paquete de cliente y abre el acceso de red
según el procedimiento de instalación.

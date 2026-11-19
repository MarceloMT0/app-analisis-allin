# Sustitución completa de la instalación anterior

Aclaración del usuario del 2026-11-12: la entrega 1.2.0 debe sustituir la instalación
anterior. Al finalizar deben quedar únicamente la aplicación nueva, su BD y los
componentes/datos que utiliza. La conservación de la BD y versiones anteriores
descrita en ACTUALIZAR-1.2.0.md es temporal, durante la comprobación del cambio.
Esta aclaración sustituye la retención permanente de esas copias instaladas.

El ZIP de programa y el de datos de la entrega ya verificada siguen siendo válidos.
No hace falta volver a exportar la BD ni recompilar. Este complemento añade la
limpieza final al trabajo del agente que tiene acceso real a la PC de oficina.

## Secuencia de sustitución

1. Aplicar la entrega con datos según ACTUALIZAR-1.2.0.md. Durante la importación
   puede haber dos BD: esto permite terminar y comprobar la nueva antes de retirar
   la anterior. El requisito temporal de espacio del instalador sigue vigente.
2. Comprobar la versión activa, esquema, datos transferidos, cuentas, navegación y
   acceso desde otra PC. Verificar la política automática de solo KM/salidas.
3. Identificar los elementos antiguos por las referencias reales: active.json,
   server.env, data-switch-1.2.0.json, fuentes referenciadas por la BD activa y
   configuración de servicios/tareas. No usar fechas antiguas como criterio de borrado.
4. Finalizar la sustitución retirando la BD anterior identificada en el estado del
   cambio, las carpetas de versiones inactivas y los fuentes/capturas exclusivos
   de esa instalación que no estén referenciados por la BD nueva. Retirar también
   candidatos extraídos, temporales y ZIPs de transferencia que ya no sean necesarios.
5. Mantener la recuperación comprimida fuera de las carpetas de instalación; si se
   conserva en OneDrive, usar su opción de liberar espacio después de comprobar
   la subida. No borrar el archivo sincronizado para liberar únicamente la copia
   local: eso también eliminaría el respaldo en la nube.
6. Comprobar nuevamente servicios, página, usuarios y actualización KM/salidas.
   Informar tamaño final, espacio recuperado y cualquier resto antiguo identificado.

El usuario ya ha autorizado esta limpieza de la instalación reemplazada. No pedir
otra confirmación solo por retirar sus copias antiguas una vez comprobado el cambio.
Si una ruta o BD corresponde a otra aplicación o no está identificada, informar
ese caso concreto y continuar con los elementos identificados de appAllin.

## Elementos necesarios que se conservan

- La BD nueva y sus fuentes, operaciones, publicaciones y auditoría.
- La versión activa de appAllin y sus dependencias.
- Los servicios, runtime compartido, PostgreSQL, configuración, cuentas y URL que
  utiliza la versión nueva. Retirar la BD antigua mediante PostgreSQL, con su nombre
  comprobado; shared/postgres y los archivos internos del clúster siguen en uso.
- Las automatizaciones originales de extracción de KM/salidas, sus bases y recibos,
  Excel/Chrome/OneDrive y las tareas de las que depende la actualización.

Para una eliminación recursiva de carpetas en Windows, resolver y comprobar antes
las rutas absolutas y que no sean la versión activa, el directorio del clúster ni
rutas compartidas/referenciadas por la aplicación nueva. Pausar únicamente el trabajo
propio de appAllin que pudiera cambiar esas referencias durante la limpieza y
restablecerlo al terminar. No cerrar procesos o tareas de otras aplicaciones.

## Prompt actualizado para el agente de oficina

> El objetivo es sustituir por completo la instalación anterior de appAllin con
> la entrega 1.2.0 y la BD incluida de este equipo. Esta instrucción actualiza el
> prompt anterior: conservar la BD y las versiones antiguas es solo temporal.
> Usa el ZIP ya entregado y aplica Actualizar.ps1 con -DataPackage según su manual.
> Conserva cuentas, URL/HTTP y los procesos originales de extracción necesarios.
> Habilita automáticamente únicamente salidas y kilometraje; stock queda pausado.
> Después de comprobar que la nueva versión y su BD funcionan, completa la limpieza:
> retira la BD anterior identificada por el estado del cambio, todas las versiones
> inactivas, los datos/fuentes/capturas exclusivos de la instalación retirada y los
> temporales, candidatos y archivos de transferencia que ya no hagan falta.
> El resultado debe ser una única aplicación instalada y una única BD de negocio
> activa, sin una segunda copia de la aplicación antigua ocupando espacio.
> Conserva solo las dependencias y datos que usa la nueva instalación. No confundas
> runtime/servicios compartidos o las automatizaciones corporativas con restos viejos.
> La recuperación comprimida puede quedar fuera de la instalación; libera su copia
> local de OneDrive una vez sincronizada, sin eliminar el respaldo de la nube.
> La limpieza de la instalación reemplazada ya está autorizada; no solicites otra
> confirmación genérica. Comprueba nombres, referencias y rutas antes de retirar.
> Devuelve INFORME-RETORNO-1.2.0.md indicando versión/BD activas, elementos retirados,
> espacio recuperado, ocupación final y estado de la actualización KM/salidas.

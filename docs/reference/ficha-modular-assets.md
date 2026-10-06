# Kit visual de Ficha modular

Fecha: 2026-10-02. Recursos integrados en la opción 4 aprobada por el usuario. El kit se encuentra en `apps/web/public/assets/ficha-modular/`.

## Contenido

- `preview.html`: lámina de revisión sin datos operativos, con seis módulos, sistemas adicionales, controles y estados.
- `manifest.json`: inventario de los 31 SVG, procedencia, tamaños y colores de referencia.
- Iconos de sistemas: Motor, Dirección, Frenos, Neumático, Embrague, Refrigeración, Eléctrico, Hidráulico/lubricación, Poleas/fajas y Otros sistemas.
- Iconos de acciones y datos: vehículo, kilometraje, combustible, fecha, mantenimiento, búsqueda, filtros, entrada/evidencia, despliegue, regreso, lista, actualización, selección, cierre, módulos y documento.
- Estados: atención/vencido, próximo, revisar, vigente (reutiliza selección), sin registro y sin referencia. Siempre deben acompañarse de texto; los dos últimos no representan componentes saludables.
- `bus-urbano.png`: ilustración individual de bus rojo y gris, con transparencia, reutilizada del recurso generado previamente con `image_gen` integrado. Es una representación decorativa del tipo de bus, no una fotografía identificada del padrón actual.
- `logo-allin-group.png`: copia sin cambios del logo oficial existente.
- `LICENSE-LUCIDE.txt`: licencia de los SVG exportados de la dependencia instalada.

Motor, Dirección y Poleas/fajas son vectores propios con el mismo trazo que Lucide. Dirección y Poleas/fajas reutilizan la geometría existente en Ficha. Los demás SVG se exportan de Lucide sin añadir dependencias. No se generan imágenes raster para los iconos: deben conservar nitidez al cambiar de tamaño.

## Uso

`Ficha.tsx` presenta el bus individual en el resumen del vehículo. `VehicleModules.tsx` utiliza los SVG mediante máscaras CSS de `vehicle-modules.css`, conservando su color y nitidez. Los módulos se construyen con los sistemas reales del snapshot, incluidos Eléctrico y Poleas/fajas cuando existen. La lámina `preview.html` permanece como referencia visual sin datos operativos.

Los SVG usan `currentColor`, lienzo de 24 × 24 y trazo de 1.8. Tamaños orientativos: 40 px en módulos, 18 px en filas y 20 px en controles. Como SVG inline heredan el color del contenedor; mediante `<img>` debe usarse un color explícito o una máscara CSS. En React se pueden seguir usando las importaciones existentes de Lucide; los archivos son también utilizables como recursos independientes.

El naranja de referencia es `#bd4c26`, sobre `#fff1e9`. Fondos, etiquetas, bordes, indicadores de progreso, divisores y estados de interacción deben construirse con CSS y datos reales. El generador incluye una lámina de ejemplo de este tratamiento, sin incorporar nuevas reglas, rutas de aplicación ni registros operativos.

Regeneración del paquete vectorial desde `apps/web`: `node scripts/generate-ficha-visual-kit.mjs`. El generador preserva la ilustración PNG ya guardada. Después, aplicar Prettier al script, `preview.html` y `manifest.json` si corresponde.

Verificación: build y formato correctos; lámina revisada en navegador a 1200 px. Bus y logo mantienen su transparencia, y los seis módulos muestran iconos vectoriales consistentes. La captura queda en `data/local/ficha-modular-kit.png`, excluida de Git. No se modificaron datos, esquema, fuentes originales ni referencias legacy.

## Prompt de la ilustración reutilizada

Modo: herramienta integrada `image_gen`, con fondo transparente. Se guardó en el proyecto sin modificar el original generado. Las fotos de referencia aportadas por el usuario permanecen fuera del repositorio.

```text
Generate a preview illustration for the Ficha card in Allin fleet management homepage. Images 1,2,3 are vehicle design and livery references ONLY, ignore their environments. Image 4 is the illustration style reference; replace its generic white coach and van with the specified real urban buses. Subject: One classic urban city bus faithfully based on the Modasa bus in reference photos 1 and 3: tall flat front windshield, broad silver gray central front fascia, paired round headlights in dark housings, central black grille, red bumper and red lower side skirt, red roof cap, dark charcoal window band, long silver gray body. Three-quarter front view with front on right and long side extending left. No van. Match the existing asset's polished semi-flat editorial illustration style, subtle shaded volume, precise clean shapes and restrained dark outlines. Prioritize recognizability of the supplied buses and their red/silver/black livery. Full vehicles uncropped, all mirrors and wheels inside canvas, centered wide 3:2 composition with breathing room. Genuine transparent background. No road, landscape, buildings, flowers, plants, horizon, decorative background, cards or UI. No invented text or signage, no route letters, no brand logos or license numbers. Only isolated bus illustration with very subtle contact shadow. Professional enterprise interface asset readable at 240 pixels wide.
```

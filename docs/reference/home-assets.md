# Recursos visuales de Inicio

## Inicio reorganizado: dibujos uniformes (2026-11-11)

El usuario aprobó tarjetas horizontales como la opción 3 y pidió sustituir las
imágenes por dibujos con un estilo uniforme. Se generaron cinco recursos mediante
`image_gen` integrado, con fondo transparente. Son decorativos; títulos y enlaces
son HTML accesible. No se cambia el logo oficial ni los recursos del Inicio clásico.

Los originales PNG se conservan en [el archivo de diseño](assets/home/illustrated/).
La aplicación publica las versiones `-256.webp` y `-512.webp` desde
`apps/web/public/assets/home/illustrated/`.

| Nombre | Contenido |
| --- | --- |
| `flota` | Dos buses urbanos rojos y plateados |
| `catalogo` | Filtro, alternador y disco de freno |
| `mantenimiento` | Lista de comprobación, llave y engranaje |
| `datos` | Portátil con tabla y base de datos |
| `alertas` | Campana naranja con aviso |

El navegador carga WebP adaptado al tamaño de la tarjeta. Regenerar las
codificaciones, preservando dibujo y transparencia, con:

```powershell
uv run --with pillow python scripts/optimize_home_illustrations.py
```

Prompt común final (cada llamada añade el asunto de su fila):

```text
Create a production illustration asset for the Allin internal fleet-management homepage. The attached UI mockup is a reference ONLY for the object selection and Allin terracotta/red, sage and charcoal colors. IMPORTANT stylistic change: draw everything as a charming polished 2D cartoon / animated-film editorial illustration, hand-drawn-looking clean dark sage outlines of uniform weight, softly cel-shaded flat shapes, muted warm colors, friendly rounded geometry, modest details. NOT photorealistic, NOT glossy 3D, NOT a photograph, NOT an app screenshot. The whole illustration collection must look drawn by the same illustrator. Calm professional rather than childish, no smiling faces or eyes. Consistent three-quarter perspective, objects centered, generous clear padding of at least 12% on ALL edges. Landscape composition, 3:2 aspect, clean transparent background with only a very subtle drawn ground shadow. Isolated illustration only, no card, no background rectangle, no border, no logo, no lettering, no titles. Palette: warm terracotta #bf491f, red #d94e34, gray sage #dfe8e1, cream #faf5e9, deep charcoal #263c33, medium gray for metal, same soft upper-left light. Subject:
```

Asuntos finales:

```text
flota: Two friendly red and silver city buses parked side by side, three-quarter front view. Buses recognizable as modern public transit, red lower body, silver upper body, dark charcoal windows. No passengers.
mantenimiento: A maintenance checklist clipboard, large chrome wrench diagonally across its base and a single small gear. Clipboard has three simple orange checkmarks, no text.
catalogo: A neat small collection of bus spare parts: one cylindrical pleated air filter, one alternator and one brake disc. Clear distinctive silhouettes.
datos: An open compact laptop with simple spreadsheet rows, next to a small database cylinder with two orange accent bands. Screen has abstract rows and tiny bus silhouette, absolutely no text.
alertas: A single friendly orange notification bell with a small round cream exclamation badge, subtle little ringing accent strokes. Same drawn cartoon style as other objects, not a realistic glossy 3D object.
```

Comprobaciones: build y formato; revisión en navegador a 1440, 1024, 390 y 320 px,
enlaces de las cinco tarjetas, foco y navegación por teclado. Capturas privadas en
`data/local/reports/home-2026-11-11`. La prueba existente de adaptación clásica de
Catálogo (`components.spec.ts:680`) falla en su primera apertura de ACEITE MOTOR,
antes de visitar Inicio; no se modifica ese editor en esta entrega. Sin cambios
de esquema, API, reglas ni datos operativos.

## Recursos de la navegación clásica

Fecha: 2026-10-01. Diseño aprobado: fusión de las opciones 1 y 5, con fondo neutro simple.
Las rutas de las ilustraciones clásicas describen el estado histórico. Los archivos
se conservan en el historial de Git con la etiqueta `pre-reorganizacion-app-20261104`.

## Logo oficial

`apps/web/src/assets/logo-allin-group.png` es una copia sin modificar del archivo proporcionado por el usuario: `C:/Users/marce/Documents/Allingroup/Brand Allingroup/allin group logo/logoAllin.png`. Conserva proporciones y transparencia. Se usa en Inicio y en la cabecera de los módulos.

## Ilustraciones

Generadas con el modo integrado `image_gen` (sin CLI), solicitando fondo transparente. Los archivos originales se copiaron sin modificación a `apps/web/public/assets/home/`. Las imágenes son decorativas; las tarjetas contienen los títulos y enlaces accesibles.

### ficha

Archivo final: `apps/web/public/assets/home/ficha.png`.

Actualización aprobada: dos buses urbanos, clásico y eléctrico, con carrocería gris, franja inferior roja, techo frontal rojo y ventanas oscuras. Las tres fotos aportadas por el usuario sirven como referencia de vehículos; la ilustración anterior aporta el estilo. Se reemplazó el recurso por la opción 2 generada, sin modificar el archivo original ni incorporar las fotos de referencia al repositorio.

Verificación: build TypeScript/Vite correcto y revisión visual en la aplicación integrada a 1440 y 390 px. El recurso mantiene su transparencia sobre la tarjeta blanca. Las capturas y el respaldo de la ilustración anterior permanecen en `data/local`, excluidos de Git.

Prompt final:

```text
Generate a preview illustration for the Ficha card in Allin fleet management homepage. Images 1,2,3 are vehicle design and livery references ONLY, ignore their environments. Image 4 is the illustration style reference; replace its generic white coach and van with the specified real urban buses. Subject: Two urban city buses together: larger classic Modasa-style bus from reference photos 1 and 3 in three-quarter front view, plus a smaller modern electric city bus from reference photo 2 beside it, both same silver gray middle body, vivid red lower skirt and red front roof cap, dark window band. The modern bus has smooth rounded front and large glass door. Balanced compact group; no van. Match the existing asset's polished semi-flat editorial illustration style, subtle shaded volume, precise clean shapes and restrained dark outlines. Prioritize recognizability of the supplied buses and their red/silver/black livery. Full vehicles uncropped, all mirrors and wheels inside canvas, centered wide 3:2 composition with breathing room. Genuine transparent background. No road, landscape, buildings, flowers, plants, horizon, decorative background, cards or UI. No invented text or signage, no route letters, no brand logos or license numbers. Only isolated bus illustration with very subtle contact shadow. Professional enterprise interface asset readable at 240 pixels wide.
```

### analisis

Archivo final: `apps/web/public/assets/home/analisis.png`.

Prompt final:

```text
Create a single isolated raster illustration asset for the analisis module of the Allin fleet management homepage. Match the coordinated semi-flat editorial illustration style of the supplied homepage reference: refined vector-like shapes with subtle shaded volume, confident dark forest charcoal outlines, neutral white and light gray objects, small burnt-orange #c55427 accents. Subject: An open charcoal laptop showing a simple burnt-orange and forest bar chart and donut chart, clean screen with no text or numbers. Compact balanced centered group, occupy 85% of canvas width and 75% height, wide 3:2 composition, all objects completely inside frame. Genuine transparent background. NO interface, cards, logo, lettering, labels, text, plants, leaves, flowers, trees, mountains, clouds, landscape, horizon, road, decorative background shapes or scenery. Only the requested functional objects. Crisp polished professional enterprise illustration, restrained detail, not a photograph or cartoon mascot.
```

### preventivos

Archivo final: `apps/web/public/assets/home/preventivos.png`.

Prompt final:

```text
Create a single isolated raster illustration asset for the preventivos module of the Allin fleet management homepage. Match the coordinated semi-flat editorial illustration style of the supplied homepage reference: refined vector-like shapes with subtle shaded volume, confident dark forest charcoal outlines, neutral white and light gray objects, small burnt-orange #c55427 accents. Subject: A standing white desk calendar with orange binding rings and a large charcoal metal wrench leaning beside it. No readable text. Compact balanced centered group, occupy 85% of canvas width and 75% height, wide 3:2 composition, all objects completely inside frame. Genuine transparent background. NO interface, cards, logo, lettering, labels, text, plants, leaves, flowers, trees, mountains, clouds, landscape, horizon, road, decorative background shapes or scenery. Only the requested functional objects. Crisp polished professional enterprise illustration, restrained detail, not a photograph or cartoon mascot.
```

### componentes

Archivo final: `apps/web/public/assets/home/componentes.png`.

Prompt final:

```text
Create a single isolated raster illustration asset for the componentes module of the Allin fleet management homepage. Match the coordinated semi-flat editorial illustration style of the supplied homepage reference: refined vector-like shapes with subtle shaded volume, confident dark forest charcoal outlines, neutral white and light gray objects, small burnt-orange #c55427 accents. Subject: A black vehicle tire, orange pleated oil filter, silver brake disc and two small mechanical nuts, neatly grouped. Compact balanced centered group, occupy 85% of canvas width and 75% height, wide 3:2 composition, all objects completely inside frame. Genuine transparent background. NO interface, cards, logo, lettering, labels, text, plants, leaves, flowers, trees, mountains, clouds, landscape, horizon, road, decorative background shapes or scenery. Only the requested functional objects. Crisp polished professional enterprise illustration, restrained detail, not a photograph or cartoon mascot.
```

### proyeccion

Archivo final: `apps/web/public/assets/home/proyeccion.png`.

Prompt final:

```text
Create a single isolated raster illustration asset for the proyeccion module of the Allin fleet management homepage. Match the coordinated semi-flat editorial illustration style of the supplied homepage reference: refined vector-like shapes with subtle shaded volume, confident dark forest charcoal outlines, neutral white and light gray objects, small burnt-orange #c55427 accents. Subject: A standing white maintenance planning calendar with orange binding rings, a dark-rimmed clock and a short dotted timeline with three orange check marks. Compact balanced centered group, occupy 85% of canvas width and 75% height, wide 3:2 composition, all objects completely inside frame. Genuine transparent background. NO interface, cards, logo, lettering, labels, text, plants, leaves, flowers, trees, mountains, clouds, landscape, horizon, road, decorative background shapes or scenery. Only the requested functional objects. Crisp polished professional enterprise illustration, restrained detail, not a photograph or cartoon mascot.
```



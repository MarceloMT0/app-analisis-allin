import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { mkdir, writeFile, copyFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import lucide from 'lucide-react';
const {
  Disc3,
  Wind,
  CircleDot,
  Thermometer,
  Zap,
  Droplets,
  Wrench,
  BusFront,
  Gauge,
  Fuel,
  CalendarDays,
  TriangleAlert,
  Search,
  ListFilter,
  ChevronRight,
  ChevronDown,
  ArrowLeft,
  List,
  RefreshCw,
  Check,
  X,
  LayoutGrid,
  Clock3,
  CircleHelp,
  CircleSlash,
  Info,
  FileText,
} = lucide;

const root = fileURLToPath(new URL('../', import.meta.url));
const destination = join(root, 'public/assets/ficha-modular');
await mkdir(destination, { recursive: true });
const entries = [
  ['frenos', 'Frenos', Disc3, 'sistema'],
  ['neumatico', 'Neumático', Wind, 'sistema'],
  ['embrague', 'Embrague', CircleDot, 'sistema'],
  ['refrigeracion', 'Refrigeración', Thermometer, 'sistema'],
  ['electrico', 'Eléctrico', Zap, 'sistema'],
  ['hidraulico', 'Hidráulico / lubricación', Droplets, 'sistema'],
  ['otros-sistemas', 'Otros sistemas', Wrench, 'sistema'],
  ['bus', 'Vehículo', BusFront, 'accion'],
  ['kilometraje', 'Kilometraje', Gauge, 'accion'],
  ['combustible', 'Combustible', Fuel, 'accion'],
  ['fecha', 'Fecha de corte', CalendarDays, 'accion'],
  ['mantenimiento', 'Mantenimiento', Wrench, 'accion'],
  ['buscar', 'Buscar', Search, 'accion'],
  ['filtrar', 'Filtros', ListFilter, 'accion'],
  ['entrar', 'Entrar / evidencia', ChevronRight, 'accion'],
  ['desplegar', 'Desplegar', ChevronDown, 'accion'],
  ['volver', 'Volver', ArrowLeft, 'accion'],
  ['lista', 'Ver lista', List, 'accion'],
  ['actualizar', 'Actualizar', RefreshCw, 'accion'],
  ['seleccion', 'Seleccionar', Check, 'accion'],
  ['cerrar', 'Cerrar / limpiar', X, 'accion'],
  ['modulos', 'Cambiar módulo', LayoutGrid, 'accion'],
  ['evidencia', 'Evidencia', FileText, 'accion'],
  ['atencion', 'Vencido / atención', TriangleAlert, 'estado'],
  ['proximo', 'Próximo', Clock3, 'estado'],
  ['revisar', 'Revisar', Info, 'estado'],
  ['sin-registro', 'Sin registro', CircleHelp, 'estado'],
  ['sin-referencia', 'Sin referencia', CircleSlash, 'estado'],
];
const properties = { width: 24, height: 24, strokeWidth: 1.8, 'aria-hidden': true };
const icons = entries.map(([id, label, Icon, category]) => ({
  id,
  label,
  category,
  source: 'Lucide',
  svg: renderToStaticMarkup(createElement(Icon, properties)),
}));
const customSvg = (body) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
icons.push(
  {
    id: 'motor',
    label: 'Motor',
    category: 'sistema',
    source: 'Vector propio, bloque de motor',
    svg: customSvg(
      '<path d="M4 9h3l2-3h7l2 3h3v9h-5l-2-3H7v-3H4zM10 3h5M12.5 3v3M1 8v6M1 11h3M21 11h2v5h-2"/>',
    ),
  },
  {
    id: 'direccion',
    label: 'Dirección',
    category: 'sistema',
    source: 'Vector propio basado en SteeringWheelIcon existente',
    svg: customSvg(
      '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2"/><path d="M12 10V3M10.4 13.2l-5.7 4.1M13.6 13.2l5.7 4.1"/>',
    ),
  },
  {
    id: 'poleas-fajas',
    label: 'Poleas y fajas',
    category: 'sistema',
    source: 'Vector propio basado en PulleyBeltIcon existente',
    svg: customSvg(
      '<circle cx="7" cy="12" r="3"/><circle cx="17" cy="12" r="3"/><path d="M7 9h10M7 15h10"/>',
    ),
  },
);
for (const icon of icons) await writeFile(join(destination, `${icon.id}.svg`), icon.svg + '\n');
await copyFile(
  join(root, 'node_modules/lucide-react/LICENSE'),
  join(destination, 'LICENSE-LUCIDE.txt'),
);
await copyFile(
  join(root, 'src/assets/logo-allin-group.png'),
  join(destination, 'logo-allin-group.png'),
);
const manifest = {
  version: 1,
  design: 'Ficha modular, opción 4',
  generatedOn: '2026-10-02',
  icons: icons.map(({ svg, ...icon }) => ({ ...icon, path: `${icon.id}.svg` })),
  illustrations: [
    {
      path: 'bus-urbano.png',
      decorative: true,
      source:
        'image_gen integrado; ilustración previa de bus clásico aprobada como referencia de estilo',
    },
  ],
  logo: 'logo-allin-group.png',
  usage: {
    strokeWidth: 1.8,
    sizes: { tile: 40, row: 18, control: 20 },
    color: 'currentColor',
    accent: '#bd4c26',
    accentSurface: '#fff1e9',
  },
};
await writeFile(join(destination, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
const byId = new Map(icons.map((icon) => [icon.id, icon]));
const cards = ['motor', 'direccion', 'frenos', 'neumatico', 'embrague', 'refrigeracion'];
const gallery = (items) =>
  items.map((icon) => `<div class="sample">${icon.svg}<span>${icon.label}</span></div>`).join('');
await writeFile(
  join(destination, 'preview.html'),
  `<!doctype html>
<html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Allin · Kit visual de Ficha modular</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f9f8;color:#24342f;font:15px/1.5 system-ui,sans-serif}main{max-width:1180px;margin:auto;padding:32px}header{display:flex;justify-content:space-between;align-items:center;gap:24px}header img{width:280px;height:auto}header span{color:#78847f;font-size:13px}h1{font-size:28px;margin:26px 0 4px}h2{font-size:18px;margin:24px 0 12px}p{color:#718078;margin:0 0 20px}.identity{display:flex;align-items:center;gap:24px;padding:12px 24px;background:white;border:1px solid #e1e6e2;border-radius:12px}.identity img{width:240px;height:150px;object-fit:contain}.identity strong{display:block;font-size:22px}.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.tile{display:flex;align-items:center;gap:20px;background:white;border:1px solid #dde4df;padding:22px;border-radius:12px}.tile .symbol{width:68px;height:68px;display:grid;place-items:center;background:#fff1e9;color:#bd4c26;border-radius:10px}.tile .symbol svg{width:40px;height:40px}.tile strong{font-size:18px}.tile small{display:block;color:#78847f}.tile>svg{margin-left:auto;width:18px;color:#78847f}.gallery{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}.sample{padding:14px 8px;background:white;border:1px solid #e1e6e2;border-radius:9px;text-align:center;display:flex;align-items:center;flex-direction:column;gap:8px;font-size:12px;color:#56685e}.sample svg{width:26px;height:26px;color:#bd4c26}.states{display:flex;flex-wrap:wrap;gap:12px}.state{display:flex;align-items:center;gap:6px;padding:6px 12px;border-radius:6px;font-size:13px}.state svg{width:16px;height:16px}.red{color:#b9332e;background:#fdebe8}.amber{color:#a55124;background:#fff1e3}.green{color:#486c44;background:#edf4e8}.neutral{color:#637369;background:#eff2ef}footer{font-size:12px;color:#718078;margin-top:24px}@media(max-width:650px){main{padding:20px}header img{width:190px}header span{display:none}.identity{flex-wrap:wrap;padding:16px}.tiles{grid-template-columns:1fr}.gallery{grid-template-columns:repeat(3,1fr)}}
</style><main><header><img src="logo-allin-group.png" alt="AllinGroup Javier Prado"><span>Kit de recursos · Opción 4</span></header><h1>Ficha modular</h1><p>Recursos preparados para el diseño por sistemas.</p>
<section class="identity"><img src="bus-urbano.png" alt="Ilustración de bus urbano rojo y gris"><div><strong>Bus urbano</strong><p>Ilustración decorativa · fondo transparente</p><span>Rojo, gris y ventanas oscuras</span></div></section>
<h2>Iconos de los módulos</h2><section class="tiles">${cards.map((id) => `<div class="tile"><span class="symbol">${byId.get(id).svg}</span><div><strong>${byId.get(id).label}</strong><small>Acceso a sus componentes</small></div>${byId.get('entrar').svg}</div>`).join('')}</section>
<h2>Sistemas adicionales</h2><section class="gallery">${gallery(icons.filter((icon) => icon.category === 'sistema' && !cards.includes(icon.id)))}</section>
<h2>Acciones y datos</h2><section class="gallery">${gallery(icons.filter((icon) => icon.category === 'accion'))}</section>
<h2>Estados</h2><section class="states">${[
    ['atencion', 'Vencido', 'red'],
    ['proximo', 'Próximo', 'amber'],
    ['revisar', 'Revisar', 'neutral'],
    ['seleccion', 'Vigente', 'green'],
    ['sin-registro', 'Sin registro', 'neutral'],
    ['sin-referencia', 'Sin referencia', 'neutral'],
  ]
    .map(([id, label, color]) => `<span class="state ${color}">${byId.get(id).svg}${label}</span>`)
    .join('')}</section>
<footer>Vista previa de recursos, sin datos operativos. Los estados se distinguen por texto además de color. SVG: Lucide y tres vectores propios; bus: image_gen; logo: archivo oficial.</footer></main></html>`,
);
console.log(`Kit generado: ${icons.length} SVG, manifest y vista previa en ${destination}`);

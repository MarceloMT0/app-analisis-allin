/** Presentation adapters only. Readers, operations and identities keep their contracts. */
export const historicalLifeTitle = 'Vida histórica de componentes';

export const areas = [
  { id: 'inicio', label: 'Inicio', href: '/app', views: [] },
  {
    id: 'alertas',
    label: 'Alertas',
    href: '/app/alertas/bandeja',
    views: [
      ['Bandeja', '/app/alertas/bandeja'],
      ['Criterios de severidad', '/app/alertas/criterios'],
    ],
  },
  {
    id: 'flota',
    label: 'Flota',
    href: '/app/flota/vehiculos?lista=1',
    views: [
      ['Vehículos', '/app/flota/vehiculos?lista=1'],
      ['Estado de piezas', '/app/flota/estado-piezas'],
      ['Comparar críticos', '/app/flota/estado-piezas/criticos'],
      [historicalLifeTitle, '/app/flota/estado-piezas/historico'],
      ['Consumo de líquidos', '/app/flota/consumo-liquidos'],
    ],
  },
  {
    id: 'mantenimiento',
    label: 'Mantenimiento',
    href: '/app/mantenimiento/programacion',
    views: [
      ['Programación', '/app/mantenimiento/programacion'],
      ['Trabajos', '/app/mantenimiento/trabajos'],
      ['Campañas', '/app/mantenimiento/campanas'],
      ['Planes preventivos', '/app/mantenimiento/planes'],
    ],
  },
  {
    id: 'catalogo',
    label: 'Catálogo',
    href: '/app/catalogo/componentes',
    views: [
      ['Componentes', '/app/catalogo/componentes'],
      ['Códigos ERP', '/app/catalogo/codigos'],
      ['Por clasificar', '/app/catalogo/por-clasificar'],
      ['Con observaciones', '/app/catalogo/codigos?view=revision'],
      ['Historial', '/app/catalogo/historial'],
      ['Catálogos técnicos', '/app/catalogo/tecnicos'],
    ],
  },
  {
    id: 'datos',
    label: 'Datos',
    href: '/app/datos/panel',
    views: [
      ['Panel de análisis', '/app/datos/panel'],
      ['Stock y cobertura', '/app/datos/stock'],
      ['Salidas ERP', '/app/datos/salidas?view=movimientos'],
      ['Repeticiones', '/app/datos/salidas/repeticiones'],
      ['Kilometraje', '/app/datos/kilometraje'],
      ['Importaciones', '/app/datos/importaciones'],
    ],
  },
] as const;

const adapters: [string, string][] = [
  ['/app/datos/stock', '/app/analisis/stock'],
  ['/app/datos/panel', '/app/analisis/panel'],
  ['/app/catalogo/tecnicos', '/app/componentes/tecnicos'],
  ['/app/catalogo/componentes', '/app/componentes/controlados'],
  ['/app/catalogo/codigos', '/app/componentes/codigos'],
  ['/app/catalogo/por-clasificar', '/app/componentes/pendientes'],
  ['/app/catalogo/historial', '/app/componentes/historial'],
  ['/app/flota/vehiculos', '/app/ficha/vehiculos'],
  ['/app/flota/estado-piezas/criticos', '/app/ficha/componentes-criticos'],
  ['/app/flota/estado-piezas/historico', '/app/analisis/vida-historica'],
  ['/app/flota/estado-piezas', '/app/ficha/componentes'],
  ['/app/flota/consumo-liquidos', '/app/ficha/consumo-liquidos'],
  ['/app/mantenimiento/programacion/prevision', '/app/proyeccion/preventiva'],
  ['/app/mantenimiento/programacion', '/app/preventivos/vehiculos'],
  ['/app/mantenimiento/trabajos', '/app/ficha/intervenciones'],
  ['/app/mantenimiento/campanas', '/app/ficha/intervenciones'],
  ['/app/mantenimiento/planes', '/app/componentes/planes'],
  ['/app/datos/salidas/repeticiones', '/app/analisis/salidas-repetidas'],
  ['/app/datos/kilometraje', '/app/analisis/kilometraje'],
  ['/app/datos/importaciones', '/app/preventivos/importaciones'],
  ['/app/alertas/criterios', '/app/alertas/configuracion'],
];
const reverseAdapters = adapters
  .map(([canonical, feature]) => [feature, canonical] as const)
  .sort(([left], [right]) => right.length - left.length);
const canonicalPrefixes = new Set(['/app/flota/vehiculos', '/app/flota/estado-piezas']);
const featurePrefixes = new Set(['/app/ficha/vehiculos', '/app/ficha/componentes']);
const outputFilters = [
  ['family', 'outputsFamily'],
  ['system', 'outputsSystem'],
  ['component', 'outputsComponent'],
  ['padron', 'outputsPadron'],
  ['dateFrom', 'outputsFrom'],
  ['dateTo', 'outputsTo'],
] as const;
const schedulePath = '/app/mantenimiento/programacion';
const componentsPath = '/app/catalogo/componentes';
const codesPath = '/app/catalogo/codigos';

function remapPath(
  path: string,
  routes: readonly (readonly [string, string])[],
  prefixes: ReadonlySet<string>,
) {
  const match = routes.find(
    ([base]) => path === base || (prefixes.has(base) && path.startsWith(base + '/')),
  );
  return match ? match[1] + path.slice(match[0].length) : path;
}

function copyQueryValue(params: URLSearchParams, from: string, to: string) {
  const value = params.get(from);
  if (value) params.set(to, value);
}

function deleteQueryValues(params: URLSearchParams, keys: readonly string[]) {
  keys.forEach((key) => params.delete(key));
}

function urlPath(url: URL) {
  return url.pathname + url.search;
}

export function isReorganizedPath(path: string) {
  return (
    /^\/app\/(catalogo|flota|mantenimiento|datos)(\/|$)/.test(path) ||
    path === '/app/alertas/criterios'
  );
}

function decodedCode(path: string) {
  try {
    return decodeURIComponent(path.slice(path.lastIndexOf('/') + 1));
  } catch {
    return '';
  }
}

function featureDetailPath(url: URL, catalogDetail: boolean, codeDetail: boolean) {
  if (catalogDetail) {
    url.pathname = '/app/componentes/controlados';
    url.searchParams.set('edit_component', url.searchParams.get('entity_component') || '');
  } else if (codeDetail) {
    const code = decodedCode(url.pathname);
    url.pathname = '/app/componentes/codigos';
    url.searchParams.set('edit_code', code);
  } else if (url.pathname === '/app/datos/salidas') {
    url.pathname =
      url.searchParams.get('view') === 'componente'
        ? '/app/analisis/por-componente'
        : '/app/analisis/resumen';
  } else {
    url.pathname = remapPath(url.pathname, adapters, canonicalPrefixes);
  }
}

function applyCatalogScope(url: URL, original: string) {
  const unclassified = original === '/app/catalogo/por-clasificar';
  if (original === codesPath && url.searchParams.get('view') === 'revision') {
    url.pathname = '/app/componentes/pendientes';
  }
  if (unclassified) {
    url.searchParams.delete('status');
    url.searchParams.append('status', 'unclassified');
  }
  return unclassified;
}

function areaEntry(href: string, search: string) {
  if (!search) return href;
  return href + (href.includes('?') ? '&' : '?') + search.slice(1);
}

function activeArea(path: string) {
  const areaId = path === '/app' || path === '/' ? 'inicio' : path.split('/')[2];
  return areas.find((area) => area.id === areaId);
}

export function featureLocation(location: string) {
  const url = new URL(location, window.location.origin);
  const original = url.pathname;
  const area = areas.find((item) => `/app/${item.id}` === original);
  if (area) return featureLocation(areaEntry(area.href, url.search));
  const catalogDetail = original === `${componentsPath}/detalle`;
  const codeDetail = /^\/app\/catalogo\/codigos\/[^/]+$/.test(original);
  featureDetailPath(url, catalogDetail, codeDetail);
  const unclassified = applyCatalogScope(url, original);
  return {
    location: urlPath(url),
    area: activeArea(original),
    catalogDetail,
    codeDetail,
    unclassified,
  };
}

function isLegacySummary(url: URL) {
  return (
    url.pathname === '/app/analisis/resumen' ||
    (url.pathname === '/app/datos/salidas' && url.searchParams.get('view') === 'resumen')
  );
}

function moveOutputFilters(params: URLSearchParams) {
  for (const [key, target] of outputFilters) {
    const values = params.getAll(key);
    params.delete(key);
    values.forEach((value) => params.append(target, value));
  }
  const calculation = params.get('analysisCalculation');
  if (calculation) {
    params.set('outputsCalculation', calculation);
    params.delete('analysisCalculation');
  }
}

function relocateSummary(url: URL) {
  const params = url.searchParams;
  const scoped = outputFilters.some(([key]) => params.has(key));
  params.delete('view');
  if (scoped) {
    url.pathname = '/app/datos/salidas';
    params.set('view', 'movimientos');
    moveOutputFilters(params);
  } else {
    url.pathname = '/app/datos/panel';
    params.set('period', 'all');
    const metric = params.get('rankingMetric');
    if (metric === 'cost' || metric === 'outputs') {
      params.set('componentMetric', metric);
      params.set('vehicleMetric', metric);
    }
  }
}

function setScheduleDefaults(params: URLSearchParams) {
  if (!params.has('states')) params.set('states', '');
  if (!params.has('sort')) params.set('sort', 'padron_asc');
  copyQueryValue(params, 'offset', 'scheduleOffset');
}

function relocateForecast(url: URL) {
  url.pathname = schedulePath;
  const params = url.searchParams;
  const demandTab = params.get('forecastTab') !== 'vehicles';
  params.set('scheduleTab', demandTab ? 'demand' : 'buses');
  copyQueryValue(params, 'offset', 'scheduleOffset');
  if (demandTab) copyQueryValue(params, 'demandOffset', 'demandProductOffset');
  else if (params.get('view') === 'review') params.append('states', 'revisar');
  else params.set('schedulePeriod', '90');
  deleteQueryValues(params, ['forecastTab', 'view', 'demandOffset', 'offset']);
}

function applyProjectionView(params: URLSearchParams) {
  const view = params.get('view');
  if (view === 'review') {
    params.delete('states');
    params.append('states', 'revisar');
  } else if (view === 'upcoming') {
    params.set('schedulePeriod', '90');
    params.set('sort', 'projected_date_asc');
  }
}

function relocateProjection(url: URL) {
  url.pathname = schedulePath;
  const params = url.searchParams;
  const demandTab = params.get('forecastTab') === 'demand';
  params.set('scheduleTab', demandTab ? 'demand' : 'buses');
  if (!params.has('scheduleCalculation')) {
    copyQueryValue(params, 'calculation_id', 'scheduleCalculation');
  }
  if (demandTab) copyQueryValue(params, 'demandOffset', 'demandProductOffset');
  else applyProjectionView(params);
  copyQueryValue(params, 'offset', 'scheduleOffset');
  deleteQueryValues(params, ['calculation_id', 'view', 'forecastTab', 'demandOffset']);
  if (demandTab) params.delete('offset');
}

function promoteCatalogDetails(url: URL, fromLegacy: boolean) {
  const params = url.searchParams;
  const component = (fromLegacy || url.pathname === componentsPath) && params.get('edit_component');
  if (component) {
    url.pathname = `${componentsPath}/detalle`;
    params.set('entity_component', component);
    params.delete('edit_component');
    return;
  }
  const code = (fromLegacy || url.pathname === codesPath) && params.get('edit_code');
  if (code) {
    url.pathname = `${codesPath}/${encodeURIComponent(code)}`;
    params.delete('edit_code');
  }
}

function migrateFeaturePath(url: URL) {
  if (url.pathname === '/app/preventivos/alertas') {
    url.pathname = '/app/alertas/bandeja';
    url.searchParams.set('kind', 'overdue');
    url.searchParams.set('target', 'mp');
  } else if (url.pathname === '/app/analisis/por-componente') {
    url.pathname = '/app/datos/salidas';
    url.searchParams.set('view', 'componente');
  } else if (url.pathname === '/app/componentes/pendientes') {
    url.pathname = codesPath;
    url.searchParams.set('view', 'revision');
  } else {
    url.pathname = remapPath(url.pathname, reverseAdapters, featurePrefixes);
  }
}

export function reorganizedLocation(location: string) {
  const origin = typeof window === 'undefined' ? 'http://127.0.0.1' : window.location.origin;
  const url = new URL(location, origin);
  url.searchParams.delete('layout');
  if (isLegacySummary(url)) {
    relocateSummary(url);
    return urlPath(url);
  }
  if (url.pathname === '/app/preventivos/vehiculos') setScheduleDefaults(url.searchParams);
  if (url.pathname === `${schedulePath}/prevision`) {
    relocateForecast(url);
    return urlPath(url);
  }
  if (url.pathname === '/app/proyeccion/preventiva') {
    relocateProjection(url);
    return urlPath(url);
  }
  promoteCatalogDetails(url, false);
  if (isReorganizedPath(url.pathname)) return urlPath(url);
  migrateFeaturePath(url);
  if (url.pathname.startsWith('/app/catalogo/')) promoteCatalogDetails(url, true);
  return urlPath(url);
}

export function classicLocation(location: string) {
  const url = new URL(featureLocation(location).location, window.location.origin);
  for (const key of [
    'entity_component',
    'entity_system',
    'section',
    'codeTab',
    'inboxQuery',
    'inboxView',
    'inboxOffset',
  ]) {
    if (!(
      ['entity_component', 'entity_system'].includes(key) &&
      url.pathname === '/app/ficha/componentes/detalle'
    ))
      url.searchParams.delete(key);
  }
  return url.pathname + url.search;
}

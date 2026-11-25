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

export function isReorganizedPath(path: string) {
  return (
    /^\/app\/(catalogo|flota|mantenimiento|datos)(\/|$)/.test(path) ||
    path === '/app/alertas/criterios'
  );
}

export function featureLocation(location: string) {
  const url = new URL(location, window.location.origin);
  const original = url.pathname;
  let catalogDetail = false,
    codeDetail = false;
  if (original === '/app/catalogo/componentes/detalle') {
    catalogDetail = true;
    url.pathname = '/app/componentes/controlados';
    url.searchParams.set('edit_component', url.searchParams.get('entity_component') || '');
  } else if (/^\/app\/catalogo\/codigos\/[^/]+$/.test(original)) {
    codeDetail = true;
    url.pathname = '/app/componentes/codigos';
    try {
      url.searchParams.set('edit_code', decodeURIComponent(original.split('/').at(-1)!));
    } catch {
      url.searchParams.set('edit_code', '');
    }
  } else if (original === '/app/datos/salidas') {
    url.pathname =
      url.searchParams.get('view') === 'componente'
        ? '/app/analisis/por-componente'
        : '/app/analisis/resumen';
  } else {
    const match = adapters.find(
      ([path]) =>
        original === path ||
        (original.startsWith(path + '/') &&
          ['/app/flota/vehiculos', '/app/flota/estado-piezas'].includes(path)),
    );
    if (match) url.pathname = match[1] + original.slice(match[0].length);
    else {
      const area = areas.find((a) => '/app/' + a.id === original);
      if (area)
        return featureLocation(
          area.href +
            (url.search ? (area.href.includes('?') ? '&' : '?') + url.search.slice(1) : ''),
        );
    }
  }
  const unclassified = original === '/app/catalogo/por-clasificar';
  if (original === '/app/catalogo/codigos' && url.searchParams.get('view') === 'revision')
    url.pathname = '/app/componentes/pendientes';
  if (unclassified) {
    url.searchParams.delete('status');
    url.searchParams.append('status', 'unclassified');
  }
  const areaId = original === '/app' || original === '/' ? 'inicio' : original.split('/')[2];
  return {
    location: url.pathname + url.search,
    area: areas.find((a) => a.id === areaId),
    catalogDetail,
    codeDetail,
    unclassified,
  };
}

export function reorganizedLocation(location: string) {
  const origin = typeof window === 'undefined' ? 'http://127.0.0.1' : window.location.origin;
  const url = new URL(location, origin);
  url.searchParams.delete('layout');
  // Old bookmarks remain useful, but never mount the retired summary or shell.
  if (
    url.pathname === '/app/analisis/resumen' ||
    (url.pathname === '/app/datos/salidas' && url.searchParams.get('view') === 'resumen')
  ) {
    const filters = [
      ['family', 'outputsFamily'],
      ['system', 'outputsSystem'],
      ['component', 'outputsComponent'],
      ['padron', 'outputsPadron'],
      ['dateFrom', 'outputsFrom'],
      ['dateTo', 'outputsTo'],
    ] as const;
    const scoped = filters.some(([key]) => url.searchParams.has(key));
    url.searchParams.delete('view');
    if (scoped) {
      url.pathname = '/app/datos/salidas';
      url.searchParams.set('view', 'movimientos');
      filters.forEach(([key, target]) => {
        const values = url.searchParams.getAll(key);
        url.searchParams.delete(key);
        values.forEach((value) => url.searchParams.append(target, value));
      });
      const calculation = url.searchParams.get('analysisCalculation');
      if (calculation) {
        url.searchParams.set('outputsCalculation', calculation);
        url.searchParams.delete('analysisCalculation');
      }
    } else {
      url.pathname = '/app/datos/panel';
      url.searchParams.set('period', 'all');
      const metric = url.searchParams.get('rankingMetric');
      if (metric === 'cost' || metric === 'outputs') {
        url.searchParams.set('componentMetric', metric);
        url.searchParams.set('vehicleMetric', metric);
      }
    }
    return url.pathname + url.search;
  }
  if (url.pathname === '/app/preventivos/vehiculos') {
    // A classic unfiltered query meant all buses, ordered by padrón.
    if (!url.searchParams.has('states')) url.searchParams.set('states', '');
    if (!url.searchParams.has('sort')) url.searchParams.set('sort', 'padron_asc');
    const offset = url.searchParams.get('offset');
    if (offset) url.searchParams.set('scheduleOffset', offset);
  }
  if (url.pathname === '/app/mantenimiento/programacion/prevision') {
    url.pathname = '/app/mantenimiento/programacion';
    const forecastTab = url.searchParams.get('forecastTab');
    const demandTab = forecastTab !== 'vehicles';
    url.searchParams.set('scheduleTab', demandTab ? 'demand' : 'buses');
    const busOffset = url.searchParams.get('offset');
    if (busOffset) url.searchParams.set('scheduleOffset', busOffset);
    if (!demandTab) {
      const view = url.searchParams.get('view');
      if (view === 'review') url.searchParams.append('states', 'revisar');
      else url.searchParams.set('schedulePeriod', '90');
    } else {
      const offset = url.searchParams.get('demandOffset');
      if (offset) url.searchParams.set('demandProductOffset', offset);
    }
    for (const key of ['forecastTab', 'view', 'demandOffset', 'offset'])
      url.searchParams.delete(key);
    return url.pathname + url.search;
  }
  if (url.pathname === '/app/proyeccion/preventiva') {
    url.pathname = '/app/mantenimiento/programacion';
    const demandTab = url.searchParams.get('forecastTab') === 'demand';
    url.searchParams.set('scheduleTab', demandTab ? 'demand' : 'buses');
    const calculation = url.searchParams.get('calculation_id');
    if (calculation && !url.searchParams.has('scheduleCalculation'))
      url.searchParams.set('scheduleCalculation', calculation);
    const view = url.searchParams.get('view');
    if (!demandTab && view === 'review') {
      url.searchParams.delete('states');
      url.searchParams.append('states', 'revisar');
    } else if (!demandTab && view === 'upcoming') {
      url.searchParams.set('schedulePeriod', '90');
      url.searchParams.set('sort', 'projected_date_asc');
    }
    if (demandTab) {
      const offset = url.searchParams.get('demandOffset');
      if (offset) url.searchParams.set('demandProductOffset', offset);
      const busOffset = url.searchParams.get('offset');
      if (busOffset) url.searchParams.set('scheduleOffset', busOffset);
    } else {
      const offset = url.searchParams.get('offset');
      if (offset) url.searchParams.set('scheduleOffset', offset);
    }
    for (const key of ['calculation_id', 'view', 'forecastTab', 'demandOffset'])
      url.searchParams.delete(key);
    if (demandTab) {
      url.searchParams.delete('offset');
    }
    return url.pathname + url.search;
  }
  // Canonical list bookmarks can also contain the former modal selection keys.
  if (url.pathname === '/app/catalogo/componentes' && url.searchParams.get('edit_component')) {
    url.pathname = '/app/catalogo/componentes/detalle';
    url.searchParams.set('entity_component', url.searchParams.get('edit_component')!);
    url.searchParams.delete('edit_component');
  } else if (url.pathname === '/app/catalogo/codigos' && url.searchParams.get('edit_code')) {
    url.pathname += '/' + encodeURIComponent(url.searchParams.get('edit_code')!);
    url.searchParams.delete('edit_code');
  }
  if (isReorganizedPath(url.pathname)) return url.pathname + url.search;
  if (url.pathname === '/app/preventivos/alertas') {
    url.pathname = '/app/alertas/bandeja';
    url.searchParams.set('kind', 'overdue');
    url.searchParams.set('target', 'mp');
  } else if (
    url.pathname === '/app/analisis/resumen' ||
    url.pathname === '/app/analisis/por-componente'
  ) {
    url.searchParams.set(
      'view',
      url.pathname.endsWith('/por-componente') ? 'componente' : 'resumen',
    );
    url.pathname = '/app/datos/salidas';
  } else if (url.pathname === '/app/componentes/pendientes') {
    url.pathname = '/app/catalogo/codigos';
    url.searchParams.set('view', 'revision');
  } else {
    const match = [...adapters]
      .sort((a, b) => b[1].length - a[1].length)
      .find(
        ([, path]) =>
          url.pathname === path ||
          (url.pathname.startsWith(path + '/') &&
            ['/app/ficha/vehiculos', '/app/ficha/componentes'].includes(path)),
      );
    if (match) url.pathname = match[0] + url.pathname.slice(match[1].length);
  }
  if (url.pathname.startsWith('/app/catalogo/')) {
    const component = url.searchParams.get('edit_component');
    const code = url.searchParams.get('edit_code');
    if (component) {
      url.pathname = '/app/catalogo/componentes/detalle';
      url.searchParams.set('entity_component', component);
      url.searchParams.delete('edit_component');
    } else if (code) {
      url.pathname = '/app/catalogo/codigos/' + encodeURIComponent(code);
      url.searchParams.delete('edit_code');
    }
  }
  return url.pathname + url.search;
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

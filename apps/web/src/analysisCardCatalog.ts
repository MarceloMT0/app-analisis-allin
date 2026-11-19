import documentCards from '../../../packages/allin_contracts/src/allin_contracts/dashboard_catalog.json' with { type: 'json' };
/** Published visual catalogue. Non-migrated fact products are identified explicitly. */
const originalCatalog = {
  outputs: {
    title: 'Movimientos',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'outputs',
  },
  cost: {
    title: 'Costo referencial conocido',
    group: 'Costos referenciales',
    source: 'summary',
    field: 'cost',
  },
  repeated: {
    title: 'Salidas repetidas',
    group: 'Repeticiones y casos',
    source: 'repeated',
    field: 'total',
  },
  evolution: {
    title: 'Evolución mensual',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'evolution',
  },
  components: {
    title: 'Componentes de mayor impacto',
    group: 'Salidas de repuestos',
    source: 'ranking',
    field: 'component',
  },
  vehicles: {
    title: 'Buses de mayor impacto',
    group: 'Salidas de repuestos',
    source: 'ranking',
    field: 'padron',
  },
  buses: {
    title: 'Buses con salidas',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'buses',
  },
  codes: {
    title: 'Códigos utilizados',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'codes',
  },
  orders: {
    title: 'Órdenes de trabajo',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'orders',
  },
  componentCount: {
    title: 'Componentes con salidas',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'components',
  },
  latest: {
    title: 'Última salida',
    group: 'Salidas de repuestos',
    source: 'summary',
    field: 'latest',
  },
  families: {
    title: 'Impacto por familia',
    group: 'Salidas de repuestos',
    source: 'ranking',
    field: 'family',
  },
  systems: {
    title: 'Impacto por sistema',
    group: 'Salidas de repuestos',
    source: 'ranking',
    field: 'system',
  },
  priceCoverage: {
    title: 'Cobertura de precios',
    group: 'Costos referenciales',
    source: 'summary',
    field: 'coverage',
  },
  averageCost: {
    title: 'Costo por salida valorizada',
    group: 'Costos referenciales',
    source: 'summary',
    field: 'average',
  },
  historical: {
    title: 'Intervalos históricos válidos',
    group: 'Vida histórica',
    source: 'historical',
    field: 'value',
  },
  excluded: {
    title: 'Intervalos excluidos',
    group: 'Calidad y cobertura',
    source: 'historical',
    field: 'excluded',
  },
  parts: {
    title: 'Estado de componentes',
    group: 'Estado de componentes',
    source: 'parts',
    field: 'rows',
  },
  fleet: { title: 'Composición de flota', group: 'Flota', source: 'composition', field: 'rows' },
  preventive: {
    title: 'Estado de los MP',
    group: 'Programación de mantenimiento',
    source: 'preventive',
    field: 'rows',
  },
  attention: {
    title: 'Buses por atender',
    group: 'Programación de mantenimiento',
    source: 'preventive',
    field: 'attention',
  },
  demand: {
    title: 'Necesidades proyectadas',
    group: 'Demanda de repuestos',
    source: 'projection',
    field: 'value',
  },
  demandCost: {
    title: 'Costo conocido de demanda',
    group: 'Demanda de repuestos',
    source: 'projection',
    field: 'cost',
  },
  unresolved: {
    title: 'Necesidades por resolver',
    group: 'Demanda de repuestos',
    source: 'projection',
    field: 'unresolved',
  },
} as const;
export type Kind = keyof typeof originalCatalog | `doc_${string}`;
export type DocumentCard = (typeof documentCards)[number];
export type CardDefinition = {
  title: string;
  group: string;
  source: string;
  field: string;
  domain?: string;
  visual?: string;
  time?: string;
};
export const documentCatalog = Object.fromEntries(documentCards.map((c) => [c.id, c])) as Record<
  string,
  DocumentCard
>;
export const catalog: Record<Kind, CardDefinition> = {
  ...originalCatalog,
  ...Object.fromEntries(
    documentCards.map((c) => [
      c.id,
      {
        title: c.title,
        group: c.group,
        source: 'extended',
        field: c.measure,
        domain: c.domain,
        visual: c.visual,
        time: c.time,
      },
    ]),
  ),
};
export const extended = (id: Kind) => catalog[id].source === 'extended';
export const unavailableDomain = (id: Kind) =>
  [
    'unpublished_detector',
    'grease',
    'overhaul',
    'verification',
    'unpublished_history',
    'unpublished_reference',
    'unpublished_catalog',
  ].includes(catalog[id].domain || '');
export const sourceOf = (id: Kind) => catalog[id].domain || catalog[id].source;

export const kinds = Object.keys(catalog) as Kind[];
export const titles = Object.fromEntries(kinds.map((id) => [id, catalog[id].title])) as Record<
  Kind,
  string
>;
export const groups = [
  ...new Set([...documentCards.map((c) => c.group), ...kinds.map((id) => catalog[id].group)]),
];
const visualLabels = {
  indicator: 'Indicadores',
  bars: 'Gráficos de barras',
  columns: 'Gráficos de columnas y líneas',
  line: 'Gráficos de columnas y líneas',
  grouped: 'Barras agrupadas',
  stacked: 'Barras apiladas',
  pareto: 'Pareto',
  matrix: 'Matrices y mapas de calor',
  histogram: 'Histogramas',
  box: 'Diagramas de caja',
  scatter: 'Gráficos de dispersión',
  waterfall: 'Gráficos de cascada',
  timeline: 'Líneas de tiempo',
  calendar: 'Calendarios',
  table: 'Tablas',
  coverage: 'Barras de cobertura',
  diverging: 'Barras divergentes',
} as const;
export const visualTypes = [...new Set(Object.values(visualLabels))];
export function cardVisualType(id: Kind): (typeof visualTypes)[number] {
  const card = catalog[id];
  if (card.visual) return visualLabels[card.visual as keyof typeof visualLabels];
  if (card.field === 'evolution') return 'Gráficos de columnas y líneas';
  if (card.source === 'ranking' || card.field === 'rows') return 'Gráficos de barras';
  return 'Indicadores';
}
export const hasComponent = (id: Kind) =>
  ![
    'preventive',
    'composition',
    'fleet',
    'compliance',
    'maintenance_history',
    'issues',
    'bus_timeline',
    'publication',
    'grease',
    'overhaul',
    'verification',
  ].includes(sourceOf(id));
export const isHistorical = (id: Kind) =>
  extended(id)
    ? catalog[id].time === 'period'
    : !['preventive', 'composition', 'parts', 'projection'].includes(catalog[id].source);
export const hasCondition = (id: Kind) =>
  [
    'summary',
    'ranking',
    'historical',
    'outputs',
    'recurrence',
    'interventions',
    'cases',
    'liquids',
    'life_reference',
  ].includes(sourceOf(id));
export const hasUnit = (id: Kind) =>
  [
    'projection',
    'demand',
    'outputs',
    'recurrence',
    'package',
    'interventions',
    'cases',
    'liquids',
    'cross',
    'cross_parts',
    'historical_demand',
  ].includes(sourceOf(id));
export const hasMaintenance = (id: Kind) =>
  extended(id) &&
  [
    'preventive',
    'fleet',
    'demand',
    'package',
    'compliance',
    'compliance_items',
    'maintenance_history',
    'cross',
  ].includes(sourceOf(id));
export type CardFilter = {
  componentScope?: string;
  system?: string;
  condition?: string;
  states?: string[];
  horizon?: 30 | 60 | 90;
  unit?: string;
  origin?: 'padron' | 'flota' | 'unresolved';
  caseTypes?: string[];
  severities?: string[];
  offset?: number;
  top?: number;
  caseId?: number;
  code?: string;
  workOrder?: string;
  query?: string;
  maintenance?: string;
};
export type CardFilters = Partial<Record<Kind, CardFilter>>;
export const hasCodeSearch = (id: Kind) =>
  [
    'outputs',
    'recurrence',
    'historical',
    'parts',
    'demand',
    'cases',
    'liquids',
    'package',
    'interventions',
    'historical_demand',
  ].includes(sourceOf(id));
export const hasWorkOrderSearch = (id: Kind) =>
  [
    'outputs',
    'recurrence',
    'parts',
    'cases',
    'liquids',
    'compliance',
    'maintenance_history',
    'historical_demand',
  ].includes(sourceOf(id));
export const hasTopFilter = (id: Kind) =>
  ['bars', 'grouped', 'stacked', 'coverage', 'pareto', 'waterfall', 'diverging', 'line'].includes(
    catalog[id].visual || '',
  );
const states = ['vencido', 'proximo', 'revisar', 'al_dia', 'sin_plan', 'sin_registro'];
export function parseCardFilters(raw: string | null): CardFilters {
  if (!raw) return {};
  const value = JSON.parse(raw);
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error('Filtros inválidos');
  const result: CardFilters = {};
  for (const [key, input] of Object.entries(value)) {
    if (!kinds.includes(key as Kind) || !input || typeof input !== 'object' || Array.isArray(input))
      throw Error('Tarjeta inválida');
    const id = key as Kind,
      filter = input as CardFilter;
    if (
      Object.keys(filter).some(
        (k) =>
          ![
            'componentScope',
            'system',
            'condition',
            'states',
            'horizon',
            'unit',
            'origin',
            'caseTypes',
            'severities',
            'offset',
            'top',
            'caseId',
            'code',
            'workOrder',
            'query',
            'maintenance',
          ].includes(k),
      )
    )
      throw Error('Filtro inválido');
    if (filter.componentScope !== undefined) {
      const pair = JSON.parse(filter.componentScope);
      if (
        !hasComponent(id) ||
        !Array.isArray(pair) ||
        pair.length !== 2 ||
        pair.some((v) => typeof v !== 'string' || v.length > 300) ||
        !pair[0].trim()
      )
        throw Error('Componente inválido');
    }
    if (
      filter.system !== undefined &&
      (!hasComponent(id) || typeof filter.system !== 'string' || filter.system.length > 300)
    )
      throw Error('Sistema inválido');
    if (
      filter.condition !== undefined &&
      (!hasCondition(id) || typeof filter.condition !== 'string' || filter.condition.length > 100)
    )
      throw Error('Condición inválida');
    if (
      filter.states !== undefined &&
      (!['preventive', 'parts'].includes(sourceOf(id)) ||
        !Array.isArray(filter.states) ||
        filter.states.some(
          (s) =>
            typeof s !== 'string' ||
            s.length > 100 ||
            (sourceOf(id) === 'preventive' && !states.includes(s)),
        ))
    )
      throw Error('Estado inválido');
    if (
      filter.horizon !== undefined &&
      (!['projection', 'demand', 'historical_demand', 'cross', 'cross_parts'].includes(
        sourceOf(id),
      ) ||
        ![30, 60, 90].includes(filter.horizon))
    )
      throw Error('Horizonte inválido');
    if (
      filter.unit !== undefined &&
      (!hasUnit(id) || typeof filter.unit !== 'string' || filter.unit.length > 50)
    )
      throw Error('Unidad inválida');
    if (
      filter.maintenance !== undefined &&
      (!hasMaintenance(id) ||
        typeof filter.maintenance !== 'string' ||
        filter.maintenance.length > 200)
    )
      throw Error('MP inválido');
    if (
      filter.origin !== undefined &&
      (!['projection', 'demand', 'historical_demand', 'cross', 'cross_parts'].includes(
        sourceOf(id),
      ) ||
        !['padron', 'flota', 'unresolved'].includes(filter.origin))
    )
      throw Error('Origen inválido');
    for (const key of ['caseTypes', 'severities'] as const) {
      if (
        filter[key] !== undefined &&
        (!['repeated', 'cases', 'liquids'].includes(sourceOf(id)) ||
          !Array.isArray(filter[key]) ||
          filter[key]!.some((s) => typeof s !== 'string' || s.length > 100))
      )
        throw Error('Tipo de caso inválido');
    }
    for (const key of ['offset', 'top', 'caseId'] as const) {
      const n = filter[key];
      if (
        n !== undefined &&
        (!extended(id) ||
          !Number.isSafeInteger(n) ||
          n < (key === 'offset' ? 0 : key === 'top' ? 5 : 1) ||
          n > (key === 'top' ? 30 : 1000000))
      )
        throw Error('Página o caso inválido');
    }
    for (const key of ['code', 'workOrder', 'query'] as const) {
      if (
        filter[key] !== undefined &&
        (!extended(id) || typeof filter[key] !== 'string' || filter[key]!.length > 200)
      )
        throw Error('Búsqueda inválida');
    }
    result[id] = filter;
  }
  return result;
}
export const stateOptions = states.map((value, i) => ({
  value,
  label: ['Vencido', 'Próximo', 'Revisar', 'Al día', 'Sin plan', 'Sin registro'][i],
}));

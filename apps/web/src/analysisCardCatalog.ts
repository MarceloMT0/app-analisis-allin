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
export type CardVisual = keyof typeof visualLabels;

export function cardVisual(id: Kind): CardVisual {
  const card = catalog[id];
  if (card.visual) return card.visual as CardVisual;
  if (card.field === 'evolution') return 'line';
  if (card.source === 'ranking' || card.field === 'rows') return 'bars';
  return 'indicator';
}
export const cardVisualType = (id: Kind) => visualLabels[cardVisual(id)];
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
export const hasProjectionScope = (id: Kind) =>
  ['projection', 'demand', 'historical_demand', 'cross', 'cross_parts'].includes(sourceOf(id));
const historicalProductUnits: Kind[] = ['doc_13_product', 'doc_13_associations'];
export const hasBackingUnitFilter = (id: Kind) =>
  id.startsWith('doc_13_') && !historicalProductUnits.includes(id);

export const hasCaseFilters = (id: Kind) => ['repeated', 'cases', 'liquids'].includes(sourceOf(id));

const states = ['vencido', 'proximo', 'revisar', 'al_dia', 'sin_plan', 'sin_registro'];

type FilterRule = {
  error: string;
  accepts: (id: Kind, value: unknown) => boolean;
};

function textWithin(value: unknown, limit: number): value is string {
  return typeof value === 'string' && value.length <= limit;
}

function stringList(value: unknown, limit: number): value is string[] {
  return Array.isArray(value) && value.every((item) => textWithin(item, limit));
}

function canFilterComponent(id: Kind, value: unknown) {
  if (!hasComponent(id) || typeof value !== 'string') return false;
  const pair: unknown = JSON.parse(value);
  return stringList(pair, 300) && pair.length === 2 && pair[0].trim().length > 0;
}

function canFilterStates(id: Kind, value: unknown) {
  if (!stringList(value, 100)) return false;
  const source = sourceOf(id);
  return (
    source === 'parts' ||
    (source === 'preventive' && value.every((state) => states.includes(state)))
  );
}

function integerFilter(min: number, max: number): FilterRule {
  return {
    error: 'Página o caso inválido',
    accepts: (id, value) =>
      extended(id) &&
      typeof value === 'number' &&
      Number.isSafeInteger(value) &&
      value >= min &&
      value <= max,
  };
}

const caseFilter: FilterRule = {
  error: 'Tipo de caso inválido',
  accepts: (id, value) => hasCaseFilters(id) && stringList(value, 100),
};

const searchFilter: FilterRule = {
  error: 'Búsqueda inválida',
  accepts: (id, value) => extended(id) && textWithin(value, 200),
};

const filterRules: Record<keyof CardFilter, FilterRule> = {
  componentScope: { error: 'Componente inválido', accepts: canFilterComponent },
  system: {
    error: 'Sistema inválido',
    accepts: (id, value) => hasComponent(id) && textWithin(value, 300),
  },
  condition: {
    error: 'Condición inválida',
    accepts: (id, value) => hasCondition(id) && textWithin(value, 100),
  },
  states: { error: 'Estado inválido', accepts: canFilterStates },
  horizon: {
    error: 'Horizonte inválido',
    accepts: (id, value) =>
      hasProjectionScope(id) && typeof value === 'number' && [30, 60, 90].includes(value),
  },
  unit: {
    error: 'Unidad inválida',
    accepts: (id, value) => hasUnit(id) && textWithin(value, 50),
  },
  origin: {
    error: 'Origen inválido',
    accepts: (id, value) =>
      hasProjectionScope(id) &&
      typeof value === 'string' &&
      ['padron', 'flota', 'unresolved'].includes(value),
  },
  maintenance: {
    error: 'MP inválido',
    accepts: (id, value) => hasMaintenance(id) && textWithin(value, 200),
  },
  caseTypes: caseFilter,
  severities: caseFilter,
  offset: integerFilter(0, 1_000_000),
  top: integerFilter(5, 30),
  caseId: integerFilter(1, 1_000_000),
  code: searchFilter,
  workOrder: searchFilter,
  query: searchFilter,
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function validateCardFilter(id: Kind, input: Record<string, unknown>): CardFilter {
  for (const [field, value] of Object.entries(input)) {
    if (!Object.hasOwn(filterRules, field)) throw Error('Filtro inválido');
    const rule = filterRules[field as keyof CardFilter];
    if (!rule.accepts(id, value)) throw Error(rule.error);
  }
  return input as CardFilter;
}

export function parseCardFilters(raw: string | null): CardFilters {
  if (!raw) return {};
  const value: unknown = JSON.parse(raw);
  if (!isRecord(value)) throw Error('Filtros inválidos');
  const result: CardFilters = {};
  for (const [key, input] of Object.entries(value)) {
    if (!Object.hasOwn(catalog, key) || !isRecord(input)) throw Error('Tarjeta inválida');
    const id = key as Kind;
    result[id] = validateCardFilter(id, input);
  }
  return result;
}
export const stateOptions = states.map((value, i) => ({
  value,
  label: ['Vencido', 'Próximo', 'Revisar', 'Al día', 'Sin plan', 'Sin registro'][i],
}));

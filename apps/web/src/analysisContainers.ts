/** Container capabilities are derived from the saved content: v1 layouts stay valid. */
import {
  catalog,
  cardVisual,
  extended,
  parseCardFilters,
  sourceOf,
  hasCodeSearch,
  hasWorkOrderSearch,
  hasTopFilter,
  hasBackingUnitFilter,
  type CardFilter,
  type CardVisual,
  type Kind,
} from './analysisCardCatalog';
import {
  dashboardColumns,
  minimum,
  movePastOverlappingTiles,
  tileReadingOrder,
  type Tile,
} from './analysisDashboardLayout';

export const containerTypes = {
  indicator: {
    label: 'Indicadores',
    singular: 'Indicador',
    description: 'Un número, importe, porcentaje o fecha',
  },
  chart: {
    label: 'Gráficos',
    singular: 'Gráfico',
    description: 'Comparación, evolución y distribución',
  },
  table: {
    label: 'Tablas y matrices',
    singular: 'Tabla o matriz',
    description: 'Filas detalladas y cruces de variables',
  },
  timeline: {
    label: 'Cronologías y calendarios',
    singular: 'Cronología o calendario',
    description: 'Eventos organizados por fecha',
  },
} as const;
export type ContainerType = keyof typeof containerTypes;
const containerByVisual: Partial<Record<CardVisual, ContainerType>> = {
  indicator: 'indicator',
  table: 'table',
  matrix: 'table',
  timeline: 'timeline',
  calendar: 'timeline',
};

export function containerType(id: Kind): ContainerType {
  return containerByVisual[cardVisual(id)] ?? 'chart';
}
export const chartFamilies = [
  'Comparación',
  'Evolución',
  'Composición y cobertura',
  'Distribución',
  'Relación',
] as const;
type ChartFamily = (typeof chartFamilies)[number];
const familyByVisual: Partial<Record<CardVisual, ChartFamily>> = {
  line: 'Evolución',
  columns: 'Evolución',
  histogram: 'Distribución',
  box: 'Distribución',
  scatter: 'Relación',
  stacked: 'Composición y cobertura',
  coverage: 'Composición y cobertura',
  waterfall: 'Composición y cobertura',
};

export function chartFamily(id: Kind): ChartFamily {
  return (
    familyByVisual[cardVisual(id)] ??
    (['parts', 'composition', 'preventive'].includes(catalog[id].source)
      ? 'Composición y cobertura'
      : 'Comparación')
  );
}

export function replaceContainer(
  items: Tile[],
  from: Kind,
  to: Kind,
  allowTypeChange = false,
): Tile[] {
  const old = items.find((t) => t.id === from);
  if (!old || !catalog[to]) throw Error('Contenedor no encontrado');
  if (from === to) return items;
  if (items.some((t) => t.id === to))
    throw Error('Este contenido ya está visible en otro contenedor.');
  if (!allowTypeChange && containerType(from) !== containerType(to))
    throw Error('Selecciona Cambiar tipo para usar este contenido.');
  const [minW, minH] = minimum(to);
  const replacement = { ...old, id: to, w: Math.max(old.w, minW), h: Math.max(old.h, minH) };
  replacement.x = Math.min(old.x, dashboardColumns - replacement.w);
  const placed: Tile[] = [replacement];
  // Only displace collisions downwards when the new minimum really grows.
  // Do not compact unrelated gaps or move the other containers upwards.
  for (const tile of items.filter((t) => t.id !== from).sort(tileReadingOrder)) {
    const next = { ...tile };
    movePastOverlappingTiles(next, placed);
    placed.push(next);
  }
  return items.map((t) => placed.find((p) => p.id === (t.id === from ? to : t.id))!);
}

const caseSource = (id: Kind) => (sourceOf(id) === 'repeated' ? 'cases' : sourceOf(id));
const sameCaseSource = (from: Kind, to: Kind) => caseSource(from) === caseSource(to);
const transferRules = new Map<keyof CardFilter, (from: Kind, to: Kind) => boolean>([
  ['states', (from, to) => sourceOf(from) === sourceOf(to)],
  ['caseId', sameCaseSource],
  ['caseTypes', sameCaseSource],
  ['severities', sameCaseSource],
  ['unit', (from, to) => hasBackingUnitFilter(from) === hasBackingUnitFilter(to)],
  ['top', (_from, to) => hasTopFilter(to)],
  ['code', (_from, to) => hasCodeSearch(to)],
  ['workOrder', (_from, to) => hasWorkOrderSearch(to)],
]);
export const filterLabels: Record<keyof CardFilter, string> = {
  componentScope: 'Componente',
  system: 'Sistema',
  condition: 'Condición',
  states: 'Estados',
  horizon: 'Horizonte',
  unit: 'Unidad',
  origin: 'Origen de selección',
  caseTypes: 'Tipo de caso',
  severities: 'Severidad',
  offset: 'Página',
  top: 'Top N',
  caseId: 'Caso seleccionado',
  code: 'Producto o código',
  workOrder: 'Orden de trabajo',
  query: 'Búsqueda',
  maintenance: 'Tipo de MP',
};

function keepsFilter(from: Kind, to: Kind, name: keyof CardFilter, value: unknown) {
  if (transferRules.get(name)?.(from, to) === false) return false;
  try {
    parseCardFilters(JSON.stringify({ [to]: { [name]: value } }));
    return true;
  } catch {
    return false;
  }
}

export function transferFilters(from: Kind, to: Kind, input: CardFilter) {
  const filter: CardFilter = {},
    removed: string[] = [],
    kept: string[] = [];
  for (const [key, value] of Object.entries(input)) {
    if (value === undefined || key === 'offset') continue;
    const name = key as keyof CardFilter;
    if (keepsFilter(from, to, name, value)) {
      Object.assign(filter, { [name]: value });
      kept.push(filterLabels[name]);
    } else removed.push(filterLabels[name]);
  }
  if (extended(to) && Object.keys(filter).length) filter.offset = 0;
  return { filter, removed, kept };
}

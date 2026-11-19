/** Container capabilities are derived from the saved content: v1 layouts stay valid. */
import {
  catalog,
  extended,
  parseCardFilters,
  sourceOf,
  hasCodeSearch,
  hasWorkOrderSearch,
  hasTopFilter,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';
import { collides, minimum, type Tile } from './analysisDashboardLayout';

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
export function containerType(id: Kind): ContainerType {
  const card = catalog[id];
  if (['table', 'matrix'].includes(card.visual || '')) return 'table';
  if (['timeline', 'calendar'].includes(card.visual || '')) return 'timeline';
  if (card.visual) return card.visual === 'indicator' ? 'indicator' : 'chart';
  return card.field === 'evolution' || card.source === 'ranking' || card.field === 'rows'
    ? 'chart'
    : 'indicator';
}
export function chartFamily(id: Kind) {
  const card = catalog[id];
  if (id === 'evolution' || ['line', 'columns'].includes(card.visual || '')) return 'Evolución';
  if (['histogram', 'box'].includes(card.visual || '')) return 'Distribución';
  if (card.visual === 'scatter') return 'Relación';
  if (
    ['stacked', 'coverage', 'waterfall'].includes(card.visual || '') ||
    ['parts', 'composition', 'preventive'].includes(card.source)
  )
    return 'Composición y cobertura';
  return 'Comparación';
}
export const chartFamilies = [
  'Comparación',
  'Evolución',
  'Composición y cobertura',
  'Distribución',
  'Relación',
];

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
  replacement.x = Math.min(old.x, 12 - replacement.w);
  const placed: Tile[] = [replacement];
  // Only displace collisions downwards when the new minimum really grows.
  // Do not compact unrelated gaps or move the other containers upwards.
  for (const tile of [...items]
    .filter((t) => t.id !== from)
    .sort((a, b) => a.y - b.y || a.x - b.x)) {
    const next = { ...tile };
    let hit;
    while ((hit = placed.find((p) => collides(next, p)))) next.y = hit.y + hit.h;
    placed.push(next);
  }
  return items.map((t) => placed.find((p) => p.id === (t.id === from ? to : t.id))!);
}

const caseSource = (id: Kind) => (sourceOf(id) === 'repeated' ? 'cases' : sourceOf(id));
const backingUnit = (id: Kind) =>
  id.startsWith('doc_13_') && !['doc_13_product', 'doc_13_associations'].includes(id);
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
export function transferFilters(from: Kind, to: Kind, input: CardFilter) {
  const filter: CardFilter = {},
    removed: string[] = [],
    kept: string[] = [];
  for (const [key, value] of Object.entries(input)) {
    if (value === undefined || key === 'offset') continue;
    const name = key as keyof CardFilter;
    const scoped =
      name === 'states'
        ? sourceOf(from) !== sourceOf(to)
        : ['caseId', 'caseTypes', 'severities'].includes(name)
          ? caseSource(from) !== caseSource(to)
          : name === 'unit'
            ? backingUnit(from) !== backingUnit(to)
            : name === 'top'
              ? !hasTopFilter(to)
              : name === 'code'
                ? !hasCodeSearch(to)
                : name === 'workOrder'
                  ? !hasWorkOrderSearch(to)
                  : false;
    try {
      if (scoped) throw Error('Ámbito diferente');
      parseCardFilters(JSON.stringify({ [to]: { [name]: value } }));
      Object.assign(filter, { [name]: value });
      kept.push(filterLabels[name]);
    } catch {
      removed.push(filterLabels[name]);
    }
  }
  if (extended(to) && Object.keys(filter).length) filter.offset = 0;
  return { filter, removed, kept };
}

import { nonnegativePageOffset } from './pageOffset';
import { applyViewQuery } from './queryFilters';

const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
const dateFormat = /^\d{4}-\d{2}-\d{2}$/;
export const outputPageSize = 25;

export type OutputScopeKeys = Record<
  | 'calculation'
  | 'query'
  | 'from'
  | 'to'
  | 'family'
  | 'component'
  | 'padron'
  | 'exactSystem'
  | 'offset'
  | 'selected',
  string
>;

export function readOutputScope(params: URLSearchParams, keys: OutputScopeKeys) {
  const text = (key: string) => params.get(key) || '';
  return {
    calculation: text(keys.calculation),
    query: text(keys.query),
    from: text(keys.from),
    to: text(keys.to),
    family: params.getAll(keys.family),
    component: params.getAll(keys.component),
    padron: params.getAll(keys.padron),
    site: params.getAll('site'),
    exactSystem: params.get(keys.exactSystem),
    componentScope: params.get('componentScope'),
    offset: nonnegativePageOffset(params.get(keys.offset)),
    selected: text(keys.selected),
  };
}

const movementScopeKeys: OutputScopeKeys = {
  calculation: 'outputsCalculation',
  query: 'outputsQuery',
  from: 'outputsFrom',
  to: 'outputsTo',
  family: 'outputsFamily',
  component: 'outputsComponent',
  padron: 'outputsPadron',
  exactSystem: 'outputsExactSystem',
  offset: 'outputsOffset',
  selected: 'output',
};

export function readOutputFilters(params: URLSearchParams) {
  return {
    ...readOutputScope(params, movementScopeKeys),
    system: params.getAll('outputsSystem'),
    condition: params.get('outputsCondition'),
    sort: params.get('outputsSort') === 'date_asc' ? 'date_asc' : 'date_desc',
  };
}

export type OutputFilterValues = ReturnType<typeof readOutputFilters>;

export function outputCalculationValid(calculation: string) {
  return !calculation || uuid.test(calculation);
}

function validDate(date: string) {
  return !date || dateFormat.test(date);
}

export function outputDatesValid(from: string, to: string) {
  return validDate(from) && validDate(to) && (!from || !to || from <= to);
}

export function outputQueryError(
  { from, to }: { from: string; to: string },
  invalidCalculation: boolean,
  periodMessage: string,
) {
  if (invalidCalculation) return 'La versión indicada no es válida. Abre la versión actual.';
  return outputDatesValid(from, to) ? null : periodMessage;
}

export function outputListLocation(
  path: string,
  search: string,
  values: Record<string, string | string[]>,
  view?: string,
) {
  const next = new URLSearchParams(search);
  if (view) next.set('view', view);
  const updates = Object.fromEntries(
    Object.entries(values).map(([key, value]) => [key, value || null]),
  );
  applyViewQuery(next, updates, Object.keys(values));
  return path + (next.size ? '?' + next : '');
}

export function relatedOutputLocations(
  {
    padron,
    component,
    system,
  }: { padron: string | null; component: string | null; system: string | null },
  calculation: string,
  returnKey: 'outputsReturn' | 'repeatedReturn',
  returnTo: string,
) {
  const vehicleQuery = new URLSearchParams({
    vehicleCalculation: calculation,
    [returnKey]: returnTo,
  });
  const catalogQuery = new URLSearchParams({
    entity_component: component ?? '',
    entity_system: system || '',
    [returnKey]: returnTo,
  });
  return {
    vehicle:
      padron === null ? null : `/app/flota/vehiculos/${encodeURIComponent(padron)}?${vehicleQuery}`,
    catalog: component === null ? null : '/app/catalogo/componentes/detalle?' + catalogQuery,
  };
}

export function outputDetailId(selected: string) {
  const id = Number(selected);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export function outputReaderRequest(filters: OutputFilterValues, search: string) {
  const params = new URLSearchParams({
    query: search,
    offset: String(filters.offset),
    limit: String(outputPageSize),
    sort: filters.sort,
  });
  filters.site.forEach((site) => params.append('site', site));
  if (filters.calculation) params.set('calculation_id', filters.calculation);
  for (const [key, value] of [
    ['condition', filters.condition],
    ['exact_system', filters.exactSystem],
    ['component_scope', filters.componentScope],
  ] as const) {
    if (value !== null) params.set(key, value);
  }
  if (filters.from) params.set('date_from', filters.from);
  if (filters.to) params.set('date_to', filters.to);
  for (const key of ['family', 'system', 'component', 'padron'] as const) {
    filters[key].forEach((value) => params.append(key, value));
  }
  return params;
}

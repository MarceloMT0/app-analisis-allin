const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
const dateFormat = /^\d{4}-\d{2}-\d{2}$/;
export const outputPageSize = 25;

const offsetOf = (value: string | null) => {
  const offset = Number(value);
  return Number.isSafeInteger(offset) && offset >= 0 ? offset : 0;
};

export function readOutputFilters(params: URLSearchParams) {
  const text = (key: string) => params.get(key) || '';
  return {
    calculation: text('outputsCalculation'),
    query: text('outputsQuery'),
    from: text('outputsFrom'),
    to: text('outputsTo'),
    family: params.getAll('outputsFamily'),
    system: params.getAll('outputsSystem'),
    component: params.getAll('outputsComponent'),
    padron: params.getAll('outputsPadron'),
    site: params.getAll('site'),
    condition: params.get('outputsCondition'),
    exactSystem: params.get('outputsExactSystem'),
    componentScope: params.get('componentScope'),
    sort: params.get('outputsSort') === 'date_asc' ? 'date_asc' : 'date_desc',
    offset: offsetOf(params.get('outputsOffset')),
    selected: text('output'),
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

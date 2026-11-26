const base = '/app/flota/estado-piezas';
const detailFilters = ['family', 'state', 'code', 'pieceVehicle'];
export const partsPageSize = 25;
export const partsDetailPath = base + '/detalle';

export function partsOffset(raw: string | null) {
  const value = Number(raw);
  return Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0;
}

export function readPartsLocation(location: string, origin: string) {
  const url = new URL(location, origin);
  const params = url.searchParams;
  return {
    selected: url.pathname.endsWith('/detalle'),
    returnTo: url.pathname + url.search,
    component: params.get('entity_component') ?? '',
    system: params.get('entity_system') ?? '',
    query: params.get('query') ?? '',
    systems: params.getAll('system'),
    family: params.getAll('family'),
    state: params.getAll('state'),
    code: params.get('code') ?? '',
    offset: partsOffset(params.get('offset')),
    calculation: params.get('partsCalculation') ?? '',
    vehicle: params.get('pieceVehicle'),
  };
}

export type PartsLocation = ReturnType<typeof readPartsLocation>;

export function partsIndexLocation(search: string) {
  const params = new URLSearchParams(search);
  const offset = params.get('listOffset');
  for (const key of [
    'entity_component',
    'entity_system',
    ...detailFilters,
    'offset',
    'listOffset',
  ]) {
    params.delete(key);
  }
  if (offset && offset !== '0') params.set('offset', offset);
  return base + '?' + params;
}

export function partsDetailLocation(
  search: string,
  { component, system }: { component: string; system: string },
  offset: number,
  code?: string,
) {
  const params = new URLSearchParams(search);
  params.set('entity_component', component);
  params.set('entity_system', system);
  params.set('listOffset', String(offset));
  for (const key of ['offset', ...detailFilters]) params.delete(key);
  if (code !== undefined) params.set('code', code);
  return partsDetailPath + '?' + params;
}

export function partsContextLink(returnTo: string, path: string, values: Record<string, string>) {
  return path + '?' + new URLSearchParams({ ...values, partsReturn: returnTo });
}

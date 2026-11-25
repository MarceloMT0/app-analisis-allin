import type { FichaPanel } from './api';
import { queryParams, sameReadScope } from './queryFilters';

export const fichaPageSize = 25;

export type FichaListRead = { request: string; panel: FichaPanel };

export function fichaListRequest(
  query: string,
  family: string[],
  status: string[],
  offset: number,
) {
  return queryParams({
    query,
    family,
    operational_status: status,
    offset: String(offset),
    limit: String(fichaPageSize),
  }).toString();
}

export function visibleFichaPanel(
  read: FichaListRead | undefined,
  request: string,
  ready: boolean,
) {
  if (!read || !ready) return undefined;
  return read.request === request || sameReadScope(read.request, request) ? read.panel : undefined;
}

export async function findInitialFichaVehicle(
  requested: string,
  explicit: boolean,
  lookup: (query: string) => Promise<string | null>,
) {
  if (requested) {
    const found = await lookup(requested);
    if (found || explicit) return found;
  }
  return lookup('');
}

export function fichaVehicleLocation(base: string, search: string, padron: string | null) {
  const params = new URLSearchParams(search);
  for (const key of [...params.keys()]) {
    if (key.startsWith('bus') || key === 'vehicleCalculation' || key === 'vehicleSection')
      params.delete(key);
  }
  if (!padron) {
    params.set('lista', '1');
    return `${base}?${params}`;
  }
  params.delete('lista');
  return `${base}/${encodeURIComponent(padron)}?${params}`;
}

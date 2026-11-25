import { navigateViewQuery } from './navigation';
import type { ViewQueryPatch } from './queryFilters';
import { type StockOptions, stockStateLabels } from './stockData';

const listPageKeys = [
  'offset',
  'stockProduct',
  'stockUnit',
  'needsOffset',
  'positionsOffset',
  'alternativesOffset',
  'stockPadron',
  'stockFamily',
];

export function stockOffset(value: string | null) {
  if (!value || !/^\d+$/.test(value)) return 0;
  const offset = Number(value);
  return Number.isSafeInteger(offset) ? offset : 0;
}

export function updateStock(values: ViewQueryPatch, reset = false, replace = false) {
  const patch = Object.fromEntries(
    Object.entries(values).map(([key, value]) => [key, value === '' ? null : value]),
  );
  navigateViewQuery(patch, reset ? listPageKeys : [], replace);
}

export function stockPeriod(value: string | null) {
  return value === '30' || value === '60' ? value : '90';
}

export function stockSite(
  warehouse: string | null,
  site: string | null,
  mapping: StockOptions['warehouse_sites'],
) {
  if (!warehouse) return site || '';
  return (
    Object.entries(mapping || {}).find(
      ([, codes]) => codes.length === 1 && codes[0] === warehouse,
    )?.[0] || warehouse
  );
}

function locationFilter(site: string, mapping: StockOptions['warehouse_sites']) {
  return site === '__none__' || (mapping && Object.hasOwn(mapping, site)) ? 'site' : 'warehouse';
}

const requestFilters = ['component_scope', 'condition', 'demand', 'no_recent', 'reason', 'sort'];

export function stockRequest(
  identity: string,
  period: string,
  query: string,
  site: string,
  mapping: StockOptions['warehouse_sites'],
  params: URLSearchParams,
) {
  const request = new URLSearchParams({ calculation_id: identity, horizon: period, query });
  for (const key of requestFilters) {
    const value = params.get(key);
    if (value !== null) request.set(key, value);
  }
  if (site) request.set(locationFilter(site, mapping), site);
  for (const value of params.getAll('state')) {
    if (Object.hasOwn(stockStateLabels, value)) request.append('state', value);
  }
  return request.toString();
}

const clearKeys = ['query', 'site', 'warehouse', 'sector', 'state', ...requestFilters];
export function clearStockFilters() {
  updateStock({ ...Object.fromEntries(clearKeys.map((key) => [key, null])), horizon: '90' }, true);
}

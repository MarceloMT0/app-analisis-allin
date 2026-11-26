import type { RecordRow } from './Interventions';
import { maintenancePageOffset } from './MaintenancePageOffset';

export type WorkScope = { component: string; system: string };
export type WorkHistory = {
  items: RecordRow[];
  total: number;
  has_more: boolean;
  components: WorkScope[];
};
export type WorkAddressUpdate = (
  values: Record<string, string>,
  reset?: boolean,
  replace?: boolean,
) => void;
export const workPageSize = 25;
const conditions = new Set(['new', 'repair']);
const statuses = new Set(['active', 'voided']);
const datePattern = /^\d{4}-\d{2}-\d{2}$/;

function workDate(value: string) {
  return datePattern.test(value) ? value : '';
}

export const workConditionLabel = (condition: string) =>
  condition === 'new' ? 'Reemplazo nuevo' : 'Reparación';
export const workStatusLabel = (active: boolean) => (active ? 'Registrado' : 'Anulado');

export function readWorkFilters(params: URLSearchParams) {
  const get = (key: string) => params.get(key) || '';
  const condition = get('workType');
  const status = get('workStatus');
  return {
    query: get('workQuery'),
    condition: conditions.has(condition) ? condition : '',
    status: statuses.has(status) ? status : 'all',
    from: workDate(get('workFrom')),
    to: workDate(get('workTo')),
    padron: get('padron'),
    scope: { component: get('workComponent'), system: get('workSystem') },
    offset: maintenancePageOffset(params.get('workOffset')),
    selected: get('work'),
  };
}
export type WorkFilters = ReturnType<typeof readWorkFilters>;

const resetFields = [
  'workQuery',
  'padron',
  'workComponent',
  'workSystem',
  'workType',
  'workStatus',
  'workFrom',
  'workTo',
];
export const clearWorkFields = Object.fromEntries(resetFields.map((key) => [key, '']));

export function workRequest(filters: WorkFilters, search: string) {
  const request = new URLSearchParams({
    query: search,
    padron: filters.padron,
    status: filters.status,
    offset: String(filters.offset),
    limit: String(workPageSize),
  });
  if (filters.scope.component) {
    request.set('component', filters.scope.component);
    request.set('system', filters.scope.system);
  }
  if (filters.condition) request.set('condition', filters.condition);
  if (filters.from) request.set('date_from', filters.from);
  if (filters.to) request.set('date_to', filters.to);
  return request.toString();
}

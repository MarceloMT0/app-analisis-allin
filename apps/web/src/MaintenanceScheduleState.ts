import type { ViewQueryPatch } from './queryFilters';

export const schedulePageSize = 25;
export const scheduleAttention = ['vencido', 'proximo', 'revisar'];
const schedulePeriods = new Set([30, 60, 90]);
export const schedulePeriod = (value: number) => (schedulePeriods.has(value) ? value : null);

export type ScheduleFilters = {
  query: string;
  family: string[];
  states: string[];
  exactState: string;
  nextMps: string[];
  sort: string;
  offset: number;
  periodDays: number | null;
};

export type ScheduleTab = 'buses' | 'demand';

export function scheduleBusQuery(
  filters: ScheduleFilters,
  calculation: string | null,
  search: string,
) {
  const params = new URLSearchParams({
    query: search,
    sort: filters.sort,
    offset: String(filters.offset),
    limit: String(schedulePageSize),
  });
  if (filters.periodDays) params.set('period_days', String(filters.periodDays));
  if (calculation) params.set('calculation_id', calculation);
  filters.family.forEach((item) => params.append('family', item));
  if (filters.exactState) params.set('state', filters.exactState);
  else filters.states.forEach((item) => params.append('states', item));
  filters.nextMps.forEach((item) => params.append('next_mp', item));
  return params.toString();
}

export function selectedScheduleFilter({ exactState, periodDays, states }: ScheduleFilters) {
  if (exactState) return '';
  if (!states.length) return periodDays ? String(periodDays) : 'all';
  return !periodDays &&
    states.length === scheduleAttention.length &&
    scheduleAttention.every((state) => states.includes(state))
    ? 'attention'
    : '';
}

export function scheduleStatesParameter(states: string[], preview: boolean) {
  if (!states.length) return preview ? null : '';
  if (!preview && JSON.stringify(states) === JSON.stringify(scheduleAttention)) return null;
  return states;
}

export function scheduleQuickPatch(value: string, preview: boolean): ViewQueryPatch {
  const period = schedulePeriod(Number(value));
  return {
    state: null,
    states: scheduleStatesParameter(value === 'attention' ? scheduleAttention : [], preview),
    schedulePeriod: period ? String(period) : null,
    sort: period ? 'projected_date_asc' : null,
  };
}

export function emptyScheduleFilters(preview: boolean): ViewQueryPatch {
  return {
    ...scheduleQuickPatch('all', preview),
    query: null,
    family: null,
    nextMps: null,
  };
}

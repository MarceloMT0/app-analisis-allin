import { navigateViewQuery } from './navigation';
import { queryParams, type ViewQueryPatch } from './queryFilters';

export const clearHistoryDetail = {
  historyDetail: null,
  historyValid: null,
  historyOffset: null,
  historyInterval: null,
};
const dependentKeys = ['offset', ...Object.keys(clearHistoryDetail)];

export function updateHistoryQuery(patch: ViewQueryPatch, reset = true, push = false) {
  navigateViewQuery(patch, reset ? dependentKeys : [], !push);
}

export function historyRequest(
  values: Record<string, string | string[]> & { component: string; system: string },
) {
  const params = queryParams(values);
  if (values.component && !values.system) params.set('system', '');
  return params.toString();
}

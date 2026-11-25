import { navigateViewQuery } from './navigation';
import { queryParams, type ViewQueryPatch } from './queryFilters';

export type CriticalSelection = { component: string; system: string };

export const criticalPageSize = 25;
export const criticalSelectionLimit = 20;
export const criticalSelectionId = ({ component, system }: CriticalSelection) =>
  JSON.stringify([component, system]);
export const criticalDetailQuery = {
  criticalPadron: null,
  criticalComponent: null,
  criticalSystem: null,
};
const resultKeys = ['offset', 'criticalVehicle', ...Object.keys(criticalDetailQuery)];

export function updateCriticalQuery(patch: ViewQueryPatch, reset = true, push = false) {
  navigateViewQuery(patch, reset ? resultKeys : [], !push);
}

export function criticalComparisonScope({
  calculation,
  family,
  operational,
  sort,
  planned,
  selected,
  states,
}: {
  calculation: string;
  family: string[];
  operational: string[];
  sort: string;
  planned: boolean;
  selected: CriticalSelection[];
  states: string[];
}) {
  const request = queryParams({
    calculation_id: calculation,
    family,
    operational_status: operational,
    sort,
    scope: planned ? 'preventive_plan' : '',
  });
  if (!planned)
    for (const item of selected) {
      request.append('component', item.component);
      request.append('system', item.system);
    }
  for (const value of states) request.append('states', value);
  return request.toString();
}

import { queryParams, type ViewQueryPatch } from './queryFilters';

const separator = '\u001f';

export function componentIdentity(component: string, system: string) {
  return `${component}${separator}${system}`;
}

export function readAnalysisComponentScope(params: URLSearchParams) {
  const one = (key: string, fallback = '') => params.get(key) ?? fallback;
  const many = (key: string) => params.getAll(key).filter(Boolean);
  return {
    calculation: one('outputsCalculation'),
    component: one('component'),
    system: one('system'),
    dateFrom: one('dateFrom'),
    dateTo: one('dateTo'),
    site: many('site'),
    family: many('family'),
    padron: many('padron'),
    condition: many('condition'),
    unit: many('unit'),
    rankingDimension: one('rankingDimension', 'padron'),
    rankingMetric: one('rankingMetric', 'outputs'),
  };
}

export type AnalysisComponentScope = ReturnType<typeof readAnalysisComponentScope>;

export function analysisComponentRequest(scope: AnalysisComponentScope) {
  return queryParams({
    site: scope.site,
    calculation_id: scope.calculation,
    ranking_dimension: scope.rankingDimension,
    ranking_metric: scope.rankingMetric,
    component: scope.component,
    system: scope.system,
    date_from: scope.dateFrom,
    date_to: scope.dateTo,
    family: scope.family,
    padron: scope.padron,
    condition: scope.condition,
    unit: scope.unit,
  }).toString();
}

const componentFilters = {
  dateFrom: null,
  dateTo: null,
  family: null,
  padron: null,
  condition: null,
  unit: null,
};

export const clearComponentFilters: ViewQueryPatch = { ...componentFilters, site: null };

export function analysisComponentSelection(value: string): ViewQueryPatch {
  const [component, system] = value.split(separator);
  return { component: component || null, system: system || null, ...componentFilters };
}

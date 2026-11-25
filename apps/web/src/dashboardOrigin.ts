import type { CardFilter, DocumentCard } from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';
import { queryParams } from './queryFilters';

const movements = { path: '/app/datos/salidas', publication: 'outputsCalculation' };
const cases = { path: '/app/datos/salidas/repeticiones', publication: 'repeatedCalculation' };
const history = { path: '/app/flota/estado-piezas/historico', publication: 'historyCalculation' };
const origins = {
  outputs: movements,
  recurrence: movements,
  cases,
  liquids: cases,
  historical: history,
  life_reference: history,
  parts: { path: '/app/flota/estado-piezas', publication: 'partsCalculation' },
};
const readerFields = {
  view: '',
  family: 'family',
  padron: 'padron',
  condition: 'condition',
  system: 'exactSystem',
  query: 'query',
  from: 'dateFrom',
  to: 'dateTo',
};
const movementFields = {
  view: 'movimientos',
  family: 'outputsFamily',
  padron: 'outputsPadron',
  condition: 'outputsCondition',
  system: 'outputsExactSystem',
  query: 'outputsQuery',
  from: 'outputsFrom',
  to: 'outputsTo',
};

type OriginDomain = keyof typeof origins | 'demand';

export function hasDashboardOrigin(domain: string): domain is OriginDomain {
  return domain === 'demand' || Object.hasOwn(origins, domain);
}

function demandOrigin(context: DashboardContext, filter: CardFilter) {
  const params = queryParams({
    analysisReturn: context.location,
    scheduleCalculation: context.calculation,
    scheduleTab: 'demand',
    demandPeriod: String(filter.horizon || 90),
    demandQuery: filter.query || '',
  });
  return '/app/mantenimiento/programacion?' + params;
}

function addDetailIdentity(
  params: URLSearchParams,
  destination: (typeof origins)[keyof typeof origins],
  keys: typeof readerFields,
  filter: CardFilter,
) {
  if (filter.system !== undefined) params.set(keys.system, filter.system);
  if (destination === history && filter.componentScope) {
    const [component, system] = JSON.parse(filter.componentScope) as [string, string];
    params.set('component', component);
    params.set('system', system);
  }
  if (destination === cases && filter.caseId) params.set('repeatedCase', String(filter.caseId));
}

function addPeriod(
  params: URLSearchParams,
  keys: typeof readerFields,
  time: DocumentCard['time'],
  context: DashboardContext,
) {
  if (time !== 'period') return;
  if (context.from) params.set(keys.from, context.from);
  if (context.to) params.set(keys.to, context.to);
}

export function dashboardOrigin(
  domain: OriginDomain,
  time: DocumentCard['time'],
  context: DashboardContext,
  filter: CardFilter,
) {
  if (domain === 'demand') return demandOrigin(context, filter);
  const destination = origins[domain];
  const keys = destination === movements ? movementFields : readerFields;
  const params = queryParams({
    analysisReturn: context.location,
    [destination.publication]: context.calculation,
    view: keys.view,
    site: context.site || [],
    [keys.family]: context.family,
    [keys.padron]: context.padron,
    componentScope: filter.componentScope || '',
    [keys.condition]: filter.condition || '',
    [keys.query]: filter.query || '',
  });
  addPeriod(params, keys, time, context);
  addDetailIdentity(params, destination, keys, filter);
  return destination.path + '?' + params;
}

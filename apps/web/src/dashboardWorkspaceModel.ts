import {
  hasComponent,
  extended,
  isHistorical,
  kinds,
  parseCardFilters,
  type CardFilter,
  type CardFilters,
  type Kind,
} from './analysisCardCatalog';
import { defaultTile, parseLayout, type Tile } from './analysisDashboardLayout';
import { replaceContainer, transferFilters } from './analysisContainers';
import { dashboardView, dashboardViews } from './analysisDashboardViews';

const periods = ['12m', '6m', 'all', 'custom'] as const;
type DashboardPeriod = (typeof periods)[number];

function dashboardPeriod(value: string | null): DashboardPeriod {
  return periods.find((period) => period === value) ?? '12m';
}

export function readDashboardBookmark(params: URLSearchParams) {
  const viewId = dashboardView(params.get('dashboardView'));
  return {
    calculation: params.get('analysisCalculation') || '',
    viewId,
    preset: viewId ? dashboardViews[viewId] : null,
    period: dashboardPeriod(params.get('period')),
    site: params.getAll('site'),
    family: params.getAll('family'),
    padron: params.getAll('padron'),
    legacyScope: params.get('componentScope'),
    params,
  };
}

export type DashboardBookmark = ReturnType<typeof readDashboardBookmark>;

export function dashboardDates(
  bookmark: DashboardBookmark,
  publication?: { max_date: string | null; min_date: string | null },
) {
  const { params, period } = bookmark;
  if (period === 'custom')
    return { from: params.get('dateFrom') || '', to: params.get('dateTo') || '' };
  const to = publication?.max_date;
  if (!to) return { from: '', to: '' };
  if (period === 'all') return { from: publication.min_date || '', to };
  const [year, month] = to.split('-').map(Number);
  const start = new Date(Date.UTC(year, month - (period === '6m' ? 6 : 12), 1));
  return { from: start.toISOString().slice(0, 10), to };
}

export function readDashboardFilters(params: URLSearchParams, legacyScope: string | null) {
  let locals: CardFilters = {};
  try {
    locals = parseCardFilters(params.get('cardFilters'));
    if (legacyScope) parseCardFilters(JSON.stringify({ outputs: { componentScope: legacyScope } }));
    return { locals, error: '' };
  } catch {
    return { locals, error: 'Hay filtros de tarjeta inválidos en el enlace.' };
  }
}

function inheritedDashboardScope(id: Kind, scope: string | null) {
  return scope && isHistorical(id) && hasComponent(id) ? scope : null;
}

export function localDashboardFilter(
  id: Kind,
  filters: CardFilters,
  legacyScope: string | null,
): CardFilter {
  // Resolve old bookmarks per reader without expanding the shared scope into the URL.
  const local = filters[id];
  if (local) return local;
  const scope = inheritedDashboardScope(id, legacyScope);
  return scope ? { componentScope: scope } : {};
}

export function activeDashboardFilters(resolve: (id: Kind) => CardFilter) {
  return kinds.filter((id) =>
    Object.values(resolve(id)).some((value) =>
      Array.isArray(value) ? value.length > 0 : value !== undefined && value !== '',
    ),
  ).length;
}

export function dashboardFilterQuery(filters: CardFilters, legacyScope: string | null = null) {
  return {
    cardFilters: Object.keys(filters).length ? JSON.stringify(filters) : null,
    componentScope: legacyScope,
  };
}

export function patchDashboardFilter(
  current: CardFilters,
  id: Kind,
  local: CardFilter,
  patch: CardFilter | null,
  legacyScope: string | null = null,
) {
  const next = { ...current };
  if (patch === null) {
    if (inheritedDashboardScope(id, legacyScope)) next[id] = {};
    else delete next[id];
  } else
    next[id] = {
      ...local,
      ...patch,
      ...(extended(id) && !('offset' in patch) ? { offset: 0 } : {}),
    };
  return next;
}

const metricAliases: Partial<Record<Kind, string>> = {
  components: 'componentMetric',
  vehicles: 'vehicleMetric',
};

export function dashboardMetricKey(id: Kind) {
  return metricAliases[id] || `${id}Metric`;
}

export function dashboardMetric(params: URLSearchParams, id: Kind) {
  return params.get(dashboardMetricKey(id)) === 'cost' ? 'cost' : 'outputs';
}

export function bulkDashboardFilters(
  tiles: Tile[],
  current: CardFilters,
  resolve: (id: Kind) => CardFilter,
  scope: { component: string; system: string },
) {
  const next = { ...current };
  const componentScope = scope.component
    ? JSON.stringify([scope.component, scope.system])
    : undefined;
  for (const { id } of tiles) next[id] = { ...resolve(id), componentScope };
  return next;
}

function addedDashboardTile(tiles: Tile[], id: Kind) {
  if (tiles.some((tile) => tile.id === id)) throw Error('Este contenido ya está visible.');
  return [
    ...tiles,
    { ...defaultTile(id), x: 0, y: Math.max(0, ...tiles.map((tile) => tile.y + tile.h)) },
  ];
}

export function dashboardContainerChange(
  tiles: Tile[],
  filters: CardFilters,
  local: CardFilter,
  from: Kind | null,
  to: Kind,
  changeType: boolean,
) {
  const next = from ? replaceContainer(tiles, from, to, changeType) : addedDashboardTile(tiles, to);
  parseLayout(JSON.stringify({ version: 1, widgets: next }));
  const updated = { ...filters };
  if (from) delete updated[from];
  delete updated[to];
  const { filter, removed } = from ? transferFilters(from, to, local) : { filter: {}, removed: [] };
  if (Object.keys(filter).length) updated[to] = filter;
  return { next, updated, removed };
}

export function compatibleDashboardTiles(tiles: Tile[]) {
  return tiles.filter(({ id }) => hasComponent(id));
}

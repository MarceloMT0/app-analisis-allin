import {
  catalog,
  hasComponent,
  isHistorical,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';

export type LegacyMetric = 'outputs' | 'cost';

function appendLegacyCardIdentity(reader: URLSearchParams, id: Kind, filter: CardFilter) {
  if (!hasComponent(id)) return;
  if (filter.componentScope) reader.set('component_scope', filter.componentScope);
  if (filter.system !== undefined) reader.set('system', filter.system);
}

function appendLegacyReaderFilters(reader: URLSearchParams, filter: CardFilter) {
  if (filter.condition) reader.set('condition', filter.condition);
  if (filter.unit !== undefined) reader.set('unit', filter.unit);
  if (filter.origin) reader.set('origin', filter.origin);
  filter.caseTypes?.forEach((value) => reader.append('case_type', value));
  filter.severities?.forEach((value) => reader.append('severity', value));
  filter.states?.forEach((value) => reader.append('states', value));
}

function legacyReaderPath(
  reader: URLSearchParams,
  id: Kind,
  metric: LegacyMetric,
  filter: CardFilter,
) {
  const { source, field } = catalog[id];
  if (source === 'summary') return '/analisis/panel/resumen';
  if (source === 'ranking') {
    reader.set('dimension', field);
    reader.set('metric', metric);
    return '/analisis/panel/ranking';
  }
  if (source === 'repeated') {
    reader.set('include_events', 'false');
    reader.set('sort', 'priority');
    reader.set('limit', '5');
    return '/analisis/salidas-repetidas';
  }
  if (source === 'projection') reader.set('horizon', String(filter.horizon || 90));
  reader.set('domain', source);
  return '/analisis/panel/tarjeta';
}

export function legacyDashboardRequest(
  id: Kind,
  context: DashboardContext,
  filter: CardFilter,
  metric: LegacyMetric,
  supportsSite: boolean,
) {
  const reader = new URLSearchParams({ calculation_id: context.calculation });
  if (supportsSite) context.site?.forEach((site) => reader.append('site', site));
  context.family.forEach((family) => reader.append('family', family));
  context.padron.forEach((padron) => reader.append('padron', padron));
  if (isHistorical(id)) {
    if (context.from) reader.set('date_from', context.from);
    if (context.to) reader.set('date_to', context.to);
  }
  appendLegacyCardIdentity(reader, id, filter);
  appendLegacyReaderFilters(reader, filter);
  return { path: legacyReaderPath(reader, id, metric, filter), params: reader.toString() };
}

function legacyMonthRange({ from, to }: DashboardContext, month?: string) {
  if (!month) return { from, to };
  const [year, index] = month.split('-').map(Number);
  const first = `${month}-01`;
  const last = new Date(Date.UTC(year, index, 0)).toISOString().slice(0, 10);
  return { from: from && from > first ? from : first, to: to && to < last ? to : last };
}

const caseReaderFields = {
  from: 'dateFrom',
  to: 'dateTo',
  family: 'family',
  padron: 'padron',
  system: 'exactSystem',
};
const movementReaderFields = {
  from: 'outputsFrom',
  to: 'outputsTo',
  family: 'outputsFamily',
  padron: 'outputsPadron',
  system: 'outputsExactSystem',
};

function appendLegacyOriginFilters(
  target: URLSearchParams,
  fields: typeof caseReaderFields,
  filter: CardFilter,
) {
  if (filter.componentScope) target.set('componentScope', filter.componentScope);
  if (filter.system !== undefined) target.set(fields.system, filter.system);
  if (filter.condition) target.set('outputsCondition', filter.condition);
  filter.caseTypes?.forEach((type) => target.append('caseType', type));
  filter.severities?.forEach((severity) => target.append('severity', severity));
}

export function legacyDashboardOrigin(
  id: Kind,
  context: DashboardContext,
  filter: CardFilter,
  extra: Record<string, string> = {},
  month?: string,
) {
  const repeat = catalog[id].source === 'repeated';
  const fields = repeat ? caseReaderFields : movementReaderFields;
  const target = new URLSearchParams({
    analysisReturn: context.location,
    ...(repeat
      ? { repeatedCalculation: context.calculation }
      : { view: 'movimientos', outputsCalculation: context.calculation }),
  });
  context.site?.forEach((site) => target.append('site', site));
  const { from, to } = legacyMonthRange(context, month);
  if (from) target.set(fields.from, from);
  if (to) target.set(fields.to, to);
  context.family.forEach((family) => target.append(fields.family, family));
  context.padron.forEach((padron) => target.append(fields.padron, padron));
  appendLegacyOriginFilters(target, fields, filter);
  for (const [key, value] of Object.entries(extra)) {
    target.delete(key);
    target.set(key, value);
  }
  return `/app/datos/salidas${repeat ? '/repeticiones' : ''}?${target}`;
}

import type { CardFilter, DocumentCard, Kind } from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';

const localFieldNames: Record<string, string> = {
  componentScope: 'component_scope',
  caseTypes: 'case_type',
  severities: 'severity',
  caseId: 'case_id',
  workOrder: 'work_order',
};

const sampleLabels: Record<string, string> = {
  outputs: 'salidas',
  recurrence: 'intervalos ERP',
  historical: 'intervalos válidos',
  parts: 'posiciones',
  demand: 'necesidades',
  historical_demand: 'necesidades / respaldos',
  cases: 'casos',
  liquids: 'casos',
  preventive: 'buses',
  fleet: 'buses',
};

type CardTime = Pick<DocumentCard, 'domain' | 'time'>;

function appendLocalFilters(params: URLSearchParams, filter: CardFilter) {
  for (const [key, value] of Object.entries(filter)) {
    if (value === undefined) continue;
    const name = localFieldNames[key] || key;
    if (Array.isArray(value)) value.forEach((entry) => params.append(name, entry));
    else params.set(name, String(value));
  }
}

export function extendedCardRequest(
  id: Kind,
  spec: CardTime,
  context: DashboardContext,
  filter: CardFilter,
  supportsSite: boolean,
) {
  const params = new URLSearchParams({ calculation_id: context.calculation, card: id });
  if (supportsSite) context.site?.forEach((site) => params.append('site', site));
  context.family.forEach((family) => params.append('family', family));
  context.padron.forEach((padron) => params.append('padron', padron));
  if (spec.time === 'period' || spec.domain === 'cross') {
    if (context.from) params.set('date_from', context.from);
    if (context.to) params.set('date_to', context.to);
  }
  appendLocalFilters(params, filter);
  return params;
}

export function extendedCardTimeLabel(spec: CardTime, filter: CardFilter) {
  const horizon = filter.horizon || 90;
  if (spec.domain === 'historical_demand') return `${horizon} días · respaldo 12/24 meses`;
  if (spec.time === 'period') return 'Período seleccionado';
  if (spec.time === 'horizon') return `Próximos ${horizon} días`;
  return 'Al corte';
}

export function extendedCardSampleLabel(spec: { domain: string; operation?: string }) {
  return spec.operation === 'events'
    ? 'movimientos de evidencia'
    : sampleLabels[spec.domain] || 'observaciones';
}

export function isExtendedTabular(visual: string) {
  return visual === 'table' || visual === 'timeline';
}

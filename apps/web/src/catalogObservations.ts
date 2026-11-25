import type { CatalogObservation, ComponentItem } from './api';

type ReviewSection = 'productos' | 'frecuencias';
type ReviewRule = { section: ReviewSection; action?: string; technical?: true };
type ReviewItem = Pick<ComponentItem, 'code' | 'effective_component' | 'effective_system'>;

const reviewFrequency: ReviewRule = {
  section: 'frecuencias',
  action: 'Revisar frecuencia vigente',
};
const reviewCompatibility: ReviewRule = {
  section: 'productos',
  action: 'Revisar regla de compatibilidad',
};
const reviewRules = new Map<CatalogObservation['kind'], ReviewRule>([
  ['association_conflict', reviewCompatibility],
  ['configuration_conflict', reviewCompatibility],
  ['compatibility_missing_data', { section: 'productos', technical: true }],
  ['frequency_current_missing', reviewFrequency],
  ['frequency_current_conflict', reviewFrequency],
  ['frequency_technical_missing', { ...reviewFrequency, technical: true }],
]);

export function observationReturn(value: string | null): string | null {
  return value?.startsWith('/app/') && !value.includes('://') && !value.includes('\\')
    ? value
    : null;
}

function technicalReviewPadron(observation: CatalogObservation, rule?: ReviewRule) {
  return rule?.technical ? observation.padrons?.[0] : undefined;
}

function planReviewFamily(observation: CatalogObservation) {
  return observation.kind.startsWith('frequency_') ? observation.family : '';
}

export function observationAction(observation: CatalogObservation) {
  const rule = reviewRules.get(observation.kind);
  if (technicalReviewPadron(observation, rule) !== undefined) return 'Revisar datos técnicos';
  if (rule?.action) return rule.action;
  return planReviewFamily(observation) ? 'Ver problema en el plan' : 'Revisar clasificación';
}

function reviewParameters(code: string, observation: CatalogObservation, origin: string) {
  const params = new URLSearchParams({
    reviewCode: code,
    reviewIssue: observation.kind,
    reviewReturn: origin,
  });
  if (observation.family) params.set('reviewFamily', observation.family);
  if (observation.activity) params.set('reviewActivity', observation.activity);
  return params;
}

function componentReviewLocation(
  item: ReviewItem,
  section: ReviewSection,
  params: URLSearchParams,
) {
  if (!item.effective_component || !item.effective_system) return null;
  params.set('entity_component', item.effective_component);
  params.set('entity_system', item.effective_system);
  params.set('section', section);
  params.set(section === 'frecuencias' ? 'frequencyCode' : 'compatibilityCode', item.code);
  return `/app/catalogo/componentes/detalle?${params}`;
}

function planReviewLocation(observation: CatalogObservation, params: URLSearchParams) {
  const family = planReviewFamily(observation);
  if (!family) return null;
  params.set('planFamily', family);
  if (observation.activity)
    params.set('activity', observation.activity.trim().toLocaleUpperCase('es'));
  return `/app/mantenimiento/planes?${params}`;
}

export function observationLocation(
  item: ReviewItem,
  observation: CatalogObservation,
  origin: string,
) {
  const params = reviewParameters(item.code, observation, origin);
  const rule = reviewRules.get(observation.kind);
  const padron = technicalReviewPadron(observation, rule);
  if (padron !== undefined) {
    params.set('vehicleSection', 'technical');
    params.set('reviewPadron', padron);
    return `/app/flota/vehiculos/${encodeURIComponent(padron)}?${params}`;
  }
  const component = rule && componentReviewLocation(item, rule.section, params);
  return (
    component ||
    planReviewLocation(observation, params) ||
    `/app/catalogo/codigos/${encodeURIComponent(item.code)}?${params}`
  );
}

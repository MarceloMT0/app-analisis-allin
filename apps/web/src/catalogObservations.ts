import type { CatalogObservation, ComponentItem } from './api';

export function observationReturn(value: string | null): string | null {
  return value?.startsWith('/app/') && !value.includes('://') && !value.includes('\\')
    ? value
    : null;
}
export function observationAction(observation: CatalogObservation) {
  if (
    (observation.kind === 'compatibility_missing_data' ||
      observation.kind === 'frequency_technical_missing') &&
    observation.padrons?.length
  )
    return 'Revisar datos técnicos';
  if (observation.kind === 'association_conflict' || observation.kind === 'configuration_conflict')
    return 'Revisar regla de compatibilidad';
  if (
    observation.kind === 'frequency_current_missing' ||
    observation.kind === 'frequency_current_conflict' ||
    observation.kind === 'frequency_technical_missing'
  )
    return 'Revisar frecuencia vigente';
  return observation.kind.startsWith('frequency_') && observation.family
    ? 'Ver problema en el plan'
    : 'Revisar clasificación';
}
export function observationLocation(
  item: ComponentItem,
  observation: CatalogObservation,
  origin: string,
) {
  const params = new URLSearchParams({
    reviewCode: item.code,
    reviewIssue: observation.kind,
    reviewReturn: origin,
  });
  if (observation.family) params.set('reviewFamily', observation.family);
  if (observation.activity) params.set('reviewActivity', observation.activity);
  if (
    (observation.kind === 'compatibility_missing_data' ||
      observation.kind === 'frequency_technical_missing') &&
    observation.padrons?.length
  ) {
    params.set('vehicleSection', 'technical');
    params.set('reviewPadron', observation.padrons[0]);
    return `/app/flota/vehiculos/${encodeURIComponent(observation.padrons[0])}?${params}`;
  }
  const operationalFrequency = [
    'frequency_current_missing',
    'frequency_current_conflict',
    'frequency_technical_missing',
  ].includes(observation.kind);
  if (
    (operationalFrequency ||
      ['association_conflict', 'configuration_conflict', 'compatibility_missing_data'].includes(
        observation.kind,
      )) &&
    item.effective_component &&
    item.effective_system
  ) {
    params.set('entity_component', item.effective_component);
    params.set('entity_system', item.effective_system);
    params.set('section', operationalFrequency ? 'frecuencias' : 'productos');
    if (operationalFrequency) {
      params.set('frequencyCode', item.code);
    } else params.set('compatibilityCode', item.code);
    return `/app/catalogo/componentes/detalle?${params}`;
  }
  if (observation.kind.startsWith('frequency_') && observation.family) {
    params.set('planFamily', observation.family);
    if (observation.activity)
      params.set('activity', observation.activity.trim().toLocaleUpperCase('es'));
    return `/app/mantenimiento/planes?${params}`;
  }
  return `/app/catalogo/codigos/${encodeURIComponent(item.code)}?${params}`;
}

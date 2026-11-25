import { expect, test } from '@playwright/test';
import type { CatalogObservation } from '../src/api';
import {
  observationAction,
  observationLocation,
  observationReturn,
} from '../src/catalogObservations';

const origin = '/app/catalogo/codigos?query=ERP%2A&offset=25';
const item = {
  code: 'ERP/10 #',
  effective_component: 'ÁRBOL',
  effective_system: 'TRANSMISIÓN',
};

function observation(
  kind: CatalogObservation['kind'],
  data: Partial<CatalogObservation> = {},
): CatalogObservation {
  return { kind, message: '', family: '', activity: '', source_row: null, ...data };
}

function destination(code: typeof item, issue: CatalogObservation) {
  const url = new URL(observationLocation(code, issue, origin), 'http://localhost');
  expect(url.searchParams.get('reviewCode')).toBe(code.code);
  expect(url.searchParams.get('reviewIssue')).toBe(issue.kind);
  expect(url.searchParams.get('reviewReturn')).toBe(origin);
  return url;
}

test('technical data targets the first bus for either technical observation', () => {
  for (const kind of ['compatibility_missing_data', 'frequency_technical_missing'] as const) {
    const issue = observation(kind, {
      family: 'FAMILIA A',
      activity: ' mp ñ ',
      padrons: ['BUS/#1', 'BUS2'],
    });
    expect(observationAction(issue)).toBe('Revisar datos técnicos');
    const url = destination(item, issue);
    expect(url.pathname).toBe('/app/flota/vehiculos/BUS%2F%231');
    expect(Object.fromEntries(url.searchParams)).toMatchObject({
      reviewFamily: 'FAMILIA A',
      reviewActivity: ' mp ñ ',
      reviewPadron: 'BUS/#1',
      vehicleSection: 'technical',
    });
    expect(url.searchParams.has('frequencyCode')).toBe(false);
    expect(url.searchParams.has('compatibilityCode')).toBe(false);
  }
});

test('a scoped operational observation opens its exact component, tab and code', () => {
  for (const kind of [
    'frequency_current_missing',
    'frequency_current_conflict',
    'frequency_technical_missing',
  ] as const) {
    const issue = observation(kind, { family: 'FAMILIA A', activity: 'MP2', padrons: [] });
    expect(observationAction(issue)).toBe('Revisar frecuencia vigente');
    const url = destination(item, issue);
    expect(url.pathname).toBe('/app/catalogo/componentes/detalle');
    expect(Object.fromEntries(url.searchParams)).toMatchObject({
      entity_component: item.effective_component,
      entity_system: item.effective_system,
      section: 'frecuencias',
      frequencyCode: item.code,
    });
    expect(url.searchParams.has('compatibilityCode')).toBe(false);
  }
  for (const kind of [
    'association_conflict',
    'configuration_conflict',
    'compatibility_missing_data',
  ] as const) {
    const issue = observation(kind);
    expect(observationAction(issue)).toBe(
      kind === 'compatibility_missing_data'
        ? 'Revisar clasificación'
        : 'Revisar regla de compatibilidad',
    );
    const url = destination(item, issue);
    expect(url.pathname).toBe('/app/catalogo/componentes/detalle');
    expect(Object.fromEntries(url.searchParams)).toMatchObject({
      entity_component: item.effective_component,
      entity_system: item.effective_system,
      section: 'productos',
      compatibilityCode: item.code,
    });
    expect(url.searchParams.has('frequencyCode')).toBe(false);
  }
});

test('frequency and classification fallbacks preserve their different review scope', () => {
  const plan = observation('frequency_conflict', { family: 'FAMILIA A', activity: ' mp ñ ' });
  expect(observationAction(plan)).toBe('Ver problema en el plan');
  const planUrl = destination(item, plan);
  expect(planUrl.pathname).toBe('/app/mantenimiento/planes');
  expect(planUrl.searchParams.get('planFamily')).toBe('FAMILIA A');
  expect(planUrl.searchParams.get('activity')).toBe('MP Ñ');
  const withoutActivity = destination(
    item,
    observation('frequency_missing', { family: 'FAMILIA A' }),
  );
  expect(withoutActivity.pathname).toBe('/app/mantenimiento/planes');
  expect(withoutActivity.searchParams.has('activity')).toBe(false);
  const incomplete = { ...item, effective_system: '' };
  expect(
    destination(incomplete, observation('frequency_current_missing', { family: 'FAMILIA A' }))
      .pathname,
  ).toBe('/app/mantenimiento/planes');
  expect(
    destination({ ...item, effective_component: '' }, observation('configuration_conflict'))
      .pathname,
  ).toBe('/app/catalogo/codigos/ERP%2F10%20%23');
  for (const issue of [
    observation('classification_conflict'),
    observation('frequency_missing'),
    observation('association_conflict'),
  ]) {
    const url = destination(incomplete, issue);
    expect(url.pathname).toBe('/app/catalogo/codigos/ERP%2F10%20%23');
    expect(url.searchParams.has('reviewFamily')).toBe(false);
    expect(url.searchParams.has('reviewActivity')).toBe(false);
  }
});

test('return destinations accept only internal app locations', () => {
  expect(observationReturn(origin)).toBe(origin);
  for (const url of [
    null,
    '',
    '//host/app/catalogo',
    '/app/catalogo?x=https://host',
    '/app/a\\b',
  ]) {
    expect(observationReturn(url)).toBeNull();
  }
});

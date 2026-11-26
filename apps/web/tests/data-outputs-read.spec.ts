import { expect, test } from '@playwright/test';
import {
  outputCalculationValid,
  outputDatesValid,
  outputDetailId,
  outputListLocation,
  outputQueryError,
  outputReaderRequest,
  readOutputFilters,
  relatedOutputLocations,
} from '../src/dataOutputsRead';

test('movement requests preserve repeated selections, exact blanks and debounced search', () => {
  const location = new URLSearchParams({
    outputsCalculation: '00000000-0000-4000-8000-000000000001',
    outputsQuery: 'new draft',
    outputsExactSystem: '',
    outputsCondition: 'REPARADO',
    componentScope: '["FILTRO",""]',
    outputsFrom: '2026-10-01',
    outputsTo: '2026-10-28',
    outputsOffset: '25',
    outputsSort: 'date_asc',
    output: '1',
  });
  location.append('outputsFamily', 'A, B');
  location.append('outputsFamily', 'VW');
  location.append('outputsPadron', '805');
  location.append('outputsComponent', 'FILTRO');
  location.append('outputsSystem', 'MOTOR');
  location.append('site', '__none__');
  const filters = readOutputFilters(location);
  expect(filters.query).toBe('new draft');
  expect(filters.selected).toBe('1');
  expect([...outputReaderRequest(filters, 'previous*')]).toEqual([
    ['query', 'previous*'],
    ['offset', '25'],
    ['limit', '25'],
    ['sort', 'date_asc'],
    ['site', '__none__'],
    ['calculation_id', '00000000-0000-4000-8000-000000000001'],
    ['condition', 'REPARADO'],
    ['exact_system', ''],
    ['component_scope', '["FILTRO",""]'],
    ['date_from', '2026-10-01'],
    ['date_to', '2026-10-28'],
    ['family', 'A, B'],
    ['family', 'VW'],
    ['system', 'MOTOR'],
    ['component', 'FILTRO'],
    ['padron', '805'],
  ]);
});

test('output navigation removes empty scalars but keeps exact and repeated values', () => {
  const movements = '/app/datos/salidas';
  const repeated = '/app/datos/salidas/repeticiones';
  expect(
    outputListLocation(
      movements,
      '?view=old&other=keep&outputsQuery=old&outputsOffset=25&output=2&site=A&site=B',
      { outputsQuery: '', site: ['A, B', ''], outputsOffset: '' },
      'movimientos',
    ),
  ).toBe(movements + '?view=movimientos&other=keep&output=2&site=A%2C+B&site=');
  expect(
    outputListLocation(repeated, '?offset=50&caseType=REVIEW', { offset: '', caseType: [] }),
  ).toBe(repeated);
  expect(
    outputListLocation(repeated, '?site=First&dateFrom=2026-09-21', { site: ['Second'] }),
  ).toBe(repeated + '?dateFrom=2026-09-21&site=Second');
  const invalidRange = { from: '2026-10-28', to: '2026-10-20' };
  expect(outputQueryError(invalidRange, true, 'Error período')).toContain('versión');
  expect(outputQueryError(invalidRange, false, 'Error período')).toBe('Error período');
  expect(outputQueryError({ from: '', to: '' }, false, 'Error período')).toBe(null);
});

test('related output links preserve their origin and distinguish empty and absent identities', () => {
  const calculation = 'published';
  const returnTo = '/app/datos/salidas/repeticiones?repeatedCase=3&site=A%2CB';
  const caseLinks = relatedOutputLocations(
    { padron: '12/4?', component: '', system: null },
    calculation,
    'repeatedReturn',
    returnTo,
  );
  const vehicle = new URL(caseLinks.vehicle!, 'http://app.test');
  const component = new URL(caseLinks.catalog!, 'http://app.test');
  expect(vehicle.pathname).toBe('/app/flota/vehiculos/12%2F4%3F');
  expect(vehicle.searchParams.get('vehicleCalculation')).toBe(calculation);
  expect(vehicle.searchParams.get('repeatedReturn')).toBe(returnTo);
  expect(component.searchParams.get('entity_component')).toBe('');
  expect(component.searchParams.get('entity_system')).toBe('');
  expect(component.searchParams.get('repeatedReturn')).toBe(returnTo);
  expect(
    relatedOutputLocations(
      { padron: null, component: null, system: 'MOTOR' },
      calculation,
      'outputsReturn',
      '/app/datos/salidas',
    ),
  ).toEqual({ vehicle: null, catalog: null });
});

test('movement readers use a live lookup with empty filters, and reject invalid ranges and IDs', () => {
  const filters = readOutputFilters(new URLSearchParams('outputsOffset=-1&outputsSort=unknown'));
  expect([...outputReaderRequest(filters, '')]).toEqual([
    ['query', ''],
    ['offset', '0'],
    ['limit', '25'],
    ['sort', 'date_desc'],
  ]);
  expect(outputCalculationValid('')).toBe(true);
  expect(outputCalculationValid('legacy')).toBe(false);
  expect(outputDatesValid('', '2026-10-28')).toBe(true);
  expect(outputDatesValid('2026-10-28', '')).toBe(true);
  expect(outputDatesValid('2026-10-28', '2026-10-28')).toBe(true);
  expect(outputDatesValid('2026-10-29', '2026-10-28')).toBe(false);
  expect(outputDatesValid('2026-10-28', 'yesterday')).toBe(false);
  expect(outputDatesValid('yesterday', '2026-10-28')).toBe(false);
  expect(['', 'NaN', '0', '-1', '1.25', '9007199254740992'].map(outputDetailId)).toEqual(
    Array(6).fill(null),
  );
  expect(outputDetailId('1')).toBe(1);
});

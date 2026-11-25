import { expect, test } from '@playwright/test';
import {
  outputCalculationValid,
  outputDatesValid,
  outputDetailId,
  outputReaderRequest,
  readOutputFilters,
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

import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import type { LiquidHistory, LiquidRow } from '../src/liquidConsumptionApi';
import {
  liquidDetailRow,
  liquidEvidenceRequest,
  liquidHistoryRequest,
  liquidMonthWindow,
  readLiquidDate,
  type LiquidMonth,
} from '../src/liquidEvidence';

const reference = { value: 10, sample_count: 7, minimum_samples: 4 };
const consumption: LiquidRow = {
  window_start: '2026-07-03',
  window_end: '2026-08-24',
  padron: '101',
  family: 'A',
  unit: 'GLN',
  quantity: 7,
  distance_km: 10_000,
  rate_per_15000_km: 10.5,
  issues: [],
  status: 'comparable',
  rank: 1,
  family_rate: reference,
  fleet_rate: reference,
  family_quantity: reference,
  fleet_quantity: reference,
  family_difference_percent: 5,
  fleet_difference_percent: 5,
};
const close: LiquidMonth = {
  date_from: '2026-08-01',
  date_to: '2026-08-31',
  partial: false,
  no_distance_in_month: false,
  consumption,
};

test('the comparison date is within the published inclusive dates', () => {
  const dates = { coverage_start: '2026-08-01', coverage_end: '2026-08-31' };
  assert.deepEqual(readLiquidDate('', dates), { end: '2026-08-31', validDate: true });
  assert.deepEqual(readLiquidDate('2026-08-01', dates), { end: '2026-08-01', validDate: true });
  assert.deepEqual(readLiquidDate('2026-07-31', dates), { end: '2026-07-31', validDate: false });
  assert.deepEqual(readLiquidDate('2026-09-01', dates), { end: '2026-09-01', validDate: false });
  assert.deepEqual(readLiquidDate(''), { end: '', validDate: false });
  assert.deepEqual(readLiquidDate('2026-08-15'), { end: '2026-08-15', validDate: true });
  assert.deepEqual(readLiquidDate('2026-08-15', { ...dates, coverage_start: null }), {
    end: '2026-08-15',
    validDate: true,
  });
  assert.deepEqual(readLiquidDate('2026-08-15', { ...dates, coverage_end: null }), {
    end: '2026-08-15',
    validDate: true,
  });
});

test('history evidence uses the published window unless the month has no distance or no window', () => {
  assert.deepEqual(liquidMonthWindow(close), { from: '2026-07-03', to: '2026-08-24' });
  assert.deepEqual(liquidMonthWindow({ ...close, no_distance_in_month: true }), {
    from: '2026-08-01',
    to: '2026-08-31',
  });
  assert.deepEqual(
    liquidMonthWindow({
      ...close,
      consumption: { ...consumption, window_start: null, window_end: '' },
    }),
    { from: '2026-08-01', to: '2026-08-31' },
  );
});

test('the overview falls back only to the close for the pinned date', () => {
  const history: LiquidHistory = { calculation_id: 'PIN', padron: '101', items: [close] };
  const ranked = { ...consumption, quantity: 73 };
  assert.equal(liquidDetailRow(ranked, history, close.date_to), ranked);
  assert.equal(liquidDetailRow(undefined, history, close.date_to), consumption);
  assert.equal(liquidDetailRow(undefined, history, close.date_from), undefined);
  assert.equal(liquidDetailRow(undefined, { ...history, items: [] }, close.date_to), undefined);
  assert.equal(liquidDetailRow(undefined, undefined, close.date_to), undefined);
  const earlier = { ...close, date_to: '2026-07-31', consumption: ranked };
  assert.equal(
    liquidDetailRow(undefined, { ...history, items: [earlier, close] }, close.date_to),
    consumption,
  );
});

test('monthly and ERP reads preserve the publication, exact filters and page size', () => {
  const base = { calculation_id: 'PIN', liquid_id: 'ACEITE MOTOR', unit: 'GLN' };
  const monthly = new URLSearchParams(liquidHistoryRequest(base, 6, ['SEDE, A', '__none__']));
  assert.deepEqual(
    [...monthly],
    [
      ['calculation_id', 'PIN'],
      ['liquid_id', 'ACEITE MOTOR'],
      ['unit', 'GLN'],
      ['months', '6'],
      ['site', 'SEDE, A'],
      ['site', '__none__'],
    ],
  );
  const evidence = new URLSearchParams(
    liquidEvidenceRequest('PIN', 'ACEITE MOTOR', 'GLN', '2026-07-03', '2026-08-24', 25),
  );
  assert.deepEqual(
    [...evidence],
    [
      ['calculation_id', 'PIN'],
      ['liquid_id', 'ACEITE MOTOR'],
      ['unit', 'GLN'],
      ['date_from', '2026-07-03'],
      ['date_to', '2026-08-24'],
      ['offset', '25'],
      ['limit', '25'],
    ],
  );
});

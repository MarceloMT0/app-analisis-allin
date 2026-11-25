import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import type { LiquidOptions } from '../src/liquidConsumptionApi';
import { defaultFleetLiquid, liquidPublicationFilters } from '../src/liquidPublicationFilters';

const coolant = { id: 'coolant', component: 'REFRIGERANTE', system: 'MOTOR', units: ['GLN'] };
const oil = { id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN'] };
const publication: LiquidOptions = {
  calculation_id: 'next',
  available: true,
  coverage_start: '2026-01-01',
  coverage_end: '2026-10-28',
  families: [],
  liquids: [coolant, oil],
};

test('the liquid default prefers motor oil, then the first published option', () => {
  assert.equal(defaultFleetLiquid(), undefined);
  assert.equal(defaultFleetLiquid([coolant, oil]), oil);
  assert.equal(defaultFleetLiquid([coolant]), coolant);
});

test('adopting a publication keeps the current liquid and cutoff inside its coverage', () => {
  const selection = new URLSearchParams('liquid=coolant&until=2026-10-28&recentOffset=25');
  assert.deepEqual(liquidPublicationFilters(publication, selection), {
    liquidCalculation: 'next',
    liquid: 'coolant',
    until: '2026-10-28',
    recentOffset: null,
  });
});

test('missing liquids and dates outside the new coverage fall back to the publication', () => {
  for (const until of ['2025-12-31', '2026-10-29', '']) {
    const selection = new URLSearchParams({ liquid: 'removed', until });
    assert.deepEqual(liquidPublicationFilters(publication, selection), {
      liquidCalculation: 'next',
      liquid: 'oil',
      until: null,
      recentOffset: null,
    });
  }
  assert.deepEqual(
    liquidPublicationFilters({ ...publication, liquids: [] }, new URLSearchParams()),
    { liquidCalculation: 'next', liquid: null, until: null, recentOffset: null },
  );
});

import { expect, test } from '@playwright/test';
import type { DashboardContext } from '../src/AnalysisDashboardCard';
import {
  extendedCardRequest,
  extendedCardSampleLabel,
  extendedCardTimeLabel,
  isExtendedTabular,
} from '../src/extendedDashboardReader';

const context: DashboardContext = {
  calculation: 'publicación',
  site: ['CENTRAL', '__none__'],
  family: ['A, B', 'VW'],
  padron: ['805'],
  from: '2026-01-01',
  to: '2026-02-28',
  location: '/app/datos/panel',
  ready: true,
};

test('the extended reader keeps exact blanks, page, repeated filters and the period', () => {
  const params = extendedCardRequest(
    'doc_test',
    { domain: 'outputs', time: 'period' },
    context,
    { system: '', caseTypes: ['A', 'B'], severities: ['Alta'], workOrder: '01', offset: 0 },
    true,
  );
  expect([...params]).toEqual([
    ['calculation_id', 'publicación'],
    ['card', 'doc_test'],
    ['site', 'CENTRAL'],
    ['site', '__none__'],
    ['family', 'A, B'],
    ['family', 'VW'],
    ['padron', '805'],
    ['date_from', '2026-01-01'],
    ['date_to', '2026-02-28'],
    ['system', ''],
    ['case_type', 'A'],
    ['case_type', 'B'],
    ['severity', 'Alta'],
    ['work_order', '01'],
    ['offset', '0'],
  ]);
});

test('site and date visibility follow the card contract without losing local identity', () => {
  const scope = { componentScope: '["FILTRO",""]', caseId: 4, offset: undefined };
  const params = extendedCardRequest(
    'doc_test',
    { domain: 'fleet', time: 'cutoff' },
    context,
    scope,
    false,
  );
  expect(params.get('component_scope')).toBe('["FILTRO",""]');
  expect(params.get('case_id')).toBe('4');
  expect(params.has('site')).toBe(false);
  expect(params.has('date_from')).toBe(false);
  expect(params.has('offset')).toBe(false);
  const cross = extendedCardRequest(
    'doc_test',
    { domain: 'cross', time: 'cutoff' },
    { ...context, from: '', site: undefined },
    {},
    true,
  );
  expect(cross.has('site')).toBe(false);
  expect(cross.has('date_from')).toBe(false);
  expect(cross.get('date_to')).toBe('2026-02-28');
  expect(extendedCardTimeLabel({ domain: 'historical_demand', time: 'horizon' }, {})).toBe(
    '90 días · respaldo 12/24 meses',
  );
  expect(extendedCardTimeLabel({ domain: 'demand', time: 'horizon' }, { horizon: 60 })).toBe(
    'Próximos 60 días',
  );
  expect(extendedCardTimeLabel({ domain: 'outputs', time: 'period' }, {})).toBe(
    'Período seleccionado',
  );
  expect(extendedCardTimeLabel({ domain: 'fleet', time: 'cutoff' }, {})).toBe('Al corte');
  expect(extendedCardSampleLabel({ domain: 'outputs', operation: 'events' })).toBe(
    'movimientos de evidencia',
  );
  expect(extendedCardSampleLabel({ domain: 'fleet' })).toBe('buses');
  expect(extendedCardSampleLabel({ domain: 'cross' })).toBe('observaciones');
});

test('tables and timelines use the tabular reader while line charts do not', () => {
  expect(isExtendedTabular('table')).toBe(true);
  expect(isExtendedTabular('timeline')).toBe(true);
  expect(isExtendedTabular('line')).toBe(false);
});

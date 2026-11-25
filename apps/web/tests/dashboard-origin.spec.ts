import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import { dashboardOrigin, hasDashboardOrigin } from '../src/dashboardOrigin';

const base = 'http://localhost';
const context = {
  calculation: 'run-qa',
  site: ['CENTRAL', '__none__'],
  family: ['FAMILIA A', 'FAMILIA, B'],
  padron: ['101', '102'],
  from: '2026-01-01',
  to: '2026-10-29',
  location: '/app/datos/panel?analysisCalculation=run-qa&query=FILTRO*QA',
  ready: true,
};

test('the demand origin keeps its publication, horizon, wildcard and return using canonical fields', () => {
  assert.equal(hasDashboardOrigin('demand'), true);
  assert.equal(hasDashboardOrigin('outputs'), true);
  assert.equal(hasDashboardOrigin('historical_demand'), false);
  assert.equal(hasDashboardOrigin('constructor'), false);
  const url = new URL(
    dashboardOrigin('demand', 'horizon', context, { horizon: 30, query: 'FILTRO*QA' }),
    base,
  );
  assert.equal(url.pathname, '/app/mantenimiento/programacion');
  assert.deepEqual(Object.fromEntries(url.searchParams), {
    analysisReturn: context.location,
    scheduleCalculation: 'run-qa',
    scheduleTab: 'demand',
    demandPeriod: '30',
    demandQuery: 'FILTRO*QA',
  });
  const defaults = new URL(dashboardOrigin('demand', 'horizon', context, {}), base).searchParams;
  assert.equal(defaults.get('demandPeriod'), '90');
  assert.equal(defaults.has('demandQuery'), false);
});

test('movement origins preserve their canonical fields and repeated scope values', () => {
  for (const domain of ['outputs', 'recurrence'] as const) {
    const url = new URL(
      dashboardOrigin(domain, 'period', context, { system: '', condition: 'NUEVO', query: 'OT*' }),
      base,
    );
    assert.equal(url.pathname, '/app/datos/salidas');
    const query = url.searchParams;
    assert.equal(query.get('outputsCalculation'), 'run-qa');
    assert.equal(query.get('view'), 'movimientos');
    assert.deepEqual(query.getAll('site'), context.site);
    assert.deepEqual(query.getAll('outputsFamily'), context.family);
    assert.deepEqual(query.getAll('outputsPadron'), context.padron);
    assert.equal(query.get('outputsExactSystem'), '');
    assert.equal(query.get('outputsCondition'), 'NUEVO');
    assert.equal(query.get('outputsQuery'), 'OT*');
    assert.equal(query.get('outputsFrom'), context.from);
    assert.equal(query.get('outputsTo'), context.to);
  }
});

test('historical, repeated and parts origins retain their own exact identities', () => {
  const componentScope = JSON.stringify(['FILTRO', '']);
  for (const domain of ['historical', 'life_reference'] as const) {
    const url = new URL(
      dashboardOrigin(domain, 'period', { ...context, from: '' }, { componentScope }),
      base,
    );
    assert.equal(url.pathname, '/app/flota/estado-piezas/historico');
    const query = url.searchParams;
    assert.equal(query.get('historyCalculation'), 'run-qa');
    assert.equal(query.get('component'), 'FILTRO');
    assert.equal(query.get('system'), '');
    assert.equal(query.get('componentScope'), componentScope);
    assert.equal(query.has('dateFrom'), false);
    assert.equal(query.get('dateTo'), context.to);
  }
  for (const domain of ['cases', 'liquids'] as const) {
    const url = new URL(
      dashboardOrigin(domain, 'period', { ...context, to: '' }, { caseId: 19 }),
      base,
    );
    assert.equal(url.pathname, '/app/datos/salidas/repeticiones');
    assert.equal(url.searchParams.get('repeatedCalculation'), 'run-qa');
    assert.equal(url.searchParams.get('repeatedCase'), '19');
    assert.equal(url.searchParams.get('dateFrom'), context.from);
    assert.equal(url.searchParams.has('dateTo'), false);
  }
  const url = new URL(
    dashboardOrigin(
      'parts',
      'cutoff',
      { ...context, site: undefined },
      { system: 'MOTOR', caseId: 19, componentScope },
    ),
    base,
  );
  assert.equal(url.pathname, '/app/flota/estado-piezas');
  const query = url.searchParams;
  assert.equal(query.get('partsCalculation'), 'run-qa');
  assert.equal(query.get('exactSystem'), 'MOTOR');
  assert.deepEqual(query.getAll('family'), context.family);
  assert.deepEqual(query.getAll('padron'), context.padron);
  for (const field of ['component', 'repeatedCase', 'site', 'dateFrom', 'dateTo'])
    assert.equal(query.has(field), false);
});

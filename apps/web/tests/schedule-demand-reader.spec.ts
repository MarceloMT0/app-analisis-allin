import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import { demandReaderRequest, readDemandListView } from '../src/scheduleDemandReader';

const origin = 'http://localhost';
const scope = { calculationId: 'publication-qa', period: 60 };

test('demand bookmarks select the unresolved list only for its exact view name', () => {
  assert.equal(readDemandListView('unresolved'), 'unresolved');
  assert.equal(readDemandListView('products'), 'products');
  assert.equal(readDemandListView('retired-view'), 'products');
});

test('each demand reader keeps its own offset, page size and exact filter contract', () => {
  const product = new URL(
    demandReaderRequest(scope, { kind: 'products', query: ' ACE*Ñ+1 ' }, 100),
    origin,
  );
  assert.equal(product.pathname, '/proyeccion/preventiva/demanda');
  assert.deepEqual(Object.fromEntries(product.searchParams), {
    calculation_id: 'publication-qa',
    period_days: '60',
    offset: '100',
    limit: '50',
    query: ' ACE*Ñ+1 ',
  });

  const unresolved = new URL(
    demandReaderRequest(scope, { kind: 'unresolved', query: '' }, 25),
    origin,
  );
  assert.equal(unresolved.pathname, '/proyeccion/preventiva/demanda/por-resolver');
  assert.equal(unresolved.searchParams.get('limit'), '25');
  assert.equal(unresolved.searchParams.get('query'), '');

  const breakdown = new URL(
    demandReaderRequest(scope, { kind: 'breakdown', code: 'QA/Ñ+02.N', unit: 'GLN' }, 50),
    origin,
  );
  assert.equal(breakdown.pathname, '/proyeccion/preventiva/demanda/necesidades');
  assert.deepEqual(Object.fromEntries(breakdown.searchParams), {
    calculation_id: 'publication-qa',
    period_days: '60',
    offset: '50',
    limit: '25',
    code: 'QA/Ñ+02.N',
    unit: 'GLN',
  });
});

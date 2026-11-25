import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import { describeSites, siteDisplayName } from '../src/siteDisplay';

test('only the exact no-site identity gets a display label', () => {
  assert.equal(siteDisplayName('__none__'), 'Sin sede');
  assert.equal(siteDisplayName('__NONE__'), '__NONE__');
  assert.equal(siteDisplayName('BERLIN'), 'BERLIN');
  assert.equal(siteDisplayName('SEDE, A'), 'SEDE, A');
});

test('site evidence separates no data, one site and a list of sites', () => {
  assert.equal(describeSites(undefined), null);
  assert.equal(describeSites([]), null);
  assert.deepEqual(describeSites(['__none__']), { title: 'Sin sede', label: 'Sin sede' });
  assert.deepEqual(describeSites(['CENTRAL', '__none__', 'SEDE, A']), {
    title: 'CENTRAL · Sin sede · SEDE, A',
    label: 'Varias sedes · CENTRAL · Sin sede · SEDE, A',
  });
});

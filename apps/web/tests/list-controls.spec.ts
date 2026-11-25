import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import {
  filterLabel,
  fleetPageCaption,
  fleetPageState,
  toggleFilterSelection,
} from '../src/listControls';

test('selection labels use exact identities, including a blank value', () => {
  const options = [
    { value: 'A', label: 'LÍNEA, A' },
    { value: 'a', label: 'Otra familia' },
    { value: '', label: 'Sin sistema' },
  ];
  assert.equal(filterLabel(options, 'A'), 'LÍNEA, A');
  assert.equal(filterLabel(options, 'a'), 'Otra familia');
  assert.equal(filterLabel(options, ''), 'Sin sistema');
  assert.equal(filterLabel(options, 'legacy'), undefined);
});

test('selecting sorts exact values and deselecting preserves other choices', () => {
  const selected = ['B', 'LÍNEA, A'];
  assert.deepEqual(toggleFilterSelection(selected, 'A'), ['A', 'B', 'LÍNEA, A']);
  assert.deepEqual(toggleFilterSelection(selected, 'B'), ['LÍNEA, A']);
  assert.deepEqual(toggleFilterSelection(['', 'B'], ''), ['B']);
  assert.deepEqual(selected, ['B', 'LÍNEA, A']);
});

test('pagination handles exact boundaries, incomplete pages and busy results', () => {
  assert.deepEqual(fleetPageState(0, 0, 25, false), {
    range: null,
    showButtons: false,
    previous: 0,
    next: 25,
    previousDisabled: true,
    nextDisabled: true,
  });
  assert.deepEqual(fleetPageState(25, 0, 25, false), {
    range: [1, 25],
    showButtons: false,
    previous: 0,
    next: 25,
    previousDisabled: true,
    nextDisabled: true,
  });
  assert.deepEqual(fleetPageState(25, 1, 25, false), {
    range: [2, 25],
    showButtons: true,
    previous: 0,
    next: 26,
    previousDisabled: false,
    nextDisabled: true,
  });
  assert.deepEqual(fleetPageState(26, 0, 25, false), {
    range: [1, 25],
    showButtons: true,
    previous: 0,
    next: 25,
    previousDisabled: true,
    nextDisabled: false,
  });
  assert.deepEqual(fleetPageState(26, 25, 25, false), {
    range: [26, 26],
    showButtons: true,
    previous: 0,
    next: 50,
    previousDisabled: false,
    nextDisabled: true,
  });
  assert.deepEqual(fleetPageState(71, 30, 25, true), {
    range: [31, 55],
    showButtons: true,
    previous: 5,
    next: 55,
    previousDisabled: true,
    nextDisabled: true,
  });
  assert.deepEqual(fleetPageState(26, 26, 25, false), {
    range: null,
    showButtons: true,
    previous: 1,
    next: 51,
    previousDisabled: false,
    nextDisabled: true,
  });
});

test('the caption preserves server ranges and their display format', () => {
  assert.equal(fleetPageCaption([51, 62], '1.280'), '51–62 de 1.280');
  assert.equal(fleetPageCaption(null, '1.280'), '0 resultados');
});

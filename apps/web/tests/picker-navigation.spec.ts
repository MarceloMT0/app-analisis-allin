import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import { componentPickerOptions } from '../src/componentPickerOptions';
import { pickerAction, pickerInitialQuery, startsPickerSearch } from '../src/pickerNavigation';

test('picker navigation clamps arrows and enables Home and End only where supported', () => {
  assert.deepEqual(pickerAction('ArrowDown', 1, 4, false), { position: 2 });
  assert.deepEqual(pickerAction('ArrowUp', 2, 4, false), { position: 1 });
  assert.deepEqual(pickerAction('ArrowDown', 3, 4, true), { position: 3 });
  assert.deepEqual(pickerAction('ArrowUp', 0, 4, true), { position: 0 });
  assert.deepEqual(pickerAction('ArrowDown', -1, 0, false), { position: 0 });
  assert.deepEqual(pickerAction('Home', 2, 4, true), { position: 0 });
  assert.deepEqual(pickerAction('End', 1, 4, true), { position: 3 });
  assert.deepEqual(pickerAction('End', -1, 0, true), { position: 0 });
  assert.equal(pickerAction('Home', 2, 4, false), null);
  assert.equal(pickerAction('End', 1, 4, false), null);
  assert.equal(pickerAction('Escape', 1, 4, true), null);
  assert.equal(pickerAction('Enter', 1, 4, false), 'select');
});

test('only unmodified printable keys start an intervention search', () => {
  const plain = { key: 'á', ctrlKey: false, metaKey: false, altKey: false };
  assert.equal(startsPickerSearch(plain), true);
  assert.equal(startsPickerSearch({ ...plain, key: ' ' }), false);
  assert.equal(startsPickerSearch({ ...plain, key: 'ArrowUp' }), false);
  assert.equal(startsPickerSearch({ ...plain, key: '' }), false);
  assert.equal(startsPickerSearch({ ...plain, ctrlKey: true }), false);
  assert.equal(startsPickerSearch({ ...plain, metaKey: true }), false);
  assert.equal(startsPickerSearch({ ...plain, altKey: true }), false);
  assert.equal(pickerInitialQuery(plain), 'á');
  assert.equal(pickerInitialQuery({ ...plain, key: 'ArrowDown' }), '');
  assert.equal(pickerInitialQuery({ ...plain, key: 'ArrowUp' }), '');
  assert.equal(pickerInitialQuery({ ...plain, ctrlKey: true }), undefined);
  assert.equal(pickerInitialQuery({ ...plain, key: 'Escape' }), undefined);
});

test('catalog search prioritizes exact names or the current value and retains wildcard order', () => {
  const options = ['ACEITE MOTOR', 'FILTRO ÓRGANO', 'FILTRO', 'FILTRO MOTOR', 'FILTRO ÓRGANO'];
  assert.deepEqual(componentPickerOptions(options, ' filtro ', 'FILTRO MOTOR'), [
    'FILTRO',
    'FILTRO MOTOR',
    'FILTRO ÓRGANO',
  ]);
  assert.deepEqual(componentPickerOptions(options, '', 'FILTRO ÓRGANO'), [
    'FILTRO ÓRGANO',
    'ACEITE MOTOR',
    'FILTRO',
    'FILTRO MOTOR',
  ]);
  assert.deepEqual(componentPickerOptions(options, 'organo filtro', ''), ['FILTRO ÓRGANO']);
  assert.deepEqual(componentPickerOptions(options, 'filtro*motor', ''), ['FILTRO MOTOR']);
  assert.deepEqual(componentPickerOptions(options, 'motor*filtro', ''), []);
});

import { expect, test } from '@playwright/test';
import { readViewParameter, writeViewParameter, type ViewValue } from '../src/queryFilters';

test('query state distinguishes empty selections from default filters and preserves repeated names', () => {
  const state = new URLSearchParams('query=M*&states=old&states=old-2');
  const defaults = ['Vencido', 'Próximo'];
  const write = (values: string[]) =>
    writeViewParameter(state, 'states', values, defaults, JSON.stringify(defaults));

  write([]);
  expect(state.toString()).toBe('query=M*&states=');
  expect(readViewParameter(state, 'states', defaults)).toEqual([]);
  write(['Motor, auxiliar', 'Otro']);
  expect(state.getAll('states')).toEqual(['Motor, auxiliar', 'Otro']);
  state.append('states', '');
  expect(readViewParameter(state, 'states', defaults)).toEqual(['Motor, auxiliar', 'Otro']);
  write(defaults);
  expect(state.toString()).toBe('query=M*');
  expect(readViewParameter(state, 'states', defaults)).toBe(defaults);
  writeViewParameter(state, 'family', [], [], '[]');
  expect(state.has('family')).toBe(false);
  writeViewParameter(state, 'states', [], ['Vencido'], '["Vencido"]');
  expect(state.getAll('states')).toEqual(['']);
});

test('query state retains valid zero and decimal offsets, and falls back for invalid URLs', () => {
  for (const [raw, expected] of [
    ['-1', 25],
    ['Infinity', 25],
    ['invalid', 25],
    ['', 0],
    ['0', 0],
    ['12.5', 12.5],
  ] as const) {
    const state = new URLSearchParams({ offset: raw });
    expect(readViewParameter(state, 'offset', 25), raw).toBe(expected);
  }
  const state = new URLSearchParams('offset=50&query=F*');
  writeViewParameter(state, 'offset', 0, 25, '25');
  expect(state.toString()).toBe('query=F*&offset=0');
  expect(readViewParameter(state, 'offset', 25)).toBe(0);
  writeViewParameter(state, 'offset', 25, 25, '25');
  expect(state.toString()).toBe('query=F*');
});

test('query state preserves literal selection values and removes empty or default entries', () => {
  const state = new URLSearchParams();
  const write = (value: ViewValue, initial: ViewValue) =>
    writeViewParameter(state, 'selection', value, initial, JSON.stringify(initial));

  expect(readViewParameter(state, 'selection', null)).toBeNull();
  write('0', null);
  expect(readViewParameter<string | null>(state, 'selection', null)).toBe('0');
  write(null, 'default');
  expect(state.has('selection')).toBe(false);
  write('', 'default');
  expect(state.has('selection')).toBe(false);
  write('default', 'default');
  expect(state.has('selection')).toBe(false);
});

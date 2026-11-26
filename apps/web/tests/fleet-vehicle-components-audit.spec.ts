import { expect, test } from '@playwright/test';
import {
  displayedVehicleComponents,
  filterVehicleComponents,
  summarizeVehicleSystems,
} from '../src/fleetVehicleComponents';

const items = [
  { component: 'Aceite caja', state: 'Vigente', system: 'CAJA', catalog_codes: ['Q1'] },
  { component: 'Aceite motor', state: 'Vencido', system: 'MOTOR', catalog_codes: ['Q2'] },
  { component: 'Bomba', state: 'Revisar', system: '', catalog_codes: [] },
  { component: 'Filtro', state: 'Proximo', system: 'MOTOR', catalog_codes: ['Q3'] },
  { component: 'Correa', state: 'Vencido', system: 'MOTOR', catalog_codes: [] },
] as const;
const source = items.map((item) => ({ ...item, catalog_codes: [...item.catalog_codes] }));

test('vehicle components share ordering and wildcard matching over code descriptions', () => {
  expect(filterVehicleComponents(source, '', [], []).map((item) => item.component)).toEqual([
    'Aceite motor',
    'Correa',
    'Filtro',
    'Bomba',
    'Aceite caja',
  ]);
  expect(
    filterVehicleComponents(source, 'REV*15W40', ['MOTOR'], ['Vencido'], { Q2: 'REV 15W40' }),
  ).toEqual([source[1]]);
  expect(filterVehicleComponents(source, '*q1', [], ['Vigente'])).toEqual([source[0]]);
  expect(filterVehicleComponents(source, 'MOTOR Q2', [], [])).toEqual([source[1]]);
  expect(filterVehicleComponents(source, '   ', ['Sin sistema'], [])).toEqual([source[2]]);
  expect(filterVehicleComponents(source, '  Bomba ', ['MOTOR'], [])).toEqual([]);
});

test('the original order gives unrecognized states precedence and resolves equal attention by name', () => {
  const unknown = {
    component: 'Zeta',
    state: 'Estado anterior',
    system: 'LEGACY',
    catalog_codes: [],
  };
  expect(filterVehicleComponents([unknown, source[1]], '', [], [])).toEqual([unknown, source[1]]);
  expect(filterVehicleComponents([source[1], unknown], '', [], [])).toEqual([unknown, source[1]]);

  const zeta = { ...source[1], system: 'ZETA' };
  const caja = { ...source[1], system: 'CAJA' };
  expect(summarizeVehicleSystems([zeta, caja]).map(({ name }) => name)).toEqual(['CAJA', 'ZETA']);
});

test('one vehicle inventory counts states by system and leaves attention as the default view', () => {
  const sorted = filterVehicleComponents(source, '', [], []);
  const groups = summarizeVehicleSystems(sorted);
  expect(
    groups.map(({ name, attentionCount, counts }) => ({ name, attentionCount, counts })),
  ).toEqual([
    {
      name: 'MOTOR',
      attentionCount: 3,
      counts: [
        { value: 'Vencido', count: 2 },
        { value: 'Proximo', count: 1 },
      ],
    },
    { name: 'Sin sistema', attentionCount: 1, counts: [{ value: 'Revisar', count: 1 }] },
    { name: 'CAJA', attentionCount: 0, counts: [{ value: 'Vigente', count: 1 }] },
  ]);
  expect(displayedVehicleComponents(sorted, '', false)).toEqual(sorted.slice(0, 4));
  expect(displayedVehicleComponents(sorted, 'CAJA', false)).toEqual([source[0]]);
  expect(displayedVehicleComponents(sorted, '', true)).toBe(sorted);
  expect(summarizeVehicleSystems([])).toEqual([]);
});

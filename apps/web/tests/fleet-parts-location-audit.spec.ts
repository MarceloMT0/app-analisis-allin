import { expect, test } from '@playwright/test';
import {
  partsContextLink,
  partsDetailLocation,
  partsIndexLocation,
  readPartsLocation,
} from '../src/fleetPartsLocation';
import { fleetOffset } from '../src/listControls';

const origin = 'https://allin.example.test';
const list = '/app/flota/estado-piezas';

test('piece links keep list search, multiple systems and publication when returning from detail', () => {
  const filtered =
    '?query=CAM*+ERP&system=Motor%2C+auxiliar&system=Chasis&offset=50&partsCalculation=p-1';
  const detail = partsDetailLocation(filtered, { component: 'Árbol', system: 'MOTOR' }, 50, '0001');
  expect(new URL(detail, origin).pathname).toBe(list + '/detalle');
  expect(readPartsLocation(detail, origin)).toEqual({
    selected: true,
    returnTo: detail,
    component: 'Árbol',
    system: 'MOTOR',
    query: 'CAM* ERP',
    systems: ['Motor, auxiliar', 'Chasis'],
    family: [],
    state: [],
    code: '0001',
    offset: 0,
    calculation: 'p-1',
    vehicle: null,
  });
  const fromDetail = new URL(
    detail + '&offset=25&family=F0&state=Revisar&pieceVehicle=001',
    origin,
  );
  const back = new URL(partsIndexLocation(fromDetail.search), origin);
  expect(back.pathname).toBe(list);
  expect([...back.searchParams]).toEqual(
    [...new URLSearchParams(filtered).entries()].sort(
      ([left], [right]) => Number(left === 'offset') - Number(right === 'offset'),
    ),
  );
  const recent = partsContextLink(fromDetail.pathname + fromDetail.search, '/app/datos/salidas', {
    view: 'componente',
    padron: '001',
  });
  expect([...new URL(recent, origin).searchParams]).toEqual([
    ['view', 'componente'],
    ['padron', '001'],
    ['partsReturn', fromDetail.pathname + fromDetail.search],
  ]);
});

test('piece detail resets only local filters and preserves the optional code contract', () => {
  const old = '?family=A&state=Revisar&pieceVehicle=001&code=099&query=M*&offset=25';
  const first = partsDetailLocation(old, { component: 'Pieza', system: '' }, 0);
  expect(new URL(first, origin).search).toBe(
    '?query=M*&entity_component=Pieza&entity_system=&listOffset=0',
  );
  expect(partsIndexLocation(new URL(first, origin).search)).toBe(list + '?query=M*');
  const empty = partsDetailLocation('', { component: 'Pieza', system: '' }, 0, '');
  expect(new URL(empty, origin).searchParams.get('code')).toBe('');
  expect(readPartsLocation(list, origin)).toMatchObject({ selected: false, query: '', code: '' });
  expect([null, '2.9', '0', '-1', 'bad', 'Infinity'].map(fleetOffset)).toEqual([0, 2, 0, 0, 0, 0]);
});

import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import {
  fleetVehicleOffset,
  selectedVehicleHistoryRecord,
  vehicleHistoryMode,
  vehicleHistoryOutputRequest,
  vehicleOutputDescription,
} from '../src/vehicleHistoryState';

test('vehicle history keeps published output filters exact and separate from work offsets', () => {
  assert.equal(
    vehicleHistoryMode(new URLSearchParams('busHistory=interventions')),
    'interventions',
  );
  assert.equal(vehicleHistoryMode(new URLSearchParams('busHistory=old')), 'outputs');
  assert.equal(vehicleHistoryMode(new URLSearchParams()), 'outputs');
  assert.equal(fleetVehicleOffset(null), 0);
  assert.equal(fleetVehicleOffset('-20'), 0);
  assert.equal(fleetVehicleOffset('1.9'), 1);
  assert.equal(fleetVehicleOffset('26'), 26);
  assert.equal(fleetVehicleOffset('Infinity'), 0);
  const request = new URLSearchParams(
    vehicleHistoryOutputRequest('publication', 'ERP*OT', 25, ['LÍNEA, A', '__none__']),
  );
  assert.deepEqual(
    [...request],
    [
      ['calculation_id', 'publication'],
      ['query', 'ERP*OT'],
      ['offset', '25'],
      ['limit', '25'],
      ['site', 'LÍNEA, A'],
      ['site', '__none__'],
    ],
  );
});

test('evidence requires an exact id from the active stable page', () => {
  const rows = [{ id: 1 }, { id: '10' }, { id: 'null' }];
  assert.equal(selectedVehicleHistoryRecord(rows, '1', true), rows[0]);
  assert.equal(selectedVehicleHistoryRecord(rows, '10', true), rows[1]);
  assert.equal(selectedVehicleHistoryRecord(rows, '10', false), null);
  assert.equal(selectedVehicleHistoryRecord(rows, '2', true), null);
  assert.equal(selectedVehicleHistoryRecord(rows, null, true), null);
  assert.equal(selectedVehicleHistoryRecord(undefined, '1', true), null);
});

test('an ERP output description preserves missing titles and pipe-delimited notes', () => {
  assert.deepEqual(vehicleOutputDescription(' PRODUCTO | MOTOR |  | ERP '), {
    title: 'PRODUCTO',
    detail: 'MOTOR · ERP',
  });
  assert.deepEqual(vehicleOutputDescription('PRODUCTO'), { title: 'PRODUCTO', detail: null });
  assert.deepEqual(vehicleOutputDescription(' | '), {
    title: 'Descripción no disponible',
    detail: '',
  });
});

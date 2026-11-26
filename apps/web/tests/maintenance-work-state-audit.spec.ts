import { expect, test } from '@playwright/test';
import {
  readWorkFilters,
  workConditionLabel,
  workRequest,
  workStatusLabel,
} from '../src/MaintenanceWorkState';

test('works preserve the exact component, dates, status and position in their read', () => {
  const filters = readWorkFilters(
    new URLSearchParams({
      workQuery: 'consulta nueva',
      workType: 'repair',
      workStatus: 'voided',
      workFrom: '2026-11-01',
      workTo: '2026-11-08',
      padron: 'QA-01',
      workComponent: 'FILTRO, LÍNEA A',
      workSystem: '',
      workOffset: '25',
      work: 'qa-work',
    }),
  );
  expect(filters.query).toBe('consulta nueva');
  expect(filters.selected).toBe('qa-work');
  expect([...new URLSearchParams(workRequest(filters, 'FILT* A'))]).toEqual([
    ['query', 'FILT* A'],
    ['padron', 'QA-01'],
    ['status', 'voided'],
    ['offset', '25'],
    ['limit', '25'],
    ['component', 'FILTRO, LÍNEA A'],
    ['system', ''],
    ['condition', 'repair'],
    ['date_from', '2026-11-01'],
    ['date_to', '2026-11-08'],
  ]);
});

test('unknown filters keep the existing work defaults and do not broaden the selected system', () => {
  const filters = readWorkFilters(
    new URLSearchParams(
      'workType=deprecated&workStatus=complete&workFrom=noviembre&workSystem=MOTOR&workOffset=-1',
    ),
  );
  expect(workRequest(filters, '')).toBe('query=&padron=&status=all&offset=0&limit=25');
  expect(workConditionLabel('new')).toBe('Reemplazo nuevo');
  expect(workConditionLabel('repair')).toBe('Reparación');
  expect(workStatusLabel(true)).toBe('Registrado');
  expect(workStatusLabel(false)).toBe('Anulado');
});

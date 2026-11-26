import { expect, test } from '@playwright/test';
import {
  emptyScheduleFilters,
  scheduleBusQuery,
  schedulePeriod,
  scheduleQuickPatch,
  scheduleStatesParameter,
  selectedScheduleFilter,
  type ScheduleFilters,
} from '../src/MaintenanceScheduleState';

const all: ScheduleFilters = {
  query: 'TEXTO NUEVO',
  family: [],
  states: [],
  exactState: '',
  nextMps: [],
  sort: 'priority',
  offset: 0,
  periodDays: null,
};

test('schedule serializes exact filters, scope and repeated values independently', () => {
  const filters = {
    ...all,
    family: ['VW', 'LÍNEA, A'],
    states: ['proximo', 'vencido'],
    nextMps: ['MP1', 'MP2'],
    sort: 'projected_date_asc',
    offset: 25,
    periodDays: 60,
  };
  expect([...new URLSearchParams(scheduleBusQuery(filters, 'qa-run', 'QA*'))]).toEqual([
    ['query', 'QA*'],
    ['sort', 'projected_date_asc'],
    ['offset', '25'],
    ['limit', '25'],
    ['period_days', '60'],
    ['calculation_id', 'qa-run'],
    ['family', 'VW'],
    ['family', 'LÍNEA, A'],
    ['states', 'proximo'],
    ['states', 'vencido'],
    ['next_mp', 'MP1'],
    ['next_mp', 'MP2'],
  ]);
  const exact = new URLSearchParams(
    scheduleBusQuery({ ...filters, exactState: 'Overdue MP3', periodDays: null }, null, ''),
  );
  expect(exact.get('state')).toBe('Overdue MP3');
  expect(exact.getAll('states')).toEqual([]);
  expect(exact.has('period_days')).toBe(false);
  expect(exact.has('calculation_id')).toBe(false);
});

test('schedule presets preserve default attention, explicit all and the period sort', () => {
  expect([0, 30, 60, 90, 91].map(schedulePeriod)).toEqual([null, 30, 60, 90, null]);
  expect(selectedScheduleFilter(all)).toBe('all');
  expect(selectedScheduleFilter({ ...all, periodDays: 60 })).toBe('60');
  expect(selectedScheduleFilter({ ...all, states: ['proximo', 'revisar', 'vencido'] })).toBe(
    'attention',
  );
  expect(selectedScheduleFilter({ ...all, states: ['proximo'] })).toBe('');
  expect(selectedScheduleFilter({ ...all, states: ['proximo', 'revisar', 'vigente'] })).toBe('');
  expect(
    selectedScheduleFilter({
      ...all,
      periodDays: 30,
      states: ['proximo', 'revisar', 'vencido'],
    }),
  ).toBe('');
  expect(selectedScheduleFilter({ ...all, exactState: 'Overdue MP2' })).toBe('');
  expect(scheduleStatesParameter([], false)).toBe('');
  expect(scheduleStatesParameter([], true)).toBeNull();
  expect(scheduleStatesParameter(['proximo'], false)).toEqual(['proximo']);
  expect(scheduleStatesParameter(['vencido', 'proximo', 'revisar'], false)).toBeNull();
  expect(scheduleQuickPatch('attention', true)).toEqual({
    state: null,
    states: ['vencido', 'proximo', 'revisar'],
    schedulePeriod: null,
    sort: null,
  });
  expect(scheduleQuickPatch('30', false)).toEqual({
    state: null,
    states: '',
    schedulePeriod: '30',
    sort: 'projected_date_asc',
  });
  expect(emptyScheduleFilters(false)).toEqual({
    state: null,
    states: '',
    schedulePeriod: null,
    sort: null,
    query: null,
    family: null,
    nextMps: null,
  });
});

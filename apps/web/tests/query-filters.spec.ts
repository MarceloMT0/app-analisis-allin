import { expect, test } from '@playwright/test';
import { applyViewQuery } from '../src/queryFilters';

test('view query patches keep exact blanks and repeated selections while clearing dependent state', () => {
  const params = new URLSearchParams(
    'offset=25&origin=list&family=OLD&family=OTHER&system=MOTOR&vehicle=805&unit=UN',
  );
  applyViewQuery(params, { family: ['LÍNEA, A', 'B'], system: '', vehicle: null, offset: '0' }, [
    'offset',
  ]);
  expect([...params]).toEqual([
    ['origin', 'list'],
    ['system', ''],
    ['unit', 'UN'],
    ['family', 'LÍNEA, A'],
    ['family', 'B'],
    ['offset', '0'],
  ]);
  applyViewQuery(params, { family: [] });
  expect(params.has('family')).toBe(false);
  expect(params.has('system')).toBe(true);
});

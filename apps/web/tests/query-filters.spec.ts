import { expect, test } from '@playwright/test';
import { applyViewQuery, queryParams, sameReadScope } from '../src/queryFilters';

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

test('previous rows are retained only when paging within the same read scope', () => {
  const first = 'family=A&publication=current&family=B&site=&offset=0&limit=25';
  const second = 'limit=50&family=B&publication=current&family=A&site=&offset=25';
  expect(sameReadScope(first, second)).toBe(true);
  expect(sameReadScope(first, second.replace('current', 'earlier'))).toBe(false);
  expect(sameReadScope(first, second.replace('&family=A', ''))).toBe(false);
  expect(sameReadScope(first, second.replace('&site=', ''))).toBe(false);
  expect(sameReadScope(undefined, second)).toBe(false);
});

test('API filters preserve full text and keep each repeated value intact', () => {
  expect([
    ...queryParams({ query: 'MOTOR DIÉSEL', family: ['LÍNEA, A', '', 'B'], unused: '' }),
  ]).toEqual([
    ['query', 'MOTOR DIÉSEL'],
    ['family', 'LÍNEA, A'],
    ['family', 'B'],
  ]);
});

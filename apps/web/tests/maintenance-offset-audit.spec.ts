import { expect, test } from '@playwright/test';
import { maintenancePageOffset } from '../src/MaintenancePageOffset';

test('maintenance pages share the original query offset coercion', () => {
  const cases: [string | null, number][] = [
    [null, 0],
    ['', 0],
    ['  ', 0],
    [' 25 ', 25],
    ['0025', 25],
    ['2.5e1', 25],
    ['0x19', 25],
    ['25.5', 0],
    ['-25', 0],
    ['NaN', 0],
    ['Infinity', 0],
    ['9007199254740991', Number.MAX_SAFE_INTEGER],
    ['9007199254740992', 0],
  ];
  for (const [input, expected] of cases) expect(maintenancePageOffset(input)).toBe(expected);
});

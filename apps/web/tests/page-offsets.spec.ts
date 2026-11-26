import { expect, test } from '@playwright/test';
import { fleetOffset } from '../src/listControls';
import { maintenancePageOffset } from '../src/MaintenancePageOffset';
import { nonnegativePageOffset } from '../src/pageOffset';

test('movement and maintenance offsets accept safe integers, while fleet offsets floor decimals', () => {
  for (const [value, integer, fleet] of [
    [null, 0, 0],
    ['', 0, 0],
    ['-4', 0, 0],
    ['25', 25, 25],
    ['13.8', 0, 13],
    ['9007199254740992', 0, 9007199254740992],
    ['2.5e1', 25, 25],
    ['Infinity', 0, 0],
    ['inválido', 0, 0],
  ] as const) {
    expect(nonnegativePageOffset(value)).toBe(integer);
    expect(maintenancePageOffset(value)).toBe(integer);
    expect(fleetOffset(value)).toBe(fleet);
  }
});

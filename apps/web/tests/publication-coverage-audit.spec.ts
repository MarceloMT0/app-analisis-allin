import { expect, test } from '@playwright/test';
import { publicationCoverageCalculation } from '../src/publicationCoverage';

const resolve = (path: string, latest: string | null) =>
  publicationCoverageCalculation(new URL(path, 'http://127.0.0.1'), latest);

test('coverage uses pinned calculations by priority and limits reader-specific keys to their paths', () => {
  expect(resolve('/app?vehicleCalculation=veh&stockCalculation=stock', 'latest')).toBe('stock');
  expect(resolve('/app?analysisCalculation=&mileageCalculation=km', 'latest')).toBe('km');
  expect(resolve('/app/datos/salidas/repeticiones?repeatedCalculation=repeat', 'latest')).toBe(
    'repeat',
  );
  expect(resolve('/app/datos/salidas?view=movimientos&outputsCalculation=outputs', 'latest')).toBe(
    'outputs',
  );
  for (const path of [
    '/app/datos/salidas?view=resumen&outputsCalculation=ignored',
    '/app/datos/salidas?view=componente&outputsCalculation=ignored',
    '/app/flota/vehiculos?repeatedCalculation=ignored&outputsCalculation=ignored',
  ]) {
    expect(resolve(path, 'latest')).toBe('latest');
    expect(resolve(path, null)).toBeNull();
  }
});

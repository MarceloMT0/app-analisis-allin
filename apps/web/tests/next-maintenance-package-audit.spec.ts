import { expect, test, type Page } from './officeFixture';

declare global {
  interface Window {
    nextMpSorts: number;
  }
}

const firstRow = 94321;
const vehicle = {
  padron: 'QA-001',
  plate: 'TEST-001',
  family: 'FAMILIA QA',
  operational_status: 'OPERATIVO',
  preventive_state: 'Proximo MP2',
  next_maintenance_type: 'MP2',
  remaining_km: 1200,
};
const panel = {
  items: [vehicle],
  total: 1,
  fleet_total: 1,
  alert_total: 0,
  families: ['FAMILIA QA'],
  states: ['Proximo MP2'],
  state_options: [{ value: 'proximo', label: 'Próximo' }],
  next_mps: ['MP2'],
  sort_options: [{ value: 'priority', label: 'Prioridad' }],
  attention_total: 0,
  offset: 0,
  limit: 25,
  batch_key: 'QA',
  calculated_at: '2026-09-03T15:00:00Z',
  calculation_id: 'qa-run',
  pending_jobs: 0,
  running_jobs: 0,
  latest_job_status: null,
};

function parts() {
  return [null, 120, 120, 0].map((percent, index) => ({
    source_row: firstRow + index,
    master_source_rows: [],
    kind: 'change',
    code: `QA-${index}.N`,
    description: `Referencia ${index}`,
    component: `Componente ${index}`,
    system: 'Motor',
    activity: 'Cambio QA',
    activity_types: ['CAMBIO'],
    quantity: index === 3 ? 0 : 1,
    unit: 'UN',
    warnings: [],
    progress:
      percent == null
        ? null
        : {
            frequency_km: 10000,
            distance_km: percent * 100,
            percent,
            bar_percent: Math.min(percent, 100),
            remaining_km: 10000 - percent * 100,
            over_plan: percent > 100,
            distance_label: '',
            reason: '',
            evidence: null,
          },
  }));
}

async function servePackage(page: Page) {
  const changes = parts();
  await page.route('**/preventivos/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/publicaciones/estado'))
      return route.fulfill({
        json: {
          batch_key: panel.batch_key,
          active: false,
          revisions: {},
          publications: { preventive_status: { calculation_id: 'qa-run', status: 'updated' } },
        },
      });
    if (path === '/preventivos/panel') return route.fulfill({ json: panel });
    if (path.endsWith('/repuestos-compatibles'))
      return route.fulfill({ json: { items: [], calculation_id: 'qa-run', status: 'ready' } });
    if (path === '/preventivos/padrones/QA-001')
      return route.fulfill({
        json: {
          vehicle,
          current_odometer_km: 13800,
          last_odometer_date: '2026-09-02',
          maintenance_history: [],
          next_maintenance_package: {
            status: 'ready',
            family: vehicle.family,
            maintenance_type: 'MP2',
            changes,
            pending: [],
            tasks: [{ ...changes[0], source_row: 21, activity: 'Inspección QA', kind: 'task' }],
            calculation_id: panel.calculation_id,
          },
        },
      });
    return route.fulfill({ json: [] });
  });
  await page.route('**/ficha/padrones/**/ultimas-salidas?*', (route) =>
    route.fulfill({ json: { items: [], calculation_id: panel.calculation_id } }),
  );
}

test('next MP keeps the published order and reuses sorting across tabs and detail', async ({
  page,
}) => {
  await servePackage(page);
  await page.addInitScript((sourceRow) => {
    window.nextMpSorts = 0;
    const sort = Array.prototype.sort;
    Array.prototype.sort = function (compare) {
      if (this.some((item) => item?.source_row === sourceRow)) window.nextMpSorts++;
      return sort.call(this, compare);
    };
  }, firstRow);
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001');
  const repuestos = page.getByRole('tab', { name: /Repuestos/ });
  const trabajos = page.getByRole('tab', { name: /Inspecciones y otros trabajos/ });
  const table = page.getByRole('region', { name: 'Repuestos del próximo MP' });
  await expect(table.locator('.part-name')).toHaveText([
    'Componente 1',
    'Componente 2',
    'Componente 3',
    'Componente 0',
  ]);
  await expect(table.getByRole('row', { name: /Componente 3/ })).toContainText('0 UN');
  const sorted = await page.evaluate(() => window.nextMpSorts);
  expect(sorted).toBeGreaterThan(0);
  await repuestos.focus();
  await page.keyboard.press('End');
  await expect(trabajos).toBeFocused();
  await expect(page.getByText('Inspección QA', { exact: true })).toBeVisible();
  await page.keyboard.press('Home');
  await expect(repuestos).toBeFocused();
  await table.getByRole('button', { name: 'Componente 1', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Componente 1', exact: true })).toBeVisible();
  expect(await page.evaluate(() => window.nextMpSorts)).toBe(sorted);
});

import { expect, test, type Page } from './officeFixture';

async function fixture(page: Page) {
  const writes: string[] = [];
  await page.route('**/preventivos/panel?**', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        fleet_total: 0,
        alert_total: 0,
        offset: 0,
        limit: 25,
        families: [],
        states: [],
        state_options: [],
        next_mps: [],
        sort_options: [],
        batch_key: 'QA',
        calculated_at: null,
        calculation_id: null,
        pending_jobs: 0,
        running_jobs: 0,
        latest_job_status: null,
      },
    }),
  );
  await page.route('**/analisis/general?**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().url());
      return route.fulfill({ status: 405 });
    }
    return route.fulfill({
      json: {
        rules_version: 'analysis-general-v1',
        kpis: {
          outputs: 125,
          quantity: 180,
          estimated_cost: 15000,
          priced_outputs: 120,
          unpriced_outputs: 5,
          affected_vehicles: 24,
          affected_families: 3,
          affected_systems: 5,
          affected_components: 18,
          erp_codes: 31,
          latest_movement_date: '2026-09-02',
        },
        evolution: [
          { month: '2026-07', outputs: 30, quantity: 40, estimated_cost: 4000 },
          { month: '2026-08', outputs: 45, quantity: 60, estimated_cost: 5000 },
          { month: '2026-09', outputs: 50, quantity: 80, estimated_cost: 6000 },
        ],
        ranking: [
          {
            label: 'ACEITE MOTOR',
            outputs: 40,
            quantity: 50,
            estimated_cost: 5000,
            affected_vehicles: 12,
            latest_movement_date: '2026-09-02',
          },
          {
            label: 'FILTRO AIRE',
            outputs: 25,
            quantity: 30,
            estimated_cost: 3000,
            affected_vehicles: 8,
            latest_movement_date: '2026-08-30',
          },
        ],
        ranking_dimension: 'component',
        ranking_metric: 'outputs',
        ranking_dimensions: [
          { value: 'component', label: 'Componentes' },
          { value: 'system', label: 'Sistemas' },
          { value: 'family', label: 'Familias' },
          { value: 'padron', label: 'Padrones' },
        ],
        ranking_metrics: [
          { value: 'outputs', label: 'Número de salidas' },
          { value: 'quantity', label: 'Cantidad entregada' },
          { value: 'cost', label: 'Costo estimado' },
        ],
        options: {
          families: ['FAMILIA QA'],
          systems: ['MOTOR'],
          components: ['ACEITE MOTOR', 'FILTRO AIRE'],
          padrones: Array.from(
            { length: 12 },
            (_, index) => `QA-${String(index + 1).padStart(3, '0')}`,
          ),
          min_date: '2026-07-01',
          max_date: '2026-09-02',
        },
        batch_key: 'QA',
        calculation_id: '00000000-0000-0000-0000-000000000001',
        calculated_at: '2026-09-03T15:00:00Z',
      },
    });
  });
  await page.route('**/analisis/componentes?**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().url());
      return route.fulfill({ status: 405 });
    }
    const selected = new URL(route.request().url()).searchParams.has('component');
    return route.fulfill({
      json: {
        rules_version: 'analysis-component-v1',
        selection_required: !selected,
        component: selected ? 'ACEITE MOTOR' : '',
        system: selected ? 'MOTOR' : '',
        kpis: {
          outputs: selected ? 14 : 0,
          estimated_cost: selected ? 4200 : null,
          priced_outputs: selected ? 13 : 0,
          unpriced_outputs: selected ? 1 : 0,
          affected_vehicles: selected ? 6 : 0,
          affected_families: selected ? 2 : 0,
          erp_codes: selected ? 3 : 0,
          latest_movement_date: selected ? '2026-09-02' : null,
        },
        quantities_by_unit: selected ? [{ unit: 'GLN', quantity: 70, outputs: 14 }] : [],
        evolution: selected
          ? [
              { month: '2026-08', outputs: 5, quantity: 25, estimated_cost: 1500 },
              { month: '2026-09', outputs: 9, quantity: 45, estimated_cost: 2700 },
            ]
          : [],
        ranking: selected
          ? [
              {
                label: '500',
                outputs: 5,
                quantity: 25,
                estimated_cost: 1500,
                affected_vehicles: 1,
                latest_movement_date: '2026-09-02',
              },
            ]
          : [],
        ranking_dimension: 'padron',
        ranking_metric: 'outputs',
        ranking_dimensions: [
          { value: 'padron', label: 'Padrones' },
          { value: 'family', label: 'Familias' },
          { value: 'code', label: 'Códigos ERP' },
        ],
        ranking_metrics: [
          { value: 'outputs', label: 'Número de salidas' },
          { value: 'cost', label: 'Costo estimado' },
        ],
        recent_movements: selected
          ? [
              {
                id: 1,
                movement_date: '2026-09-02',
                work_order: 'OT-100',
                padron: '500',
                family: 'FAMILIA QA',
                code: '2801.0003.N',
                description: 'ACEITE ERP QA',
                quantity: 5,
                unit: 'GLN',
                condition: 'NUEVO',
                estimated_cost: 300,
                odometer_km: 125000,
              },
            ]
          : [],
        recent_total: selected ? 14 : 0,
        component_options: [
          { component: 'ACEITE MOTOR', system: 'MOTOR' },
          { component: 'FILTRO AIRE', system: 'ADMISIÓN' },
        ],
        families: selected ? ['FAMILIA QA'] : ['FAMILIA QA', 'OTRA FAMILIA'],
        padrones: selected ? ['500', '501'] : ['500', '501'],
        conditions: [
          { value: 'NUEVO', label: 'Nuevo' },
          { value: 'REPARADO', label: 'Reparado' },
          { value: 'NO RESUELTA', label: 'No resuelta' },
        ],
        units: selected ? ['GLN'] : ['GLN', 'UN'],
        min_date: '2026-01-01',
        max_date: '2026-09-02',
        batch_key: 'QA',
        calculation_id: '00000000-0000-0000-0000-000000000001',
        calculated_at: '2026-09-03T15:00:00Z',
      },
    });
  });
  return writes;
}

test('Análisis por componente explica consumo, concentración y salidas recientes', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/datos/salidas?view=componente');

  await expect(page.getByText('Elige un componente para comenzar')).toBeVisible();
  await page.getByLabel('Componente controlado').selectOption({ label: 'ACEITE MOTOR · MOTOR' });

  await expect(page.getByRole('heading', { name: 'ACEITE MOTOR' })).toBeVisible();
  await expect(page.getByText('14', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('70 GLN', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Salidas en el tiempo' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Dónde se concentra' })).toBeVisible();
  await expect(page.getByText('ACEITE ERP QA')).toBeVisible();
  expect(writes).toEqual([]);
});

test('Análisis por componente se adapta a móvil', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/datos/salidas?view=componente');
  await page.getByLabel('Componente controlado').selectOption({ label: 'ACEITE MOTOR · MOTOR' });
  await expect(page.getByRole('heading', { name: 'ACEITE MOTOR' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('component changes and filter resets publish one complete URL update per action', async ({
  page,
}) => {
  await fixture(page);
  const base = '/app/datos/salidas?view=componente';
  await page.goto(
    `${base}&component=ACEITE%20MOTOR&system=MOTOR&offset=25&dateFrom=2026-02-01&dateTo=2026-09-02&family=FAMILIA%20QA&padron=500&condition=NUEVO&unit=GLN&site=CENTRAL&rankingMetric=cost`,
  );
  const components = page.getByLabel('Componente controlado');
  await expect(components).toHaveValue('ACEITE MOTOR\u001fMOTOR');
  const locationWrites: string[] = [];
  await page.exposeFunction('recordComponentLocation', (location: string) => {
    locationWrites.push(location);
  });
  await page.evaluate(() => {
    const replace = history.replaceState.bind(history);
    history.replaceState = (state, title, url) => {
      if (url) {
        const instrumented = window as typeof window & {
          recordComponentLocation: (location: string) => void;
        };
        instrumented.recordComponentLocation(String(url));
      }
      replace(state, title, url);
    };
  });
  await components.selectOption({ label: 'FILTRO AIRE · ADMISIÓN' });
  await expect(page.getByRole('heading', { name: 'FILTRO AIRE', exact: true })).toBeVisible();
  await expect.poll(() => locationWrites.length).toBe(1);
  const selected = new URL(page.url()).searchParams;
  expect(selected.get('component')).toBe('FILTRO AIRE');
  expect(selected.get('system')).toBe('ADMISIÓN');
  expect(selected.get('site')).toBe('CENTRAL');
  expect(selected.get('rankingMetric')).toBe('cost');
  for (const key of ['offset', 'dateFrom', 'dateTo', 'family', 'padron', 'condition', 'unit']) {
    expect(selected.has(key)).toBe(false);
  }

  await page.getByRole('button', { name: /^Limpiar/ }).click();
  await expect.poll(() => locationWrites.length).toBe(2);
  const cleared = new URL(page.url()).searchParams;
  expect(cleared.get('component')).toBe('FILTRO AIRE');
  expect(cleared.get('system')).toBe('ADMISIÓN');
  expect(cleared.get('rankingMetric')).toBe('cost');
  expect(cleared.has('site')).toBe(false);

  const from = page.getByLabel('Desde', { exact: true });
  const to = page.getByLabel('Hasta', { exact: true });
  await expect(from).toHaveAttribute('min', '2026-01-01');
  await expect(to).toHaveAttribute('max', '2026-09-02');
  await from.fill('2026-03-01');
  await to.fill('2026-07-31');
  await expect(from).toHaveAttribute('max', '2026-07-31');
  await expect(to).toHaveAttribute('min', '2026-03-01');
  await page.getByRole('combobox', { name: 'Agrupar', exact: true }).selectOption('family');
  await page.getByRole('combobox', { name: 'Medir por', exact: true }).selectOption('outputs');
  const ranking = new URL(page.url()).searchParams;
  expect(ranking.get('rankingDimension')).toBe('family');
  expect(ranking.has('rankingMetric')).toBe(false);
  expect(ranking.get('dateFrom')).toBe('2026-03-01');
  expect(ranking.get('dateTo')).toBe('2026-07-31');
});

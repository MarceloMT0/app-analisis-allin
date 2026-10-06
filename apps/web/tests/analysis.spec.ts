import { openView } from './navigationHelpers';
import { expect, test, type Page } from '@playwright/test';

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

test('Análisis general presenta filtros, indicadores y rankings sin escribir', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Análisis', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'Resumen de salidas', level: 1 })).toBeVisible();
  await expect(page.getByText('Salidas clasificadas', { exact: true })).toBeVisible();
  await expect(page.getByText('125', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Salidas por mes' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Barras' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.getByRole('button', { name: 'Línea' }).click();
  await expect(page.getByRole('button', { name: 'Línea' })).toHaveAttribute('aria-pressed', 'true');
  await expect(
    page.getByRole('img', { name: 'Número de salidas clasificadas por mes' }),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Dónde se concentran' })).toBeVisible();
  await expect(page.getByRole('list').getByText('ACEITE MOTOR')).toBeVisible();

  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'FAMILIA QA', exact: true }).check();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Componente', exact: true }).click();
  await page.getByRole('checkbox', { name: 'ACEITE MOTOR', exact: true }).check();
  const requested = page.waitForRequest((request) => {
    const params = new URL(request.url()).searchParams;
    return request.url().includes('/analisis/general?') && params.getAll('component').length === 2;
  });
  await page.getByRole('checkbox', { name: 'FILTRO AIRE', exact: true }).check();
  const params = new URL((await requested).url()).searchParams;
  expect(params.getAll('component')).toEqual(['ACEITE MOTOR', 'FILTRO AIRE']);
  expect(params.getAll('family')).toEqual(['FAMILIA QA']);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Limpiar/ }).click();
  await expect(page.getByRole('button', { name: 'Componente', exact: true })).toContainText(
    'Todos',
  );
  await expect.poll(() => page.url()).not.toContain('error');
  await expect(page.locator('.analysis-view')).toBeVisible();
  await page.getByLabel('Desde', { exact: true }).fill('2026-08-01');
  await page.getByLabel('Hasta', { exact: true }).fill('2026-09-02');
  await page.getByRole('button', { name: /^Quitar Desde:/ }).click();
  await expect(page.getByLabel('Desde', { exact: true })).toHaveValue('');
  await expect(page.getByLabel('Hasta', { exact: true })).toHaveValue('2026-09-02');
  await expect(page.getByRole('button', { name: /^Quitar Hasta:/ })).toBeVisible();
  expect(writes).toEqual([]);
});

test('Análisis general se adapta a móvil', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('link', { name: 'Análisis', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Resumen de salidas', level: 1 })).toBeVisible();
  await expect(page.locator('.analysis-view')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('busca opciones sin perder los padrones ya seleccionados', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('link', { name: 'Análisis', exact: true }).click();
  await page.getByRole('button', { name: 'Filtros', exact: true }).click();
  await page.getByRole('button', { name: 'Padrón', exact: true }).click();
  const group = page.getByRole('group', { name: 'Opciones de Padrón' });
  await group.getByRole('checkbox', { name: 'QA-001', exact: true }).check();
  await group.getByRole('searchbox', { name: 'Buscar opciones de Padrón' }).fill('012');
  await expect(group.getByRole('checkbox')).toHaveCount(1);
  const requested = page.waitForRequest(
    (request) =>
      request.url().includes('/analisis/general?') &&
      new URL(request.url()).searchParams.getAll('padron').length === 2,
  );
  await group.getByRole('checkbox', { name: 'QA-012', exact: true }).check();
  expect(new URL((await requested).url()).searchParams.getAll('padron')).toEqual([
    'QA-001',
    'QA-012',
  ]);
  await group.getByRole('searchbox').fill('sin coincidencia');
  await expect(group.getByText('Sin coincidencias')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Padrón', exact: true }).click();
  await expect(group.getByRole('checkbox')).toHaveCount(12);
  await expect(group.locator('input:checked')).toHaveCount(2);
  const menu = await group.boundingBox();
  expect(menu!.x + menu!.width).toBeLessThanOrEqual(390);
});

test('Análisis por componente explica consumo, concentración y salidas recientes', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Análisis', exact: true }).click();
  await openView(page, 'Salidas por componente');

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
  await page.goto('/');
  await page.getByRole('link', { name: 'Análisis', exact: true }).click();
  await openView(page, 'Salidas por componente');
  await page.getByLabel('Componente controlado').selectOption({ label: 'ACEITE MOTOR · MOTOR' });
  await expect(page.getByRole('heading', { name: 'ACEITE MOTOR' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

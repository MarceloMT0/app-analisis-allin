import { expect, test } from './officeFixture';

test('ranking, lazy monthly history, ERP evidence and mobile layout', async ({ page }) => {
  let historyCalls = 0;
  let evidenceCalls = 0;
  const optionReads: URL[] = [];
  const reference = { value: 50, sample_count: 12, minimum_samples: 10 };
  const row = {
    padron: '101',
    family: 'FAMILIA A',
    unit: 'GLN',
    quantity: 7,
    distance_km: 700,
    rate_per_15000_km: 150,
    issues: [],
    status: 'comparable',
    rank: 1,
    family_rate: reference,
    fleet_rate: reference,
    family_quantity: reference,
    fleet_quantity: reference,
    family_difference_percent: 200,
    fleet_difference_percent: 200,
  };
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: {
          preventive_status: { calculation_id: 'qa', status: 'updated' },
          component_compatibility: { calculation_id: 'qa', status: 'updated' },
        },
        revisions: {},
        active: false,
        import: null,
      },
    }),
  );
  await page.route('**/ficha/consumo-liquidos/**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/opciones')) {
      optionReads.push(url);
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          available: true,
          coverage_start: '2025-01-01',
          coverage_end: '2026-10-28',
          families: ['FAMILIA A'],
          liquids: [
            { id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN', 'LTR'] },
          ],
        },
      });
    }
    expect(url.searchParams.get('calculation_id')).toBe('qa');
    if (url.pathname.endsWith('/ranking'))
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          date_from: '2026-10-22',
          date_to: '2026-10-28',
          items: [row],
          total: 1,
          comparable_count: 1,
          review_count: 0,
          offset: 0,
          limit: 25,
        },
      });
    if (url.pathname.endsWith('/salidas')) {
      evidenceCalls++;
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          items: [
            {
              day: '2026-10-28',
              source_row: 2,
              code: 'ERP-1',
              description: 'ACEITE MOTOR ERP 15W40',
              work_order: 'OT-1',
              quantity: 7,
              unit: 'GLN',
              issue: '',
            },
          ],
          total: 1,
          offset: 0,
          limit: 25,
        },
      });
    }
    historyCalls++;
    const count = Number(url.searchParams.get('months'));
    return route.fulfill({
      json: {
        calculation_id: 'qa',
        padron: '101',
        items: Array.from({ length: count }, (_, i) => ({
          date_from: `2026-${String(11 - count + i).padStart(2, '0')}-01`,
          date_to: '2026-10-28',
          partial: i === count - 1,
          consumption: row,
        })),
      },
    });
  });
  await page.goto('/app/ficha/consumo-liquidos');
  const workspace = page.locator('.fleet-liquids');
  await expect(workspace.getByLabel('Unidad', { exact: true })).toHaveCount(0);
  await expect(workspace.getByLabel('Periodo')).toHaveCount(0);
  await expect(workspace.getByText('en los últimos 15.000 km', { exact: true })).toBeVisible();
  await expect(workspace.getByLabel('Hasta')).toHaveValue('2026-10-28');
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 101', exact: true }),
  ).toBeVisible();
  expect(historyCalls).toBe(0);
  expect(optionReads.filter((url) => url.searchParams.has('calculation_id'))).toHaveLength(0);
  expect(evidenceCalls).toBe(0);
  await workspace
    .getByRole('button', { name: 'Abrir consumo del padrón 101', exact: true })
    .click();
  const dialog = page.getByRole('dialog');
  await expect(
    dialog.getByRole('img', { name: 'Evolución mensual del padrón, su familia y la flota' }),
  ).toBeVisible();
  expect(historyCalls).toBeGreaterThan(0);
  expect(evidenceCalls).toBe(0);
  await dialog.getByLabel('Histórico', { exact: true }).selectOption('3');
  await expect(dialog.locator('tbody tr')).toHaveCount(3);
  await dialog.getByRole('button', { name: 'Salidas de los últimos 15.000 km' }).click();
  await expect(dialog.getByText('ACEITE MOTOR ERP 15W40')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 101', exact: true }),
  ).toBeFocused();
  await page.setViewportSize({ width: 390, height: 844 });
  await workspace.getByRole('button', { name: /^Filtros/ }).click();
  await expect(workspace.getByLabel('Líquido')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('unprepared publication remains pending and explicit refresh can prepare the same version', async ({
  page,
}) => {
  let available = false;
  let optionsCalls = 0;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        active: false,
        revisions: {},
        import: null,
        publications: { preventive_status: { calculation_id: 'old', status: 'updated' } },
      },
    }),
  );
  await page.route('**/ficha/consumo-liquidos/opciones**', (route) => {
    optionsCalls++;
    return route.fulfill({
      json: {
        calculation_id: 'old',
        available,
        liquids: available
          ? [{ id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN'] }]
          : [],
        families: [],
        coverage_start: available ? '2026-01-01' : null,
        coverage_end: available ? '2026-10-28' : null,
      },
    });
  });
  await page.route('**/ficha/consumo-liquidos/ranking?**', (route) =>
    route.fulfill({
      json: {
        calculation_id: 'old',
        date_from: '2026-01-01',
        date_to: '2026-10-28',
        items: [],
        total: 0,
        comparable_count: 0,
        review_count: 0,
        offset: 0,
        limit: 25,
      },
    }),
  );
  await page.goto('/app/ficha/consumo-liquidos');
  await expect(page.getByText('Pendiente de cálculo', { exact: true })).toBeVisible();
  await expect(page.getByRole('table')).toHaveCount(0);
  await expect(page).toHaveURL(/liquidCalculation=old/);
  const initialCalls = optionsCalls; // StrictMode can cancel an initial development probe.
  available = true;
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(
    page.getByText('Sin buses comparables para estos filtros', { exact: true }),
  ).toBeVisible();
  await expect(page.getByText('Pendiente de cálculo', { exact: true })).toHaveCount(0);
  expect(optionsCalls - initialCalls).toBe(1);
});

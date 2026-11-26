import { expect, test } from './officeFixture';

const current = '00000000-0000-0000-0000-000000000001';
const old = '00000000-0000-0000-0000-000000000002';

test('alert freshness uses the selected alert publication rather than the latest preventive calculation', async ({
  page,
}) => {
  const reads: string[] = [];
  await page.route('**/preventivos/publicaciones/cobertura*', (route) => {
    reads.push(new URL(route.request().url()).searchParams.get('calculation_id') || '');
    return route.fulfill({
      json: {
        calculation_id: old,
        batch_key: 'QA',
        salidas_through: '2026-09-01',
        kilometraje_through: '2026-09-02',
      },
    });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=' + old);
  await page.getByRole('button', { name: 'Actualización de Salidas y Kilometraje' }).hover();
  await expect(page.getByRole('tooltip')).toContainText('1 set. 2026');
  expect(reads).toEqual([old]);
});
test.beforeEach(async ({ page }) => {
  await page.route('**/ficha/componentes?*', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        offset: 0,
        limit: 25,
        systems: [],
        batch_key: 'QA',
        calculated_at: null,
        calculation_id:
          new URL(route.request().url()).searchParams.get('calculation_id') || current,
        code_search_available: true,
      },
    }),
  );
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        active: false,
        revisions: {},
        import: null,
        publications: {
          preventive_status: { status: 'updated', calculation_id: current },
          component_compatibility: { status: 'updated', calculation_id: 'qa' },
          operational_alerts: { status: 'updated', calculation_id: 'qa' },
        },
      },
    }),
  );
});

test('freshness icon fetches only on interaction and shows source dates on hover and keyboard', async ({
  page,
}) => {
  const calls: string[] = [];
  await page.route('**/preventivos/publicaciones/cobertura*', (route) => {
    calls.push(route.request().url());
    return route.fulfill({
      json: {
        calculation_id: current,
        batch_key: 'QA',
        salidas_through: '2026-11-04',
        kilometraje_through: '2026-11-03',
      },
    });
  });
  await page.goto('/app/flota/estado-piezas?partsCalculation=' + current);
  const icon = page.getByRole('button', {
    name: 'Actualización de Salidas y Kilometraje',
    exact: true,
  });
  await expect(icon).toBeVisible();
  await expect(page.getByText('Entorno local', { exact: true })).toHaveCount(0);
  expect(calls).toEqual([]);
  await icon.hover();
  const tip = page.getByRole('tooltip');
  await expect(tip).toContainText('4 nov. 2026');
  await expect(tip).toContainText('3 nov. 2026');
  await expect(icon).toHaveAttribute('aria-describedby', (await tip.getAttribute('id')) || '');
  await page.mouse.move(0, 0);
  await expect(tip).toHaveCount(0);
  await icon.focus();
  await expect(tip).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(tip).toHaveCount(0);
  expect(calls).toHaveLength(1);
});

test('freshness respects pinned publication, missing dates and mobile tap with error recovery', async ({
  page,
}) => {
  let fail = true;
  await page.route('**/preventivos/publicaciones/cobertura*', (route) => {
    expect(new URL(route.request().url()).searchParams.get('calculation_id')).toBe(old);
    return fail
      ? route.fulfill({ status: 503, json: { detail: 'No disponible' } })
      : route.fulfill({
          json: {
            calculation_id: old,
            batch_key: 'QA',
            salidas_through: '2026-10-20',
            kilometraje_through: null,
          },
        });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/flota/estado-piezas?partsCalculation=' + old);
  const icon = page.getByRole('button', {
    name: 'Actualización de Salidas y Kilometraje',
    exact: true,
  });
  await icon.click();
  await expect(page.getByRole('tooltip')).toContainText('Fechas no disponibles.');
  await page.keyboard.press('Escape');
  fail = false;
  await icon.click();
  const tip = page.getByRole('tooltip');
  await expect(tip).toContainText('20 oct. 2026');
  await expect(tip).toContainText('Sin fecha disponible');
  const bounds = await tip.boundingBox();
  expect(bounds!.x).toBeGreaterThanOrEqual(0);
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(390);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('moving keyboard focus outside the freshness icon closes its tooltip', async ({ page }) => {
  await page.route('**/preventivos/publicaciones/cobertura*', (route) =>
    route.fulfill({
      json: {
        calculation_id: current,
        batch_key: 'QA',
        salidas_through: '2026-11-04',
        kilometraje_through: '2026-11-03',
      },
    }),
  );

  await page.goto('/app/flota/estado-piezas?partsCalculation=' + current);
  const freshness = page.getByRole('button', {
    name: 'Actualización de Salidas y Kilometraje',
    exact: true,
  });
  const refresh = page.getByRole('button', { name: 'Actualizar datos', exact: true });
  const tip = page.getByRole('tooltip');

  await freshness.focus();
  await expect(tip).toBeVisible();
  await refresh.focus();
  await expect(refresh).toBeFocused();
  await expect(tip).toHaveCount(0);
});

test('coverage keeps stock capture, demand and warehouse scope distinct', async ({ page }) => {
  for (const [scope, expected] of [
    [{ kind: 'all' }, 'Todos los depósitos'],
    [{ kind: 'warehouse', warehouse: 'QA' }, 'QA'],
    [null, 'Parcial'],
  ] as const) {
    await page.route('**/preventivos/publicaciones/cobertura*', (route) =>
      route.fulfill({
        json: {
          calculation_id: current,
          batch_key: 'QA',
          stock_captured_at: '2026-11-25T13:14:00Z',
          stock_scope: scope,
          demand_cutoff: '2026-11-24',
          salidas_through: null,
          kilometraje_through: null,
        },
      }),
    );
    await page.goto('/app');
    await page.getByRole('button', { name: 'Actualización de Salidas y Kilometraje' }).focus();
    const tip = page.getByRole('tooltip');
    await expect(tip).toContainText('Stock capturado');
    await expect(tip).toContainText('24 nov. 2026');
    await expect(tip.locator('dd', { hasText: expected }).first()).toBeVisible();
    await page.unroute('**/preventivos/publicaciones/cobertura*');
  }
});

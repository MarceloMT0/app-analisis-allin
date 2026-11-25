import { test, expect } from './officeFixture';

test('old projection bookmarks preserve bus filters, publication and page', async ({ page }) => {
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({ status: 503, json: { detail: 'API aislada' } }),
  );
  await page.goto(
    '/app/proyeccion/preventiva?calculation_id=qa&view=review&family=A&family=B&offset=25&layout=classic',
  );
  await expect(page).toHaveURL(/\/app\/mantenimiento\/programacion/);
  await expect(page).toHaveURL(/\/app\/mantenimiento\/programacion/);
  const params = new URL(page.url()).searchParams;
  expect(params.get('scheduleCalculation')).toBe('qa');
  expect(params.get('scheduleOffset')).toBe('25');
  expect(params.getAll('family')).toEqual(['A', 'B']);
  expect(params.getAll('states')).toEqual(['revisar']);
  expect(params.has('layout')).toBe(false);
  await expect(page.getByRole('heading', { name: 'Programación de mantenimiento' })).toBeVisible();
});

test('old demand bookmark opens demand and preserves its independent page', async ({ page }) => {
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({ status: 503, json: { detail: 'API aislada' } }),
  );
  await page.route('**/proyeccion/**', (route) =>
    route.request().isNavigationRequest()
      ? route.continue()
      : route.fulfill({ status: 503, json: { detail: 'API aislada' } }),
  );
  await page.goto(
    '/app/proyeccion/preventiva?forecastTab=demand&demandOffset=100&calculation_id=qa',
  );
  await expect(page).toHaveURL(/\/app\/mantenimiento\/programacion/);
  const params = new URL(page.url()).searchParams;
  expect(params.get('scheduleTab')).toBe('demand');
  expect(params.get('demandProductOffset')).toBe('100');
  expect(params.get('scheduleCalculation')).toBe('qa');
  await expect(page.getByRole('button', { name: /Demanda de repuestos/ })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
});

test('a malformed demand bookmark loads its products without requesting product needs', async ({
  page,
}) => {
  const reads: URL[] = [];
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({ status: 503, json: { detail: 'API aislada' } }),
  );
  await page.route('**/proyeccion/preventiva/demanda?**', (route) =>
    route.fulfill({ json: { calculation_id: 'qa', items: [], total: 0, offset: 0, limit: 50 } }),
  );
  await page.route('**/proyeccion/preventiva/demanda/necesidades?**', (route) => {
    reads.push(new URL(route.request().url()));
    return route.fulfill({
      json: { calculation_id: 'qa', items: [], total: 0, offset: 0, limit: 25 },
    });
  });
  await page.goto(
    '/app/mantenimiento/programacion?scheduleTab=demand&scheduleCalculation=qa&demandProduct=%7B%7D',
  );
  await expect(page.getByText('No hay productos previstos para este período.')).toBeVisible();
  expect(reads.map((url) => [url.searchParams.get('code'), url.searchParams.get('unit')])).toEqual(
    [],
  );
});

test('a legacy demand bookmark restores the exact product and unit with its needs page', async ({
  page,
}) => {
  const code = 'QA/Ñ+02.N';
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({ status: 503, json: { detail: 'API aislada' } }),
  );
  await page.route('**/proyeccion/preventiva/demanda?**', (route) =>
    route.fulfill({
      json: {
        calculation_id: 'qa',
        items: ['UN', 'GLN'].map((unit) => ({
          code,
          description: `PRODUCTO ${unit}`,
          unit,
          quantity: 27,
          buses: 27,
          events: 27,
          known_cost: 0,
          missing_price_events: 27,
        })),
        total: 52,
        offset: 50,
        limit: 50,
      },
    }),
  );
  await page.route('**/proyeccion/preventiva/demanda/necesidades?**', (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect([
      params.get('calculation_id'),
      params.get('code'),
      params.get('unit'),
      params.get('offset'),
    ]).toEqual(['qa', code, 'GLN', '25']);
    return route.fulfill({
      json: { calculation_id: 'qa', items: [], total: 0, offset: 25, limit: 25 },
    });
  });
  const params = new URLSearchParams({
    forecastTab: 'demand',
    calculation_id: 'qa',
    demandOffset: '50',
    demandProduct: JSON.stringify({ unit: 'GLN', code }),
    demandBreakdownOffset: '25',
  });
  await page.goto('/app/proyeccion/preventiva?' + params);
  await expect(page).toHaveURL(/\/app\/mantenimiento\/programacion/);
  await expect(page.getByRole('button', { name: /PRODUCTO GLN/ })).toHaveAttribute(
    'aria-expanded',
    'true',
  );
  await expect(page.getByRole('button', { name: /PRODUCTO UN/ })).toHaveAttribute(
    'aria-expanded',
    'false',
  );
  await expect(page.getByText('Sin necesidades para este período.')).toBeVisible();
  expect(new URL(page.url()).searchParams.get('demandProductOffset')).toBe('50');
});

test('updating demand retries the visible reader for the same pinned publication', async ({
  page,
}) => {
  const calculation_id = '00000000-0000-4000-8000-000000000001';
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        active: false,
        revisions: {},
        import: null,
        publications: { preventive_status: { calculation_id, status: 'updated' } },
      },
    }),
  );
  let unavailable = true;
  await page.route('**/proyeccion/preventiva/demanda?*', (route) => {
    expect(new URL(route.request().url()).searchParams.get('calculation_id')).toBe(calculation_id);
    if (unavailable)
      return route.fulfill({
        status: 503,
        json: { detail: 'Demanda temporalmente no disponible' },
      });
    return route.fulfill({
      json: {
        calculation_id,
        items: [
          {
            code: 'QA.N',
            description: 'PRODUCTO DE PRUEBA',
            unit: 'UN',
            quantity: 1,
            buses: 1,
            events: 1,
            known_cost: 0,
            missing_price_events: 0,
          },
        ],
        total: 1,
        offset: 0,
        limit: 50,
      },
    });
  });
  await page.goto(
    `/app/mantenimiento/programacion?scheduleTab=demand&scheduleCalculation=${calculation_id}`,
  );
  await expect(page.getByRole('alert')).toContainText('Demanda temporalmente no disponible');
  unavailable = false;
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(page.getByText('PRODUCTO DE PRUEBA', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(new RegExp('scheduleCalculation=' + calculation_id));
});

test('a module download failure preserves navigation and offers recovery', async ({ page }) => {
  await page.route('**/src/MaintenanceSchedule.tsx*', (route) => route.abort());
  await page.goto('/app/proyeccion/preventiva');
  await expect(page.getByRole('button', { name: 'Recargar página', exact: true })).toBeVisible();
  await expect(page.locator('aside').first()).toBeVisible();
});

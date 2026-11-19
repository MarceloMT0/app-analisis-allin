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

test('a module download failure preserves navigation and offers recovery', async ({ page }) => {
  await page.route('**/src/MaintenanceSchedule.tsx*', (route) => route.abort());
  await page.goto('/app/proyeccion/preventiva');
  await expect(page.getByRole('button', { name: 'Recargar página', exact: true })).toBeVisible();
  await expect(page.locator('aside').first()).toBeVisible();
});

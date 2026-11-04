import { test, expect } from './officeFixture';

test('exige acceso y muestra el perfil de consulta', async ({ page }) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Inicia sesión' } }),
  );
  await page.route('**/auth/login', async (route) => {
    expect(route.request().postDataJSON()).toEqual({
      username: 'consulta',
      password: 'example-password',
    });
    await route.fulfill({
      json: { enabled: true, role: 'viewer', username: 'consulta', csrf_token: 'csrf-test' },
    });
  });
  await page.route('**/system/sources', (route) =>
    route.fulfill({
      json: [{ source: 'stock', status: 'stored', last_success_day: '2026-10-28' }],
    }),
  );
  await page.goto('/app');
  await expect(page.getByRole('heading', { name: 'appAllin' })).toBeVisible();
  await page.getByLabel('Usuario', { exact: true }).fill('consulta');
  await page.getByLabel('Contraseña', { exact: true }).fill('example-password');
  await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
  await expect(page.getByLabel('Sesión de oficina')).toContainText('Solo consulta');
  await expect(page.getByRole('button', { name: 'Cerrar sesión' })).toBeVisible();
  await page.getByText('Actualización de datos', { exact: true }).click();
  await expect(page.getByLabel('Sesión de oficina')).toContainText(
    'Stock: 2026-10-28 · Almacenado',
  );
});

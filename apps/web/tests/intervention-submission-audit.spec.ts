import { expect, test } from './officeFixture';

test('a work form declines a second submit event after an uncertain write', async ({ page }) => {
  let writes = 0;
  await page.route('**/ficha/intervenciones**', (route) => {
    const { pathname } = new URL(route.request().url());
    if (route.request().method() !== 'GET') {
      writes++;
      return route.fulfill({
        status: 503,
        json: { detail: 'Resultado incierto. Revisa el historial.' },
      });
    }
    if (pathname.endsWith('/opciones'))
      return route.fulfill({
        json: {
          components: [{ component: 'FILTRO QA', system: 'MOTOR', codes: [] }],
          vehicles: [{ padron: 'QA-001', family: 'QA' }],
        },
      });
    if (pathname.endsWith('/kilometraje'))
      return route.fulfill({ json: { odometer_km: 15000, reading_date: '2026-09-01' } });
    return route.fulfill({ json: { items: [], total: 0, has_more: false, components: [] } });
  });
  await page.goto('/app/mantenimiento/trabajos');
  await page.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  const form = page.getByRole('dialog', { name: 'Registrar trabajo', exact: true });
  await form.getByRole('combobox', { name: 'Padrón', exact: true }).click();
  await form.getByRole('option', { name: /QA-001/ }).click();
  await form.getByRole('combobox', { name: 'Componente controlado', exact: true }).click();
  await form.getByRole('option', { name: /FILTRO QA/ }).click();
  await form.getByRole('button', { name: 'Añadir bus', exact: true }).click();
  await form.getByRole('button', { name: 'Quitar padrón', exact: true }).last().click();
  await expect(form.getByRole('combobox', { name: 'Padrón', exact: true })).toContainText('QA-001');
  await form.getByRole('button', { name: 'Añadir componente', exact: true }).click();
  await form.getByRole('button', { name: 'Quitar componente', exact: true }).last().click();
  await expect(
    form.getByRole('combobox', { name: 'Componente controlado', exact: true }),
  ).toContainText('FILTRO QA');
  await expect(form.getByLabel('Kilometraje al intervenir')).toHaveValue('15000');
  const submit = form.getByRole('button', { name: 'Registrar trabajo', exact: true });
  await submit.click();
  await expect(form.getByRole('alert')).toContainText('Resultado incierto');
  await expect(submit).toBeDisabled();
  const duplicate = page
    .waitForRequest(
      (request) =>
        request.method() === 'POST' && new URL(request.url()).pathname === '/ficha/intervenciones',
      { timeout: 750 },
    )
    .then(
      () => true,
      () => false,
    );
  await form.locator('form').evaluate((element: HTMLFormElement) => element.requestSubmit());
  expect(await duplicate).toBe(false);
  expect(writes).toBe(1);
});

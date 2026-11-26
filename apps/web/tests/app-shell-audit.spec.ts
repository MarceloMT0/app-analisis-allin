import { expect, test } from './officeFixture';

test('vehicle breadcrumbs retain repeated filter values on return to the fleet list', async ({
  page,
}) => {
  await page.route('**/ficha/padrones/QA-1?**', (route) =>
    route.fulfill({ status: 404, json: { detail: 'Padrón sintético' } }),
  );
  await page.goto('/app/flota/vehiculos/QA-1?family=A&family=B&query=QA*&offset=25');
  const breadcrumb = page
    .getByRole('navigation', { name: 'Ubicación' })
    .getByRole('link', { name: 'Vehículos' });
  await expect(breadcrumb).toHaveAttribute(
    'href',
    '/app/flota/vehiculos?family=A&family=B&query=QA*&offset=25&lista=1',
  );
  const home = page
    .getByRole('navigation', { name: 'Ubicación' })
    .getByRole('link', { name: 'Inicio' });
  await home.click();
  await expect(page).toHaveURL(/\/app$/);
  await expect(home).toBeVisible();
  await expect(breadcrumb).toHaveCount(0);
});

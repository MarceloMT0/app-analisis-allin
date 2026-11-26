import { expect, test } from './officeFixture';

test('typing from a later work page does not reread the first page of the old search', async ({
  page,
}) => {
  const reads: { query: string | null; offset: string | null }[] = [];
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        active: true,
        publications: {},
        revisions: {},
        import: null,
      },
    }),
  );
  await page.route('**/ficha/intervenciones?*', (route) => {
    expect(route.request().method()).toBe('GET');
    const params = new URL(route.request().url()).searchParams;
    const query = params.get('query');
    const offset = params.get('offset');
    reads.push({ query, offset });
    return route.fulfill({
      json: { items: [], total: query ? 1 : 40, has_more: false, components: [] },
    });
  });
  await page.goto('/app/mantenimiento/trabajos?workOffset=25');
  await expect(page.getByText('Actualizando vencimientos…', { exact: true })).toBeVisible();
  await expect(page.getByText('26–40 de 40', { exact: true })).toBeVisible();
  const before = reads.length;
  await page.getByPlaceholder('Padrón, componente u observación…').fill('QA*');
  await expect(page.getByText('1–1 de 1', { exact: true })).toBeVisible();
  expect(reads.slice(before)).toEqual([{ query: 'QA*', offset: '0' }]);
  expect(new URL(page.url()).searchParams.get('workQuery')).toBe('QA*');
  expect(new URL(page.url()).searchParams.has('workOffset')).toBe(false);
});

test('an invalid work address explains the issue without requesting a record', async ({ page }) => {
  let detailReads = 0;
  await page.route('**/ficha/intervenciones?*', (route) =>
    route.fulfill({ json: { items: [], total: 0, has_more: false, components: [] } }),
  );
  await page.route('**/ficha/intervenciones/registros/**', (route) => {
    detailReads++;
    return route.fulfill({ status: 404, json: { detail: 'Registro QA inexistente' } });
  });
  await page.goto('/app/mantenimiento/trabajos?work=no-es-un-uuid');
  const detail = page.getByRole('dialog', { name: 'Detalle del trabajo' });
  await expect(detail.getByText(/El identificador del trabajo no es válido/)).toBeVisible();
  expect(detailReads).toBe(0);
  await detail.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Trabajos', exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.has('work')).toBe(false);
});

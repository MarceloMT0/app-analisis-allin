import { test, expect } from './officeFixture';

const A = '00000000-0000-4000-8000-000000000001';
test.beforeEach(async ({ page }) => {
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.fallback() : route.abort(),
  );
});

const sites = ['COGORNO', 'BERLIN', '__none__'].map((value) => ({
  value,
  label: value === '__none__' ? 'Sin sede' : value,
}));

test('historical site selection persists, supports wildcards and clears with the other filters', async ({
  page,
}) => {
  const reads: URL[] = [];
  await page.route('**/analisis/movimientos**', (route) => {
    const url = new URL(route.request().url());
    reads.push(url);
    return route.fulfill({
      json: {
        items: [],
        total: 0,
        offset: 0,
        limit: 25,
        calculation_id: A,
        source_calculation_id: A,
        batch_key: 'QA',
        calculated_at: '2026-11-12T00:00:00Z',
        options: {
          sites,
          sites_available: true,
          families: [],
          components: [],
          systems: [],
          padrones: [],
          min_date: null,
          max_date: null,
        },
      },
    });
  });
  await page.goto(`/app/datos/salidas?view=movimientos&outputsCalculation=${A}`);
  await page.getByRole('button', { name: /Más filtros/ }).click();
  await page.getByRole('button', { name: 'Sede de la salida' }).click();
  await page.getByPlaceholder('Buscar por nombre…').fill('COG*');
  await page.getByRole('checkbox', { name: 'COGORNO' }).check();
  await expect.poll(() => reads.at(-1)?.searchParams.getAll('site')).toEqual(['COGORNO']);
  await expect(page).toHaveURL(/site=COGORNO/);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Sede de la salida' })).toContainText('COGORNO');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect.poll(() => reads.at(-1)?.searchParams.getAll('site')).toEqual([]);
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect
      .poll(() =>
        page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
      )
      .toBe(true);
    await page.screenshot({
      path: `../../data/local/site-attribution/outputs-${width}.png`,
      fullPage: true,
    });
  }
});

test('global cards retain their position and never receive a historical site filter', async ({
  page,
}) => {
  const reads: URL[] = [];
  await page.addInitScript(() =>
    localStorage.setItem(
      'allin.analysis.layout.v1',
      JSON.stringify({
        version: 1,
        widgets: [
          { id: 'outputs', x: 0, y: 0, w: 4, h: 2 },
          { id: 'fleet', x: 4, y: 0, w: 6, h: 5 },
        ],
      }),
    ),
  );
  await page.route('**/analisis/panel/**', (route) => {
    const url = new URL(route.request().url());
    reads.push(url);
    if (url.pathname.endsWith('/opciones'))
      return route.fulfill({
        json: {
          calculation_id: A,
          batch_key: 'QA',
          sites,
          sites_available: true,
          min_date: '2026-01-01',
          max_date: '2026-11-12',
          families: [],
          components: [],
          padrones: [],
        },
      });
    if (url.pathname.endsWith('/resumen'))
      return route.fulfill({
        json: {
          calculation_id: A,
          batch_key: 'QA',
          kpis: { outputs: 6, estimated_cost: 0, priced_outputs: 6, unpriced_outputs: 0 },
          evolution: [],
          details: {},
        },
      });
    return route.fulfill({ json: { value: 309, rows: [], context: 'Al corte' } });
  });
  await page.goto(`/app/datos/panel?analysisCalculation=${A}&site=COGORNO`);
  await expect(page.getByText('Al corte · Global · Sede no aplica', { exact: true })).toBeVisible();
  await expect
    .poll(() => reads.find((u) => u.pathname.endsWith('/resumen'))?.searchParams.get('site'))
    .toBe('COGORNO');
  expect(reads.find((u) => u.pathname.endsWith('/tarjeta'))?.searchParams.has('site')).toBe(false);
  await expect(page.locator('[data-widget="fleet"]')).toBeVisible();
});

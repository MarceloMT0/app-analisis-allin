import { test, expect, type Page } from './officeFixture';
import { textSearch } from '../src/textSearch';

const root = '/app/datos/kilometraje';
const first = '00000000-0000-4000-8000-000000000001';
const next = '00000000-0000-4000-8000-000000000002';

async function mileageFixture(page: Page) {
  const state = { latest: first, historyRequests: 0 };
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: { publications: { preventive_status: { calculation_id: state.latest } } },
    }),
  );
  await page.route('**/analisis/kilometraje**', (route) => {
    if (route.request().isNavigationRequest()) return route.fallback();
    const { pathname, searchParams } = new URL(route.request().url());
    const calculation = searchParams.get('calculation_id') || state.latest;
    const offset = Number(searchParams.get('offset') || 0);
    const limit = Number(searchParams.get('limit') || 25);
    const accumulated = calculation === first ? 457404.248 : 458000.248;
    if (pathname !== '/analisis/kilometraje') {
      state.historyRequests += 1;
      const items = Array.from({ length: 11 }, (_, index) => ({
        reading_date: `2026-10-${28 - index}`,
        accumulated_km: accumulated - 162 * index,
        distance_km: 162.75,
        source_rows: [{ row_number: 700 - index, distance_km: 162.75 }],
      }));
      return route.fulfill({
        json: {
          accumulated_km: accumulated,
          family: 'VW',
          latest_reading_date: '2026-10-28',
          batch_key: 'QA',
          source_file: 'BD_Kilometraje_Allin.xlsx',
          source_table: 'tblBDKilometrajeAllin',
          total: items.length,
          offset,
          limit,
          items: items.slice(offset, offset + limit),
        },
      });
    }
    const rows = Array.from({ length: 29 }, (_, index) => ({
      padron: String(805 + index),
      family: index % 2 ? 'AG' : 'VW',
      reading_date: index === 1 ? null : '2026-10-28',
      accumulated_km: index === 1 ? null : accumulated - index,
      distance_km: index === 1 ? null : index === 2 ? -12.75 : 162.75,
      observation: index === 1 ? 'missing' : index === 2 ? 'negative' : 'current',
    }));
    const matches = textSearch(searchParams.get('query') || '');
    const observation = searchParams.get('observation');
    const items = rows.filter(
      (row) => matches(row.padron) && (!observation || row.observation === observation),
    );
    return route.fulfill({
      json: {
        calculation_id: calculation,
        latest_reading_date: '2026-10-28',
        families: ['AG', 'VW'],
        total: items.length,
        offset,
        limit,
        items: items.slice(offset, offset + limit),
      },
    });
  });
  return state;
}

test('keeps the list page when opening, paging and closing the reading history', async ({
  page,
}) => {
  const state = await mileageFixture(page);
  await page.goto(root);
  await expect(page.getByRole('heading', { name: 'Kilometraje', exact: true })).toBeVisible();
  const table = page.getByRole('table');
  await expect(table).toContainText('457,404 km');
  await expect(table).toContainText('+163 km');
  await expect(table).toContainText('-13 km');
  const busPages = page.getByRole('navigation', { name: 'Páginas de buses' });
  await expect(busPages).toContainText('1–25 de 29');
  expect(state.historyRequests).toBe(0);
  await busPages.getByRole('button', { name: 'Siguiente' }).click();
  await expect(busPages).toContainText('26–29 de 29');
  const bus = page.getByRole('button', { name: 'Padrón 830', exact: true });
  await bus.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Padrón 830' });
  await dialog.getByText('Procedencia', { exact: true }).click();
  await expect(dialog.getByText('BD_Kilometraje_Allin.xlsx', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Fila 700', { exact: false })).toBeVisible();
  await expect(dialog).toContainText('+163 km');
  await expect(dialog).not.toContainText('.248');
  await expect(dialog).not.toContainText('.75');
  const historyPages = dialog.getByRole('navigation', { name: 'Páginas del historial' });
  await historyPages.getByRole('button', { name: 'Siguiente' }).click();
  await expect(historyPages).toContainText('11–11 de 11');
  await expect(page).toHaveURL(/offset=25/);
  await page.reload();
  await expect(historyPages).toContainText('11–11 de 11');
  await expect(dialog.getByRole('link', { name: 'Abrir ficha del bus' })).toHaveAttribute(
    'href',
    /mileageReturn=/,
  );
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(bus).toBeFocused();
  await expect(busPages).toContainText('26–29 de 29');
});

test('searches with wildcards and changes the pinned publication only on refresh', async ({
  page,
}) => {
  const state = await mileageFixture(page);
  await page.goto(root);
  await page.getByLabel('Buscar padrón').fill('8*7');
  await page.getByRole('combobox', { name: 'Lecturas', exact: true }).selectOption('negative');
  const table = page.getByRole('table');
  await expect(table.getByRole('row')).toHaveCount(2);
  await expect(table).toContainText('Padrón 807');
  await expect(table).toContainText('Recorrido negativo');
  await expect(page).toHaveURL(new RegExp(`mileageCalculation=${first}`));
  state.latest = next;
  await page.reload();
  await expect(table).toContainText('457,402 km');
  await page.getByRole('button', { name: 'Actualizar datos' }).click();
  await expect(table).toContainText('457,998 km');
  await expect(page.getByLabel('Buscar padrón')).toHaveValue('8*7');
  await expect(page.getByRole('combobox', { name: 'Lecturas', exact: true })).toHaveValue(
    'negative',
  );
  await expect(page).toHaveURL(new RegExp(`mileageCalculation=${next}`));
});

test('history distinguishes an empty import from an out-of-range page', async ({ page }) => {
  await mileageFixture(page);
  await page.route('**/analisis/kilometraje/805?*', (route) => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'));
    return route.fulfill({
      json: {
        accumulated_km: null,
        family: null,
        latest_reading_date: null,
        batch_key: 'QA',
        source_file: 'BD_Kilometraje_Allin.xlsx',
        source_table: 'tblBDKilometrajeAllin',
        total: offset ? 1 : 0,
        offset,
        limit: 10,
        items: [],
      },
    });
  });
  await page.goto(`${root}?mileageCalculation=${first}&mileagePadron=805&mileageHistoryOffset=10`);
  const dialog = page.getByRole('dialog', { name: 'Padrón 805' });
  await expect(dialog.getByText('Esta página no tiene lecturas', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Primera página' }).click();
  await expect(dialog.getByText('Sin lecturas importadas', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Historial de kilometraje', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Sin lecturas', { exact: true })).toBeVisible();
  await expect(dialog.getByText('—', { exact: true })).toBeVisible();
  await dialog.getByText('Procedencia', { exact: true }).click();
  await expect(dialog.getByText('BD_Kilometraje_Allin.xlsx', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('list')).toHaveCount(0);
});

test('a malformed publication and a reversed date range leave kilometraje disabled until corrected', async ({
  page,
}) => {
  await mileageFixture(page);
  const reads: URL[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/analisis/kilometraje') reads.push(url);
  });
  await page.goto(`${root}?mileageCalculation=removed`);
  await expect(
    page.getByText('La versión indicada no es válida. Actualiza los datos.'),
  ).toBeVisible();
  expect(reads).toHaveLength(0);
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(page.getByRole('table')).toContainText('Padrón 805');
  await expect(page).toHaveURL(new RegExp(`mileageCalculation=${first}`));

  reads.length = 0;
  await page.goto(`${root}?mileageCalculation=${first}&dateFrom=2026-10-28&dateTo=2026-10-01`);
  await expect(
    page.getByText('La fecha inicial no puede ser posterior a la fecha final.'),
  ).toBeVisible();
  expect(reads).toHaveLength(0);
  await page.getByLabel('Última lectura hasta', { exact: true }).fill('2026-10-28');
  await expect(page.getByRole('table')).toContainText('Padrón 805');
  expect(reads.at(-1)?.searchParams.get('date_from')).toBe('2026-10-28');
  expect(reads.at(-1)?.searchParams.get('date_to')).toBe('2026-10-28');
});

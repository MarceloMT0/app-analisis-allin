import { test, expect, type Page } from './officeFixture';
import { deferResponse } from './navigationHelpers';
import { textSearch } from '../src/textSearch';

const A = '00000000-0000-4000-8000-000000000001',
  B = '00000000-0000-4000-8000-000000000002';
const root = '/app/datos/salidas?view=movimientos';
const movements = Array.from({ length: 63 }, (_, i) => ({
  id: i + 1,
  movement_date: '2026-10-' + String(28 - Math.floor(i / 8)).padStart(2, '0'),
  work_order: '12' + String(i).padStart(3, '0'),
  padron: i % 2 ? '814' : '805',
  family: i % 2 ? 'VW' : 'AG',
  code: 'OIL-' + i + '.N',
  description:
    i % 2 ? 'FILTRO DE ACEITE | LF16015 | FLEETGUARD' : 'ACEITE RUBIA OPTIMA 3500 | 10W40 | TOTAL',
  quantity: i === 0 ? 0 : i % 2 ? 1 : 1.5,
  unit: i % 2 ? 'UN' : 'GLN',
  component: i % 2 ? 'FILTRO ACEITE' : 'ACEITE MOTOR',
  system: 'MOTOR',
  condition: 'NUEVO',
  odometer_km: i === 0 ? 0 : null,
}));

async function fixture(page: Page) {
  const reads: URL[] = [],
    writes: string[] = [];
  const state = { latest: A, detailFails: false, listFails: false };
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        active: false,
        revisions: {},
        publications: { preventive_status: { calculation_id: state.latest, status: 'updated' } },
      },
    }),
  );
  await page.route('**/preventivos/publicaciones/cobertura*', (route) => {
    reads.push(new URL(route.request().url()));
    return route.fulfill({
      json: {
        calculation_id: new URL(route.request().url()).searchParams.get('calculation_id'),
        batch_key: 'QA',
        salidas_through: '2026-10-28',
        kilometraje_through: '2026-10-28',
      },
    });
  });
  await page.route('**/analisis/movimientos**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().url());
      return route.abort();
    }
    const url = new URL(route.request().url());
    reads.push(url);
    const calculation = url.searchParams.get('calculation_id') || state.latest;
    if (![A, B].includes(calculation))
      return route.fulfill({
        status: 404,
        json: { detail: 'La publicación solicitada no está disponible.' },
      });
    const all = movements.map((row) =>
      calculation === B
        ? { ...row, id: row.id + 1000, description: 'PRODUCTO VERSIÓN B | TOTAL' }
        : row,
    );
    const context = {
      calculation_id: calculation,
      source_calculation_id: calculation,
      batch_key: 'QA',
      calculated_at: '2026-10-28T12:00:00Z',
    };
    if (/\/movimientos\/\d+$/.test(url.pathname)) {
      if (state.detailFails)
        return route.fulfill({
          status: 503,
          json: { detail: 'Detalle temporalmente no disponible' },
        });
      const item = all.find((r) => r.id === Number(url.pathname.split('/').at(-1)));
      return item
        ? route.fulfill({ json: { ...context, item } })
        : route.fulfill({
            status: 404,
            json: { detail: 'La salida no pertenece a esta publicación.' },
          });
    }
    if (state.listFails)
      return route.fulfill({ status: 503, json: { detail: 'Lista temporalmente no disponible' } });
    const p = url.searchParams,
      match = textSearch(p.get('query') || '');
    const filtered = all.filter(
      (row) =>
        match.fields(
          [row.description, row.code, row.component, row.system, row.padron, row.work_order],
          true,
        ) &&
        (!p.get('date_from') || row.movement_date >= p.get('date_from')!) &&
        (!p.get('date_to') || row.movement_date <= p.get('date_to')!) &&
        (['component', 'padron', 'family', 'system'] as const).every(
          (field) => !p.getAll(field).length || p.getAll(field).includes(row[field]),
        ),
    );
    if (p.get('sort') === 'date_asc') filtered.reverse();
    const offset = Number(p.get('offset') || 0),
      limit = Number(p.get('limit') || 25);
    return route.fulfill({
      json: {
        ...context,
        items: filtered.slice(offset, offset + limit),
        total: filtered.length,
        offset,
        limit,
        options: {
          families: ['AG', 'VW'],
          sites: [{ value: 'CENTRAL', label: 'CENTRAL' }],
          sites_available: true,
          systems: ['MOTOR'],
          components: ['ACEITE MOTOR', 'FILTRO ACEITE'],
          padrones: ['805', '814'],
          min_date: '2026-10-21',
          max_date: '2026-10-28',
        },
      },
    });
  });
  return { state, reads, writes };
}

test('outputs pin publication, paginate all records, open entire row, close outside and restore focus', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  await page.goto(root);
  await expect(
    page.getByRole('heading', { level: 1, name: 'Salidas ERP', exact: true }),
  ).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
  await expect(page).toHaveURL(new RegExp('outputsCalculation=' + A));
  await expect(page.locator('.data-output-row-trigger')).toHaveCount(25);
  expect(reads.some((url) => /\/movimientos\/\d+$/.test(url.pathname))).toBe(false);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/outputsOffset=25/);
  await expect(page.getByRole('navigation', { name: 'Páginas de salidas' })).toContainText(
    '26–50 de 63',
  );
  await page.locator('.data-output-table tbody tr').first().locator('td').first().click();
  await expect(page.getByRole('dialog', { name: 'FILTRO ACEITE', exact: true })).toContainText(
    'OIL-25.N',
  );
  await expect(page).toHaveURL(/output=26/);
  await page.reload();
  await expect(page.getByRole('dialog')).toContainText('OIL-25.N');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('#data-output-26')).toBeFocused();
  await page.locator('#data-output-26').press('Enter');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.mouse.click(5, 5);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page).toHaveURL(/outputsOffset=25/);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page.locator('.data-output-row-trigger')).toHaveCount(13);
  await expect(page.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  expect(writes).toHaveLength(0);
});

test('search, dates and multiple exact filters apply before pages and clear all restrictions', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  await page.goto(root + '&outputsOffset=25');
  await page.getByRole('textbox', { name: 'Buscar', exact: true }).fill('*aceite*total*');
  await expect(page.getByRole('navigation', { name: 'Páginas de salidas' })).toContainText(
    '1–25 de 32',
  );
  await expect(page).not.toHaveURL(/outputsOffset/);
  await page.getByRole('button', { name: 'Padrón', exact: true }).click();
  await page.getByRole('checkbox', { name: '805', exact: true }).check();
  await page.keyboard.press('Escape');
  await page.getByLabel('Desde', { exact: true }).fill('2026-10-28');
  await page.getByLabel('Hasta', { exact: true }).fill('2026-10-28');
  await expect(page.locator('.data-output-row-trigger')).toHaveCount(4);
  await expect.poll(() => reads.at(-1)?.searchParams.getAll('padron').join()).toBe('805');
  await page.getByRole('button', { name: /Más filtros/ }).click();
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'VW', exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(page.getByText('Sin salidas para esta consulta', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Páginas de salidas' })).toContainText(
    '1–25 de 63',
  );
  await expect(page.getByRole('textbox', { name: 'Buscar', exact: true })).toHaveValue('');
  await page.getByLabel('Desde', { exact: true }).fill('2026-10-28');
  await page.getByLabel('Hasta', { exact: true }).fill('2026-10-20');
  await expect(page.getByRole('alert')).toContainText('Revisa el período');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('switching query views during a refresh keeps the selected view', async ({ page }) => {
  await fixture(page);
  const refresh = deferResponse();
  const refreshUrl = '**/analisis/movimientos?limit=1';
  await page.route(refreshUrl, async (route) => {
    await refresh.promise;
    await route.fulfill({ json: { calculation_id: B } });
  });
  await page.goto(root + '&outputsCalculation=' + A);
  await expect(page.locator('.data-output-row-trigger')).toHaveCount(25);
  const requested = page.waitForRequest(refreshUrl);
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await requested;
  await page
    .getByRole('navigation', { name: 'Consultas de salidas' })
    .getByRole('link', { name: 'Por componente', exact: true })
    .click();
  await expect(page.locator('.data-output-row-trigger')).toHaveCount(0);
  const requestFinished = page.waitForEvent('requestfinished', {
    predicate: (request) => request.url().endsWith('/analisis/movimientos?limit=1'),
  });
  refresh.resolve();
  await requestFinished;
  await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())));
  await expect(page).toHaveURL('/app/datos/salidas?view=componente');
});

test('explicit refresh adopts B without A rows or detail; freshness reads pinned calculation', async ({
  page,
}) => {
  const { state, reads } = await fixture(page);
  await page.goto(root + '&outputsCalculation=' + A + '&outputsOffset=25&output=26');
  await expect(page.getByRole('dialog')).toContainText('OIL-25.N');
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar', exact: true }).click();
  state.latest = B;
  await page.reload();
  await expect(page.getByText('Hay una versión más reciente.', { exact: false })).toBeVisible();
  await expect(page).toHaveURL(new RegExp('outputsCalculation=' + A));
  await expect(page.locator('.data-output-table')).not.toContainText('PRODUCTO VERSIÓN B');
  const icon = page.getByRole('button', {
    name: 'Actualización de Salidas y Kilometraje',
    exact: true,
  });
  await icon.focus();
  await expect(page.getByRole('tooltip')).toContainText('28 oct. 2026');
  expect(
    reads
      .filter((url) => url.pathname.endsWith('/cobertura'))
      .map((url) => url.searchParams.get('calculation_id')),
  ).toContain(A);
  await icon.press('Escape');
  await page
    .locator('.page-heading')
    .getByRole('button', { name: 'Actualizar datos', exact: true })
    .click();
  await expect(page).toHaveURL(new RegExp('outputsCalculation=' + B));
  await expect(page).not.toHaveURL(/outputsOffset|output=/);
  await expect(page.locator('.data-output-table')).toContainText('PRODUCTO VERSIÓN B');
  await page.locator('.data-output-row-trigger').first().click();
  await expect(page.getByRole('dialog')).toContainText('PRODUCTO VERSIÓN B');
  expect(
    reads
      .filter((url) => url.pathname.endsWith('/1001'))
      .every((url) => url.searchParams.get('calculation_id') === B),
  ).toBe(true);
});

test('secondary reader retries independently, preserves zero/null, supports mobile and safe return', async ({
  page,
}) => {
  const { state, writes } = await fixture(page);
  await page.goto(root);
  state.detailFails = true;
  await page.locator('.data-output-row-trigger').first().click();
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText(
    'Detalle temporalmente no disponible',
  );
  state.detailFails = false;
  await page.getByRole('dialog').getByRole('button', { name: 'Reintentar', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText('0 GLN');
  await expect(dialog).toContainText('0 km');
  const trail = new URL(page.url());
  const actions = dialog.locator('div.data-output-detail-actions');
  const bus = actions.getByRole('link', { name: 'Abrir ficha del bus', exact: true });
  const component = actions.getByRole('link', { name: 'Abrir componente', exact: true });
  await expect(bus).toHaveClass('button secondary');
  await expect(component).toHaveClass('text-button');
  for (const link of [bus, component]) {
    const href = new URL((await link.getAttribute('href'))!, trail);
    expect(href.searchParams.get('outputsReturn')).toBe(trail.pathname + trail.search);
  }
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect((await dialog.boundingBox())!.width).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await dialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
  const before = page.url();
  const beforeUrl = new URL(before);
  await page.goto(
    '/app/mantenimiento/planes?planMp=MP1&outputsReturn=' +
      encodeURIComponent(beforeUrl.pathname + beforeUrl.search),
  );
  await page.getByRole('link', { name: 'Volver a Salidas ERP', exact: true }).click();
  await expect(page).toHaveURL(before);
  await page.goto(root + '&outputsCalculation=invalid');
  await expect(page.getByRole('alert')).toContainText('La versión indicada no es válida');
  await page.getByRole('button', { name: 'Abrir versión actual', exact: true }).click();
  await expect(page.locator('.data-output-row-trigger')).toHaveCount(25);
  expect(writes).toHaveLength(0);
});

test('movement details keep zero readings and their attributed source without catalog or vehicle links', async ({
  page,
}) => {
  await fixture(page);
  await page.route('**/analisis/movimientos/1?*', (route) =>
    route.fulfill({
      json: {
        calculation_id: A,
        item: {
          ...movements[0],
          padron: '',
          family: '',
          component: '',
          system: '',
          code: '',
          unit: '',
          work_order: '',
          sites: ['__none__'],
          site_attributions: [{ site: '__none__', quantity: '0', source_rows: [{ row: 42 }] }],
        },
      },
    }),
  );
  await page.goto(`${root}&outputsCalculation=${A}&output=1`);
  const detail = page.getByRole('dialog', { name: 'Detalle de salida' });
  await expect(detail.getByText('Sin padrón', { exact: true })).toBeVisible();
  await expect(detail.getByText('0 km', { exact: true })).toBeVisible();
  await expect(detail.getByText('Sin código', { exact: true })).toBeVisible();
  await expect(detail.getByText('Sin unidad', { exact: true })).toBeVisible();
  await expect(detail.getByText('Sin OT', { exact: true })).toBeVisible();
  await expect(detail.getByText('Sin clasificar', { exact: true })).toBeVisible();
  await expect(detail.locator('div.data-output-detail-actions')).toHaveCount(1);
  await expect(detail.getByRole('link')).toHaveCount(0);
  await detail.getByText('Detalle de sedes de la salida', { exact: true }).click();
  await expect(detail.getByText('Filas de origen: 42', { exact: true })).toBeVisible();
});

test('local consultations keep independent URLs and old routes remain available', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root + '&outputsQuery=*aceite*total*&outputsOffset=25');
  await expect(page.getByRole('navigation', { name: 'Páginas de salidas' })).toContainText(
    '26–32 de 32',
  );
  await page
    .getByRole('navigation', { name: 'Consultas de salidas', exact: true })
    .getByRole('link', { name: 'Panel de análisis', exact: true })
    .click();
  await expect(page).toHaveURL(/\/app\/datos\/panel/);
  await page.goBack();
  await expect(page).toHaveURL(/outputsOffset=25/);
  await page.goto('/app/datos/salidas?view=resumen');
  await expect(page).toHaveURL(/\/app\/datos\/panel/);
  await page
    .getByRole('navigation', { name: 'Vistas de Datos', exact: true })
    .getByRole('link', { name: 'Salidas ERP', exact: true })
    .click();
  await expect(page).toHaveURL(/outputsOffset=25/);
  await expect(page.getByRole('textbox', { name: 'Buscar', exact: true })).toHaveValue(
    '*aceite*total*',
  );
  await page.goBack();
  await expect(page).toHaveURL(/\/app\/datos\/panel/);
  await page.goForward();
  await expect(page).toHaveURL(/outputsOffset=25/);
});

test('local consultation links keep their own queries and work without storage', async ({
  page,
}) => {
  await fixture(page);
  await page.addInitScript(() => {
    sessionStorage.setItem(
      'allin.navigation.v2:/app/datos/salidas:componente',
      'view=movimientos&component=FILTRO&system=MOTOR',
    );
    const original = Storage.prototype.getItem;
    Storage.prototype.getItem = function (key) {
      if (key === 'allin.navigation.v2:/app/datos/salidas:panel') throw new Error('Unavailable');
      return original.call(this, key);
    };
  });
  await page.goto(root + '&outputsQuery=ACEITE&outputsOffset=25');
  const links = page.getByRole('navigation', { name: 'Consultas de salidas', exact: true });
  await expect(links.getByRole('link', { name: 'Movimientos', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  const component = links.getByRole('link', { name: 'Por componente', exact: true });
  await expect(component).toHaveAttribute(
    'href',
    '/app/datos/salidas?view=componente&component=FILTRO&system=MOTOR',
  );
  const panel = links.getByRole('link', { name: 'Panel de análisis', exact: true });
  await expect(panel).toHaveAttribute('href', '/app/datos/panel');
  await component.click();
  await expect(component).toHaveAttribute('aria-current', 'page');
  expect(new URL(page.url()).searchParams.has('outputsOffset')).toBe(false);
});

test('movement bookmark validation preserves exact blank filters and rejects invalid reads', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  await page.goto(`${root}&outputsCalculation=removed&output=-1`);
  await expect(
    page.getByText('La versión indicada no es válida. Abre la versión actual.'),
  ).toBeVisible();
  await expect(page.getByText('El identificador de la salida no es válido.')).toBeVisible();
  expect(reads.filter((url) => url.pathname === '/analisis/movimientos')).toHaveLength(0);

  await page.goto(`${root}&outputsCalculation=${A}&outputsFrom=2026-10-28&outputsTo=2026-10-01`);
  await expect(page.getByText('Revisa el período:', { exact: false })).toBeVisible();
  expect(reads.filter((url) => url.pathname === '/analisis/movimientos')).toHaveLength(0);

  await page.goto(`${root}&outputsCalculation=${A}&outputsExactSystem=&outputsCondition=NUEVO`);
  const system = page.getByRole('button', { name: 'Sistema: Sin sistema ×', exact: true });
  await expect(system).toBeVisible();
  await expect
    .poll(() =>
      reads
        .find((url) => url.pathname === '/analisis/movimientos')
        ?.searchParams.get('exact_system'),
    )
    .toBe('');
  await system.click();
  await expect(system).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get('outputsCondition')).toBe('NUEVO');
  expect(new URL(page.url()).searchParams.has('outputsExactSystem')).toBe(false);
  await page.getByRole('button', { name: 'NUEVO ×', exact: true }).click();
  expect(new URL(page.url()).searchParams.has('outputsCondition')).toBe(false);
});

test('out-of-range movements can reset the page and use exact advanced selections', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  await page.goto(`${root}&outputsCalculation=${A}&outputsOffset=125`);
  const pages = page.getByRole('navigation', { name: 'Páginas de salidas' });
  await expect(pages).toContainText('0 resultados');
  await expect(page.getByText('Esta página no tiene movimientos', { exact: true })).toBeVisible();
  await pages.getByRole('button', { name: 'Primera página', exact: true }).click();
  await expect(pages).toContainText('1–25 de 63');
  expect(new URL(page.url()).searchParams.has('outputsOffset')).toBe(false);
  await page.getByRole('button', { name: 'Más filtros', exact: true }).click();
  await page.getByRole('button', { name: 'Sede de la salida', exact: true }).click();
  await page.getByRole('checkbox', { name: 'CENTRAL', exact: true }).check();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Sistema', exact: true }).click();
  await page.getByRole('checkbox', { name: 'MOTOR', exact: true }).check();
  await page.keyboard.press('Escape');
  await page
    .getByRole('combobox', { name: 'Ordenar salidas', exact: true })
    .selectOption('date_asc');
  await expect
    .poll(() => {
      const params = reads
        .filter((url) => url.pathname === '/analisis/movimientos')
        .at(-1)?.searchParams;
      return [params?.get('site'), params?.get('system'), params?.get('sort')];
    })
    .toEqual(['CENTRAL', 'MOTOR', 'date_asc']);
});

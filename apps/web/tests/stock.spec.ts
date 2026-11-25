import { expect, test } from './officeFixture';
import { deferResponse } from './navigationHelpers';

const a = '11111111-1111-4111-8111-111111111111';
const b = '22222222-2222-4222-8222-222222222222';
const options = {
  calculation_id: a,
  latest_calculation_id: a,
  status: 'completed',
  captured_at: '2026-10-29T17:00:00Z',
  cutoff: '2026-10-28',
  different_dates: true,
  preventive_calculation_id: b,
  scope: { kind: 'all' },
  warehouses: ['CENTRAL'],
  sectors: { CENTRAL: ['A'] },
  components: [['FILTRO', 'MOTOR']],
  families: ['VW', 'LÍNEA, A'],
};
const product = {
  code: 'P.N',
  unit: 'UN',
  description: 'FILTRO PRINCIPAL',
  component: 'FILTRO',
  system: 'MOTOR',
  prepare: '10',
  stock: '6',
  shortage: '4',
  remaining: '0',
  state: 'shortage',
  partial: false,
  issues: [],
};

test.beforeEach(async ({ page }) => {
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        active: false,
        revisions: {},
        import: null,
        publications: {
          preventive_status: { status: 'updated', calculation_id: b },
          component_compatibility: { status: 'updated', calculation_id: b },
          operational_alerts: { status: 'updated', calculation_id: b },
        },
      },
    }),
  );
  await page.route('**/stock/**', (route) => {
    const url = new URL(route.request().url()),
      path = url.pathname;
    if (!['GET', 'HEAD'].includes(route.request().method())) return route.abort();
    if (path === '/stock/opciones') return route.fulfill({ json: options });
    if (path === '/stock/resumen')
      return route.fulfill({ json: { products: 60, shortage: 60, covered: 0, review: 0 } });
    if (path === '/stock/productos')
      return route.fulfill({
        json: {
          items: [
            {
              ...product,
              description:
                url.searchParams.get('offset') === '50'
                  ? 'FILTRO SEGUNDA PÁGINA'
                  : product.description,
            },
          ],
          total: 60,
          offset: Number(url.searchParams.get('offset') || 0),
          limit: 50,
        },
      });
    if (path === '/stock/por-revisar') return route.fulfill({ json: { items: [], total: 0 } });
    if (path === '/stock/detalle') return route.fulfill({ json: { item: product } });
    const items = path.endsWith('alternativas')
      ? [
          {
            code: 'P.R',
            unit: 'UN',
            description: 'FILTRO REPARADO',
            condition: 'Reparado',
            stock: '4',
            compatible_buses: ['805'],
          },
        ]
      : path.endsWith('posiciones')
        ? [
            {
              warehouse: 'CENTRAL',
              sector: 'A',
              quantity: '6',
              source_unit: 'UN',
              source_code: 'P-ORIGEN.N',
              row_number: 2,
              issues: [],
            },
          ]
        : [
            {
              padron: '805',
              family: 'VW',
              maintenance: 'MP2',
              preventive_quantity: '8',
              additional_quantity: '2',
              total_quantity: '10',
              unit: 'UN',
              origin: 'padron',
            },
          ];
    return route.fulfill({ json: { items, total: items.length, offset: 0, limit: 25 } });
  });
});

test('full row, independent detail, repaired alternatives and preserved second page', async ({
  page,
}) => {
  await page.goto('/app/datos/stock');
  await expect(page).toHaveURL(new RegExp('stockCalculation=' + a));
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Stock y cobertura');
  await expect(page.getByText('Stock y demanda de fechas distintas')).toBeVisible();
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/offset=50/);
  await page.getByRole('cell', { name: '4 UN de faltante' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText('Padrón 805', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Existencias por sede' }).click();
  await expect(dialog.getByText('Producto en origen: P-ORIGEN.N')).toBeVisible();
  await expect(dialog.getByText('Fila 2', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Alternativas compatibles' }).click();
  await expect(dialog.getByText('FILTRO REPARADO', { exact: true })).toBeVisible();
  await expect(dialog.getByText('4 UN', { exact: true })).toHaveCount(2);
  await page.reload();
  await expect(
    page.getByRole('dialog').getByText('FILTRO REPARADO', { exact: true }),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page).toHaveURL(/offset=50/);
  await expect(page.getByRole('button', { name: 'Abrir FILTRO SEGUNDA PÁGINA' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(page).toHaveURL(/offset=0/);
});

test('detail search replaces the page query and keeps all selected families', async ({ page }) => {
  await page.goto(
    `/app/datos/stock?stockCalculation=${a}&offset=50&stockProduct=P.N&stockUnit=UN&needsOffset=25`,
  );
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Padrón 805', { exact: true })).toBeVisible();
  const history = await page.evaluate(() => window.history.length);
  const filtered = page.waitForRequest((request) => {
    const url = new URL(request.url());
    return url.pathname.endsWith('/necesidades') && url.searchParams.get('query_padron') === '8*5';
  });
  await dialog.getByLabel('Buscar padrón', { exact: true }).fill('8*5');
  expect(new URL((await filtered).url()).searchParams.get('offset')).toBe('0');
  await expect(page).toHaveURL(/[?&]stockPadron=8\*5(?:&|$)/);
  const search = new URL(page.url()).searchParams;
  expect(search.get('offset')).toBe('50');
  expect(search.has('needsOffset')).toBe(false);
  expect(await page.evaluate(() => window.history.length)).toBe(history);
  await dialog.getByRole('button', { name: 'Familia', exact: true }).click();
  await dialog.getByRole('checkbox', { name: 'VW', exact: true }).check();
  await dialog.getByRole('checkbox', { name: 'LÍNEA, A', exact: true }).check();
  expect(new URL(page.url()).searchParams.getAll('stockFamily')).toEqual(['LÍNEA, A', 'VW']);
});

test('inventory and review rows keep their evidence and contextual links', async ({ page }) => {
  const inventoryReads: URLSearchParams[] = [];
  await page.route('**/stock/productos?**', (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('view') !== 'inventory') return route.fallback();
    inventoryReads.push(params);
    return route.fulfill({
      json: {
        items: [
          {
            ...product,
            condition: 'Nuevo',
            active: false,
            warehouses: ['CENTRAL'],
            issues: ['unit'],
          },
          {
            ...product,
            code: 'B.N',
            description: 'PRODUCTO B',
            has_demand: true,
            recent_movement: false,
          },
          { ...product, code: 'C.N', description: 'PRODUCTO C', recent_movement: true },
        ],
        total: 3,
        offset: 0,
        limit: 50,
      },
    });
  });
  await page.route('**/stock/por-revisar?**', (route) =>
    route.fulfill({
      json: {
        items: [
          {
            ...product,
            reason: 'Posición ambigua',
            row_number: 7,
            warehouse: 'CENTRAL',
            padron: '805',
          },
          { code: '', unit: 'UN', description: '', reason: 'Necesidad sin resolver' },
        ],
        total: 2,
        offset: 0,
        limit: 25,
      },
    }),
  );
  await page.goto(`/app/analisis/stock?stockCalculation=${a}`);
  await expect(page).toHaveURL(/\/app\/datos\/stock/);
  const tabs = page.getByRole('navigation', { name: 'Consultas de stock' });
  await tabs.getByRole('button', { name: 'Existencias', exact: true }).click();
  const inventory = page.getByRole('row').filter({ hasText: product.description });
  await expect(inventory).toContainText('Inactivo o sin clasificación');
  await expect(inventory).toContainText('Sin información de movimientos');
  await expect(page.getByRole('row').filter({ hasText: 'PRODUCTO B' })).toContainText(
    'Sin salidas en 90 días',
  );
  await expect(page.getByRole('row').filter({ hasText: 'PRODUCTO C' })).toContainText(
    'Con salidas recientes',
  );
  await page.getByRole('combobox', { name: 'Condición', exact: true }).selectOption('Nuevo');
  await page.getByRole('combobox', { name: 'Demanda', exact: true }).selectOption('no');
  await page.getByRole('checkbox', { name: 'Sin salidas en 90 días' }).check();
  const filters = new URL(page.url()).searchParams;
  expect(filters.get('condition')).toBe('Nuevo');
  expect(filters.get('demand')).toBe('no');
  expect(filters.get('no_recent')).toBe('true');
  await expect
    .poll(() => Object.fromEntries(inventoryReads.at(-1) ?? []))
    .toMatchObject({
      calculation_id: a,
      condition: 'Nuevo',
      demand: 'no',
      no_recent: 'true',
      offset: '0',
    });
  await tabs.getByRole('button', { name: 'Por revisar', exact: true }).click();
  await page.getByRole('combobox', { name: 'Motivo', exact: true }).selectOption('duplicate');
  await expect(page).toHaveURL(/[?&]reason=duplicate(?:&|$)/);
  const review = page.getByRole('row').filter({ hasText: 'Fila 7 · CENTRAL' });
  await expect(review).toContainText('Posición ambigua');
  await expect(page.getByText('Necesidad sin código')).toBeVisible();
  await review.getByText('Fila 7 · CENTRAL').click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  const bookmark = page.url();
  const busLink = await review.getByRole('link', { name: 'Abrir bus' }).getAttribute('href');
  const bus = new URL(busLink!, bookmark);
  expect(bus.pathname).toBe('/app/flota/vehiculos/805');
  expect(bus.searchParams.get('vehicleCalculation')).toBe(b);
  expect(bus.searchParams.get('stockReturn')).toBe(
    new URL(bookmark).pathname + new URL(bookmark).search,
  );
  await review.getByRole('link', { name: 'Revisar código' }).click();
  await expect(page).toHaveURL(/\/app\/catalogo\/codigos\/P.N/);
  await page.getByRole('link', { name: 'Volver a Stock y cobertura' }).click();
  await expect(page).toHaveURL(bookmark);
  await expect(review).toContainText('Posición ambigua');
  await tabs.getByRole('button', { name: 'Existencias', exact: true }).click();
  const withoutRecent = page.getByRole('checkbox', { name: 'Sin salidas en 90 días' });
  await expect(withoutRecent).toBeChecked();
  await withoutRecent.uncheck();
  await expect(withoutRecent).not.toBeChecked();
  expect(new URL(page.url()).searchParams.has('no_recent')).toBe(false);
  await expect(inventory).toContainText('Inactivo o sin clasificación');
});

test('wildcard and location filters use the server and cleaning is atomic', async ({ page }) => {
  const reads: string[] = [];
  page.on('request', (r) => {
    if (new URL(r.url()).pathname === '/stock/productos') reads.push(r.url());
  });
  await page.goto('/app/datos/stock');
  await page.getByPlaceholder('Descripción o código…').fill('fil*prin');
  await expect
    .poll(() => reads.some((r) => new URL(r).searchParams.get('query') === 'fil*prin'))
    .toBeTruthy();
  await page.getByRole('combobox', { name: 'Sede', exact: true }).click();
  await page.getByRole('option', { name: 'CENTRAL' }).click();
  await expect(page).toHaveURL(/site=CENTRAL/);
  await expect.poll(() => new URL(reads.at(-1)!).searchParams.get('warehouse')).toBe('CENTRAL');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByPlaceholder('Descripción o código…')).toHaveValue('');
  await expect(page).not.toHaveURL(/site=|warehouse=|sector=|query=/);
  await expect(page).toHaveURL(new RegExp('stockCalculation=' + a));
});

test('a failed stock list retries its pinned query and can show an empty result', async ({
  page,
}) => {
  let available = false;
  await page.route('**/stock/productos?**', (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.get('calculation_id')).toBe(a);
    expect(params.get('query')).toBe('ERP*');
    return available
      ? route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 50 } })
      : route.fulfill({ status: 503, json: { detail: 'Resultados no disponibles' } });
  });
  const bookmark = `/app/datos/stock?stockCalculation=${a}&query=ERP*`;
  await page.goto(bookmark);
  await expect(page.getByRole('alert')).toContainText('Resultados no disponibles');
  available = true;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByText('Sin coincidencias', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(bookmark);
});

test('unavailable pinned publication does not switch silently and errors are retryable', async ({
  page,
}) => {
  await page.route('**/stock/opciones?*', (route) =>
    route.fulfill({ status: 404, json: { detail: 'Publicación no disponible' } }),
  );
  await page.goto('/app/datos/stock?stockCalculation=' + a);
  await expect(page.getByRole('alert')).toContainText('Publicación no disponible');
  await expect(page).toHaveURL(new RegExp(a));
  await expect(page.getByRole('button', { name: 'Abrir versión actual' })).toBeVisible();
});

test('one site selector names known locations and preserves unknown codes individually', async ({
  page,
}) => {
  const reads: URL[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/stock/productos') reads.push(url);
  });
  await page.route('**/stock/opciones*', (route) =>
    route.fulfill({
      json: {
        ...options,
        warehouses: ['D011', 'D008', 'D001', 'D007', 'D009', 'D0090', 'G01'],
        warehouse_sites: {
          MANCHAY: ['D011'],
          BERLIN: ['D008'],
          COGORNO: ['D001'],
          CANTA: ['D007'],
          CAMIONETA: ['D009'],
        },
        sectors: { D011: ['S001'] },
      },
    }),
  );
  await page.goto('/app/datos/stock');
  await expect(page.getByRole('combobox', { name: /^(Depósito|Sector)$/ })).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Sede', exact: true }).click();
  await expect(page.getByRole('option', { name: 'COGORNO', exact: true })).toBeVisible();
  await expect(page.getByRole('option', { name: 'CAMIONETA', exact: true })).toBeVisible();
  await expect(page.getByRole('option', { name: 'D0090', exact: true })).toBeVisible();
  await expect(page.getByRole('option', { name: 'G01', exact: true })).toBeVisible();
  await page.getByRole('combobox', { name: 'Buscar sede', exact: true }).fill('man*');
  await page.getByRole('combobox', { name: 'Buscar sede', exact: true }).press('Enter');
  await expect(page).toHaveURL(/site=MANCHAY/);
  await expect.poll(() => reads.at(-1)?.searchParams.get('site')).toBe('MANCHAY');
  await expect(page.getByRole('combobox', { name: 'Sede', exact: true })).toContainText('MANCHAY');
  await page.getByRole('combobox', { name: 'Sede', exact: true }).click();
  await page.getByRole('option', { name: 'D0090', exact: true }).click();
  await expect.poll(() => reads.at(-1)?.searchParams.get('warehouse')).toBe('D0090');
  expect(reads.at(-1)?.searchParams.has('site')).toBe(false);
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Sede', exact: true })).toContainText('D0090');
  await expect(page).toHaveURL(/site=D0090/);
});

test('old warehouse and sector links become a visible site without a hidden sector filter', async ({
  page,
}) => {
  const reads: URL[] = [];
  await page.route('**/stock/opciones*', (route) =>
    route.fulfill({
      json: {
        ...options,
        warehouses: ['D009'],
        warehouse_sites: { CAMIONETA: ['D009'] },
      },
    }),
  );
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/stock/productos') reads.push(url);
  });
  await page.goto(`/app/datos/stock?stockCalculation=${a}&warehouse=D009&sector=S001&offset=50`);
  await expect(page.getByRole('combobox', { name: 'Sede', exact: true })).toContainText(
    'CAMIONETA',
  );
  await expect(page).toHaveURL(/site=CAMIONETA/);
  await expect(page).toHaveURL(/offset=50/);
  await expect(page).not.toHaveURL(/warehouse=|sector=/);
  await expect.poll(() => reads.at(-1)?.searchParams.get('site')).toBe('CAMIONETA');
  expect(reads.every((url) => !url.searchParams.has('sector'))).toBe(true);
});

test('empty stock explains the missing source and viewer cannot import', async ({ page }) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'viewer', username: 'consulta' } }),
  );
  await page.route('**/stock/opciones', (route) =>
    route.fulfill({
      json: {
        calculation_id: null,
        latest_calculation_id: null,
        status: 'no_stock',
        warehouses: [],
        sectors: {},
        components: [],
      },
    }),
  );
  await page.goto('/app/datos/stock');
  await expect(page.getByText('Todavía no hay stock importado')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Importar stock', exact: true })).toHaveCount(0);
});

test('a newer publication is adopted only on explicit update and resets detail/page', async ({
  page,
}) => {
  const calls: string[] = [];
  await page.route('**/stock/opciones*', (route) => {
    const pinned = new URL(route.request().url()).searchParams.get('calculation_id');
    return route.fulfill({
      json: { ...options, calculation_id: pinned || b, latest_calculation_id: b },
    });
  });
  page.on('request', (r) => {
    if (new URL(r.url()).pathname === '/stock/productos')
      calls.push(new URL(r.url()).searchParams.get('calculation_id') || '');
  });
  await page.goto(`/app/datos/stock?stockCalculation=${a}&offset=50&stockProduct=P.N&stockUnit=UN`);
  await expect(page.getByRole('dialog')).toBeVisible();
  expect([...new Set(calls)]).toEqual([a]);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(page).toHaveURL(new RegExp('stockCalculation=' + b));
  await expect(page).not.toHaveURL(/offset=|stockProduct=/);
  await expect.poll(() => calls.at(-1)).toBe(b);
});

test('opening Stock reuses the options of the resolved publication', async ({ page }) => {
  const reads: (string | null)[] = [];
  await page.route('**/stock/opciones*', (route) => {
    reads.push(new URL(route.request().url()).searchParams.get('calculation_id'));
    return route.fulfill({ json: options });
  });
  await page.goto('/app/datos/stock');
  await expect(page).toHaveURL(new RegExp('stockCalculation=' + a));
  await expect(page.getByText(product.description)).toBeVisible();
  // StrictMode may cancel an immediate development probe of the same URL.
  expect([...new Set(reads)]).toEqual([null]);
});

test('a delayed Stock update leaves the destination URL intact', async ({ page }) => {
  const refresh = deferResponse();
  await page.route('**/stock/opciones', async (route) => {
    await refresh.promise;
    return route.fulfill({ json: { ...options, calculation_id: b, latest_calculation_id: b } });
  });
  await page.goto('/app/datos/stock?stockCalculation=' + a);
  await expect(page.getByText(product.description)).toBeVisible();
  const requested = page.waitForRequest('**/stock/opciones');
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await requested;
  await page
    .getByRole('navigation', { name: 'Ubicación' })
    .getByRole('link', { name: 'Inicio' })
    .click();
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
  const requestFinished = page.waitForEvent('requestfinished', {
    predicate: (request) => new URL(request.url()).pathname === '/stock/opciones',
  });
  refresh.resolve();
  await requestFinished;
  await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())));
  await expect(page).toHaveURL('/app');
});

test('import form protects a draft before leaving', async ({ page }) => {
  await page.route('**/preventivos/importaciones/excel?kind=stock', (route) =>
    route.fulfill({ json: { jobs: [] } }),
  );
  await page.goto('/app/datos/importaciones?tipo=stock');
  await page.getByLabel('Fecha y hora real de captura').fill('2026-10-28T12:00');
  await page.getByRole('link', { name: 'Ver Stock y cobertura', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Cambios sin guardar' })).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando' }).click();
  await expect(page.getByLabel('Fecha y hora real de captura')).toHaveValue('2026-10-28T12:00');
});

test('an uncertain upload is not automatically posted twice', async ({ page }) => {
  let posts = 0;
  await page.route('**/preventivos/importaciones/excel**', (route) => {
    if (route.request().method() === 'POST') {
      posts++;
      return route.fulfill({ status: 503, json: { detail: 'Resultado incierto' } });
    }
    return route.fulfill({ json: { jobs: [] } });
  });
  await page.goto('/app/datos/importaciones?tipo=stock');
  await page.getByLabel('Excel de stock', { exact: true }).setInputFiles({
    name: 'stock.xlsx',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('mock'),
  });
  await page.getByLabel('Fecha y hora real de captura').fill('2026-10-28T12:00');
  await page.getByRole('button', { name: 'Subir y revisar' }).click();
  await expect(page.getByText(/El envío está bloqueado/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Subir y revisar' })).toBeDisabled();
  expect(posts).toBe(1);
});

test('manual upload and review are intercepted; confirmation retains warnings', async ({
  page,
}) => {
  const job = '33333333-3333-4333-8333-333333333333';
  let status = 'receiving';
  const calls: string[] = [];
  await page.route('**/preventivos/importaciones/excel**', (route) => {
    const url = new URL(route.request().url()),
      method = route.request().method();
    calls.push(method + ' ' + url.pathname);
    const value = {
      id: job,
      status,
      report: {
        row_count: 3,
        warehouses: ['CENTRAL'],
        warnings: ['Posición ambigua'],
        stock_metadata: {
          captured_at: '2026-10-28T12:00:00-05:00',
          timezone: 'America/Lima',
          scope: { kind: 'all' },
        },
      },
    };
    if (url.searchParams.get('kind') === 'stock') return route.fulfill({ json: { jobs: [] } });
    if (method === 'POST' && url.pathname === '/preventivos/importaciones/excel')
      expect(route.request().postDataJSON().stock_metadata.scope).toEqual({
        kind: 'all',
        warehouse: '',
      });
    if (url.pathname.endsWith('/validar')) status = 'ready';
    if (url.pathname.endsWith('/confirmar')) {
      expect(route.request().postDataJSON()).toMatchObject({
        capture_confirmed: true,
        accept_warnings: true,
      });
      status = 'completed';
    }
    return route.fulfill({ json: { ...value, status } });
  });
  await page.goto('/app/datos/importaciones?tipo=stock');
  await page.getByLabel('Excel de stock', { exact: true }).setInputFiles({
    name: 'stock.xlsx',
    mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    buffer: Buffer.from('intercepted test; no real upload'),
  });
  await page.getByLabel('Fecha y hora real de captura').fill('2026-10-28T12:00');
  await expect(page.getByRole('combobox', { name: 'Alcance', exact: true })).toHaveCount(0);
  await expect(
    page.getByText('Reporte completo de todas las sedes.', { exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Subir y revisar' }).click();
  await expect(page.getByRole('heading', { name: 'Listo para confirmar' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Guardar captura' })).toBeDisabled();
  await page.getByLabel('Confirmo la fecha de esta captura.').check();
  await page
    .getByLabel('Revisé las advertencias; las posiciones dudosas quedarán por revisar.')
    .check();
  await page.getByRole('button', { name: 'Guardar captura' }).click();
  await expect(page.getByRole('heading', { name: 'Stock guardado' })).toBeVisible();
  expect(calls.filter((c) => c.includes('/confirmar'))).toHaveLength(1);
});

for (const width of [1440, 1024, 390, 320])
  test(`layout remains contained at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto('/app/datos/stock?stockCalculation=' + a);
    await expect(page.getByRole('button', { name: 'Abrir FILTRO PRINCIPAL' })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
    ).toBeTruthy();
    await page.screenshot({
      path: `../../data/local/stock-coverage/stock-${width}.png`,
      fullPage: true,
    });
    const sidebar = page.getByRole('button', { name: 'Ocultar navegación', exact: true });
    if (await sidebar.isVisible()) await sidebar.click();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
    ).toBeTruthy();
  });

import { expect, test } from './officeFixture';

const publication = '11111111-1111-4111-8111-111111111111';

test('only known state filters and actual site keys are sent to Stock', async ({ page }) => {
  const requests: URLSearchParams[] = [];
  let optionReads = 0;
  let retries = 0;
  await page.route('**/stock/opciones*', (route) => {
    optionReads++;
    return route.fulfill({
      json: {
        calculation_id: publication,
        latest_calculation_id: publication,
        status: 'completed',
        warehouses: ['constructor', 'A'],
        warehouse_sites: { BERLIN: ['A'] },
        components: [],
        families: [],
        scope: { kind: 'warehouse', warehouse: 'constructor' },
        error: 'Preparación pendiente QA',
        job_id: 'qa-retry',
      },
    });
  });
  await page.route('**/stock/reintentar?*', (route) => {
    retries++;
    expect(new URL(route.request().url()).searchParams.get('job_id')).toBe('qa-retry');
    return route.fulfill({ status: 409, json: { detail: 'La preparación ya está en cola.' } });
  });
  const product = { code: 'QA.N', unit: 'UN', description: 'Producto QA', warehouses: ['A'] };
  await page.route('**/stock/productos?**', (route) => {
    const query = new URL(route.request().url()).searchParams;
    requests.push(query);
    const items = query.get('view') === 'inventory' ? [product] : [];
    return route.fulfill({ json: { items, total: items.length } });
  });
  await page.route('**/stock/resumen?**', (route) =>
    route.fulfill({ json: { products: 0, shortage: 0, covered: 0, review: 0 } }),
  );
  await page.route('**/stock/por-revisar?**', (route) =>
    route.fulfill({
      json: {
        items: [{ ...product, reason: 'Posición ambigua', row_number: 7, warehouse: 'A' }],
        total: 1,
      },
    }),
  );
  await page.route('**/stock/detalle?**', (route) => route.fulfill({ json: { item: product } }));
  await page.route('**/stock/detalle/necesidades?**', (route) =>
    route.fulfill({ json: { items: [], total: 0 } }),
  );
  await page.goto(
    `/app/datos/stock?stockCalculation=${publication}&state=constructor&state=shortage&site=constructor`,
  );
  await expect(page.getByText('Sin coincidencias')).toBeVisible();
  expect(requests).toHaveLength(1);
  expect(requests[0].getAll('state')).toEqual(['shortage']);
  expect(requests[0].get('warehouse')).toBe('constructor');
  expect(requests[0].has('site')).toBe(false);

  await page.getByRole('button', { name: 'Existencias', exact: true }).click();
  await page.getByLabel('Condición').selectOption('Nuevo');
  await page.getByRole('combobox', { name: /^Demanda/ }).selectOption('yes');
  await page.getByLabel('Sin salidas en 90 días').check();
  await expect
    .poll(() => {
      const last = requests.at(-1);
      return ['view', 'condition', 'demand', 'no_recent'].map((key) => last?.get(key));
    })
    .toEqual(['inventory', 'Nuevo', 'yes', 'true']);
  await expect(page.getByRole('row').filter({ hasText: 'Producto QA' })).toContainText('BERLIN');
  await page.getByRole('button', { name: 'Abrir Producto QA' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByText('Detalle de la fuente').click();
  await expect(dialog.getByText('Alcance: Sede constructor, completo')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Por revisar', exact: true }).click();
  await page.getByRole('combobox', { name: 'Motivo' }).selectOption('duplicate');
  await page.getByText('Fila 7 · BERLIN').click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Revisar código' })).toHaveAttribute(
    'href',
    /\/app\/catalogo\/codigos\/QA.N\?stockReturn=/,
  );
  const initialReads = optionReads;
  await page.getByRole('button', { name: 'Reintentar preparación' }).click();
  await expect.poll(() => optionReads).toBeGreaterThan(initialReads);
  expect(retries).toBe(1);
});

test('recovering an uncertain Stock creation only looks up the history', async ({ page }) => {
  let historyReads = 0;
  let created = false;
  const writes: string[] = [];
  const base = '/preventivos/importaciones/excel';
  const lookups: string[] = [];
  const receiving = {
    id: 'qa-recovered',
    status: 'receiving',
    error_message: null,
    report: {
      stock_metadata: {
        captured_at: '2026-11-01T14:30:00Z',
        timezone: 'America/Lima',
        scope: { kind: 'partial', warehouse: '' },
      },
    },
  };
  await page.route('**/preventivos/importaciones/excel**', (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (method !== 'GET') {
      writes.push(`${method} ${url.pathname}`);
      if (method === 'POST' && url.pathname === base) created = true;
      return route.abort();
    }
    if (url.searchParams.get('kind') === 'stock') {
      historyReads++;
      return route.fulfill({ json: { jobs: created ? [receiving] : [] } });
    }
    lookups.push(url.pathname);
    if (url.pathname.endsWith('/qa-recovered')) return route.fulfill({ json: receiving });
    return route.fulfill({ status: 404, json: { detail: 'Captura inexistente' } });
  });
  await page.goto('/app/datos/importaciones?tipo=stock');
  await expect(page.getByText('Sin capturas manuales.')).toBeVisible();
  await page.getByLabel('Excel de stock').setInputFiles({
    name: 'stock.xlsx',
    mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    buffer: Buffer.from('QA'),
  });
  await page.getByLabel('Fecha y hora real de captura').fill('2026-11-01T09:30');
  await page.getByRole('button', { name: 'Subir y revisar' }).click();
  await expect(page.getByText('No se confirmó el resultado.', { exact: false })).toBeVisible();
  const initialReads = historyReads;
  await page.getByRole('button', { name: 'Revisar estado e historial' }).click();
  await expect.poll(() => historyReads).toBeGreaterThan(initialReads);
  expect(lookups).toEqual([]);
  await page.getByRole('button', { name: /Pendiente de subir el archivo/ }).click();
  await expect(page.getByText('La captura está creada.', { exact: false })).toBeVisible();
  expect(lookups).toEqual([`${base}/qa-recovered`]);
  expect(writes).toEqual([`POST ${base}`]);
});

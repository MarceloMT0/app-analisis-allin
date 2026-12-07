import { test, expect, type Page } from './officeFixture';
import { readFile } from 'node:fs/promises';
import { documentCatalog } from '../src/analysisCardCatalog';
import { defaultTile } from '../src/analysisDashboardLayout';
import type { VisualRead } from '../src/ExtendedDashboardCard';

const calculation = '00000000-0000-4000-8000-000000000071';
const root = '/app/datos/panel?analysisCalculation=' + calculation;

async function fixture(
  page: Page,
  id: `doc_${string}`,
  geometry = { w: 12, h: 8 },
  sample?: Pick<VisualRead, 'rows' | 'x_unit' | 'unit'>,
) {
  const reads: URL[] = [],
    writes: string[] = [];
  await page.addInitScript(
    ({ tile }) =>
      localStorage.setItem(
        'allin.analysis.layout.v1',
        JSON.stringify({ version: 1, widgets: [tile] }),
      ),
    { tile: { ...defaultTile(id), ...geometry } },
  );
  await page.route('**/*', async (route) => {
    const req = route.request(),
      url = new URL(req.url()),
      path = url.pathname;
    if (!['GET', 'HEAD'].includes(req.method())) {
      writes.push(req.method());
      return route.abort();
    }
    if (path === '/analisis/panel/opciones')
      return route.fulfill({
        json: {
          calculation_id: calculation,
          batch_key: 'QA',
          min_date: '2025-01-01',
          max_date: '2026-10-28',
          families: ['VW'],
          padrones: [{ padron: '805', family: 'VW' }],
          systems: ['MOTOR'],
          conditions: ['NUEVO'],
          severities: ['Alta'],
          maintenance_types: ['MP1', 'MP2'],
          components: [{ component: 'FILTRO', system: 'MOTOR' }],
        },
      });
    if (path === '/preventivos/publicaciones/estado')
      return route.fulfill({
        json: {
          active: false,
          publications: { preventive_status: { calculation_id: calculation, status: 'updated' } },
        },
      });
    if (path === '/preventivos/publicaciones/cobertura')
      return route.fulfill({ json: { calculation_id: calculation } });
    if (path === '/analisis/panel/elemento') {
      reads.push(url);
      const offset = Number(url.searchParams.get('offset') || 0),
        spec = documentCatalog[id];
      return route.fulfill({
        json: {
          calculation_id: calculation,
          available: spec.domain !== 'grease',
          reason: spec.domain === 'grease' ? 'El ciclo de engrase aún no está publicado.' : null,
          value: 15,
          unit:
            spec.visual === 'histogram' ? 'observaciones' : spec.measure === 'cost' ? 'PEN' : 'km',
          x_unit: spec.visual === 'histogram' ? 'km' : undefined,
          total: spec.visual === 'table' ? 63 : 2,
          sample: 63,
          offset,
          limit: 25,
          warnings: [],
          priced: 60,
          unpriced: 3,
          context: 'Período seleccionado',
          cutoff: '2026-10-28',
          columns: [],
          rows:
            spec.visual === 'table'
              ? Array.from({ length: 25 }, (_, i) => ({
                  padron: String(offset + i),
                  date: '2026-10-01',
                  component: 'FILTRO',
                  cost: i === 0 ? null : i,
                  distance: 12000.248,
                  quantity: 6.5,
                }))
              : [
                  {
                    label: 'Grupo A',
                    date: '2026-10-01',
                    component: 'FILTRO',
                    padron: '805',
                    value: 15,
                    x: 4,
                    cumulative: 75,
                    low: spec.visual === 'histogram' ? 0.25 : 0,
                    q1: 5,
                    q3: 20,
                    high: spec.visual === 'histogram' ? 30.75 : 30,
                    n: 10,
                    series: [
                      { label: 'MOTOR', value: 15 },
                      { label: 'DIRECCIÓN', value: 4 },
                    ],
                  },
                  {
                    label: 'Grupo B',
                    date: '2026-10-02',
                    component: 'ACEITE',
                    padron: '806',
                    value: 5,
                    x: 10,
                    cumulative: 100,
                    low: 0,
                    q1: 3,
                    q3: 8,
                    high: 15,
                    n: 8,
                    series: [
                      { label: 'MOTOR', value: 5 },
                      { label: 'DIRECCIÓN', value: null },
                    ],
                  },
                ],
          ...sample,
        },
      });
    }
    if (path.startsWith('/analisis/') || path.startsWith('/preventivos/'))
      return route.fulfill({ json: {} });
    return route.fallback();
  });
  return { reads, writes };
}

test('signed scalar bars keep zero and distinguish negative values', async ({ page }) => {
  const visual = Object.values(documentCatalog).find(({ visual }) => visual === 'diverging')!;
  await fixture(page, visual.id as `doc_${string}`, undefined, {
    unit: 'km',
    rows: [
      { label: 'Negativo', value: -20 },
      { label: 'Neutro', value: 0 },
      { label: 'Positivo', value: 60 },
    ],
  });
  await page.goto(root);
  const bars = page.getByRole('group', { name: visual.title, exact: true });
  await expect(bars.locator('.dashboard-zero')).toHaveCount(3);
  await expect(bars.locator('.dashboard-simple-bar i').first()).toHaveCSS(
    'background-color',
    'rgb(180, 45, 28)',
  );
  await expect(bars.locator('.dashboard-simple-bar i').nth(1)).toHaveCSS('width', '0px');
});

test('the matrix keeps the first series value and distinguishes status strings from missing cells', async ({
  page,
}) => {
  const visual = Object.values(documentCatalog).find(({ visual }) => visual === 'matrix')!;
  await fixture(page, visual.id as `doc_${string}`, undefined, {
    unit: '%',
    rows: [
      {
        label: 'Primero',
        series: [
          { label: 'Motor', value: 0 },
          { label: 'Motor', value: 80 },
          { label: 'Dirección', value: 'Vencido' },
        ],
      },
      {
        label: 'Después',
        series: [
          { label: 'Dirección', value: 'Proximo' },
          { label: 'Caja', value: 'Vigente' },
        ],
      },
    ],
  });
  await page.goto(root);
  const matrix = page.getByRole('table', { name: visual.title, exact: true });
  await expect(
    matrix
      .getByRole('row', { name: /Primero/ })
      .getByRole('cell')
      .first(),
  ).toContainText('0');
  await expect(matrix.getByRole('cell', { name: 'Vencido', exact: true })).toHaveCSS(
    'background-color',
    'rgb(251, 230, 226)',
  );
  await expect(matrix.getByRole('cell', { name: 'Proximo', exact: true })).toHaveCSS(
    'background-color',
    'rgb(255, 240, 220)',
  );
  await expect(matrix.getByRole('cell', { name: 'Vigente', exact: true })).toHaveCSS(
    'background-color',
    'rgb(238, 243, 237)',
  );
  await expect(
    matrix
      .getByRole('row', { name: /Después/ })
      .getByRole('cell')
      .first(),
  ).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
});

test('a date scatter exposes its selected point through pointer and keyboard', async ({ page }) => {
  const visual = Object.values(documentCatalog).find(({ visual }) => visual === 'scatter')!;
  await fixture(page, visual.id as `doc_${string}`, undefined, {
    unit: 'km',
    x_unit: 'fecha',
    rows: [
      {
        label: 'Punto inicial',
        value: 25,
        x: '2026-05-01',
        cumulative: 20,
        series: [{ label: 'MOTOR', value: 4 }],
      },
      { label: 'Punto final', value: 37, x: '2026-09-01' },
      { label: 'Fecha no evaluable', value: 16, x: '?' },
      { label: 'Sin valor', value: null, x: '2026-09-01' },
    ],
  });
  await page.goto(root);
  const figure = page.getByRole('figure', { name: visual.title, exact: true });
  const first = figure.getByRole('button', { name: /Punto inicial/ });
  const last = figure.getByRole('button', { name: /Punto final/ });
  await expect(figure.getByRole('button')).toHaveCount(2);
  await first.focus();
  await first.press('Enter');
  await expect(figure.getByRole('status')).toContainText('Acumulado: 20 %');
  await expect(figure.getByRole('status')).toContainText('X: 2026-05-01');
  await expect(figure.getByRole('status')).toContainText('MOTOR: 4');
  await last.hover();
  await expect(figure.getByRole('status')).toContainText('Punto final');
  await expect(figure.getByRole('status')).not.toContainText('Acumulado');
});

for (const visual of [
  'bars',
  'grouped',
  'stacked',
  'pareto',
  'matrix',
  'histogram',
  'box',
  'scatter',
  'waterfall',
  'timeline',
  'calendar',
  'line',
  'columns',
  'coverage',
  'diverging',
]) {
  test('advanced visual: ' + visual, async ({ page }) => {
    const id = Object.values(documentCatalog).find(
      (c) => c.visual === visual && !['grease', 'overhaul', 'historical_demand'].includes(c.domain),
    )!.id as `doc_${string}`;
    const errors: string[] = [];
    page.on('pageerror', (error) => errors.push(String(error)));
    const { reads, writes } = await fixture(page, id);
    await page.goto(root);
    const card = page.locator(`[data-widget="${id}"]`);
    await expect(card.getByRole('button', { name: 'Ver datos', exact: true })).toBeVisible();
    if (visual === 'histogram') await expect(card).toContainText('0–31 km');
    await expect.poll(() => reads.length).toBe(1);
    expect(reads[0].searchParams.get('calculation_id')).toBe(calculation);
    await card.getByRole('button', { name: 'Ver datos', exact: true }).click();
    await expect(page.getByRole('dialog').getByRole('table')).toBeVisible();
    await page.keyboard.press('Escape');
    for (const width of [1024, 390, 320]) {
      await page.setViewportSize({ width, height: 900 });
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), {
          message: `${visual} at ${width}px`,
        })
        .toBe(true);
    }
    expect(errors).toEqual([]);
    expect(writes).toEqual([]);
  });
}

test('table pages, local wildcard searches and persisted query are independent of layout', async ({
  page,
}) => {
  const id = Object.values(documentCatalog).find(
    (c) => c.domain === 'outputs' && c.visual === 'table' && !c.dimension,
  )!.id as `doc_${string}`;
  const { reads, writes } = await fixture(page, id);
  await page.goto(root);
  const card = page.locator(`[data-widget="${id}"]`);
  await expect(card).toContainText('12,000');
  await expect(card).not.toContainText('12,000.248');
  await expect(card).toContainText('6.5');
  await card.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(card).toContainText('26–50 de 63');
  await expect.poll(() => reads.at(-1)?.searchParams.get('offset')).toBe('25');
  await page.reload();
  await expect(card).toContainText('26–50 de 63');
  await card.getByRole('button', { name: /Filtros de/ }).click();
  await page.getByRole('searchbox', { name: 'Buscar en esta tarjeta', exact: true }).fill('*filt*');
  await expect.poll(() => reads.at(-1)?.searchParams.get('query')).toBe('*filt*');
  await page.getByRole('searchbox', { name: 'Producto o código', exact: true }).fill('QA*.N');
  await expect.poll(() => reads.at(-1)?.searchParams.get('code')).toBe('QA*.N');
  expect(reads.at(-1)?.searchParams.get('query')).toBe('*filt*');
  expect(writes).toEqual([]);
});

test('card tables and CSV reuse decimal formatters across each displayed page', async ({
  page,
}) => {
  const id = 'doc_01_movements';
  await fixture(page, id);
  await page.addInitScript(() => {
    Intl.NumberFormat = new Proxy(Intl.NumberFormat, {
      construct(target, args, newTarget) {
        if (args[0] === 'es-PE' && args[1]?.maximumFractionDigits === 2)
          performance.mark('allin-decimal-formatter');
        return Reflect.construct(target, args, newTarget);
      },
    });
  });
  await page.goto(root, { waitUntil: 'domcontentloaded' });
  const card = page.locator(`[data-widget=${id}]`);
  await expect(card).toContainText('12,000');
  const countFormatters = () =>
    page.evaluate(() => performance.getEntriesByName('allin-decimal-formatter').length);
  const initialAllocations = await countFormatters();
  await card.getByRole('button', { name: 'Ver datos', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('table')).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    dialog.getByRole('button', { name: 'Descargar esta página CSV', exact: true }).click(),
  ]);
  const csv = await readFile((await download.path())!, 'utf8');
  expect(csv.charCodeAt(0)).toBe(0xfeff);
  expect(csv).toContain('"Padrón","Fecha","Componente","Costo conocido","Recorrido km","Cantidad"');
  expect(csv).toContain('"0","2026-10-01","FILTRO","Sin precio","12,000","6.5"');
  expect(csv.trim().split('\r\n')).toHaveLength(26);
  const allocations = await countFormatters();
  await test.info().attach('Decimal formatter allocations', {
    body: JSON.stringify({ initialAllocations, allocations }),
    contentType: 'application/json',
  });
  expect(allocations).toBe(initialAllocations);
});

test('non-migrated data never appear as a zero', async ({ page }) => {
  const id = Object.values(documentCatalog).find((c) => c.domain === 'grease')!
    .id as `doc_${string}`;
  await fixture(page, id);
  await page.goto(root);
  const card = page.locator(`[data-widget="${id}"]`);
  await expect(card).toContainText('El ciclo de engrase aún no está publicado');
  await expect(card.locator('.dashboard-kpi')).toHaveCount(0);
});

test('historical-demand scope, paging and nested evidence preserve the pinned consultation', async ({
  page,
}) => {
  const id = 'doc_13_product';
  const { reads, writes } = await fixture(page, id, { w: 6, h: 5 });
  const componentScope = JSON.stringify(['FILTRO', 'MOTOR']);
  const filters = {
    componentScope,
    origin: 'flota',
    query: 'FILTRO*',
    code: 'QA.N',
    workOrder: 'OT-1',
    unit: 'UN',
  };
  await page.goto(
    root +
      '&' +
      new URLSearchParams({ family: 'VW', cardFilters: JSON.stringify({ [id]: filters }) }),
  );
  const card = page.locator(`[data-widget=${id}]`);
  await expect(card).toContainText('respaldo 12/24 meses');
  await card.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(card).toContainText('26–50 de 63');
  await card.getByRole('button', { name: 'Ver datos', exact: true }).click();
  const openEvidence = page.getByRole('button', { name: 'Ver eventos de respaldo', exact: true });
  await openEvidence.click();
  const evidence = page.getByRole('dialog', { name: 'Eventos del respaldo histórico' });
  await expect(evidence.getByRole('table')).toBeVisible();
  await expect.poll(() => reads.at(-1)?.searchParams.get('evidence')).toBe('true');
  const request = reads.at(-1)!.searchParams;
  expect(request.get('calculation_id')).toBe(calculation);
  expect(request.get('component_scope')).toBe(componentScope);
  expect(request.get('family')).toBe('VW');
  for (const field of ['origin', 'query', 'code', 'work_order', 'unit'])
    expect(request.has(field)).toBe(false);
  await evidence.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect.poll(() => reads.at(-1)?.searchParams.get('offset')).toBe('25');
  await page.keyboard.press('Escape');
  await expect(evidence).not.toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Producto nuevo y precio' })).toBeVisible();
  await expect(openEvidence).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(card).toContainText('26–50 de 63');
  expect(writes).toEqual([]);
});

test('a historical indicator keeps its value and details reachable in a saved two-row tile', async ({
  page,
}) => {
  const id = 'doc_13_events';
  await fixture(page, id, { w: 4, h: 2 });
  await page.goto(root);
  const card = page.locator(`[data-widget=${id}]`);
  const value = card.locator('.dashboard-kpi strong');
  await expect(value).toHaveText('15');
  const visible = await value.evaluate((node) => {
    const bounds = node.getBoundingClientRect();
    const viewport = node.closest('.dashboard-card-content')!.getBoundingClientRect();
    return {
      top: bounds.top,
      bottom: bounds.bottom,
      viewportTop: viewport.top,
      viewportBottom: viewport.bottom,
    };
  });
  expect(visible.bottom, JSON.stringify(visible)).toBeLessThanOrEqual(visible.viewportBottom + 1);
  expect(visible.top).toBeGreaterThanOrEqual(visible.viewportTop - 1);
  await card.getByRole('button', { name: 'Ver datos', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Eventos históricos válidos' })).toBeVisible();
});

test('historical rates offer an explicit backing unit even when product options omit it', async ({
  page,
}) => {
  const id = 'doc_13_rate';
  const { reads, writes } = await fixture(page, id);
  await page.goto(root);
  const card = page.locator(`[data-widget=${id}]`);
  await card.getByRole('button', { name: /Filtros de/ }).click();
  await page.getByRole('combobox', { name: 'Unidad del respaldo', exact: true }).selectOption('L');
  await expect.poll(() => reads.at(-1)?.searchParams.get('unit')).toBe('L');
  expect(reads.at(-1)?.searchParams.get('calculation_id')).toBe(calculation);
  expect(writes).toEqual([]);
});

test('projection filters preserve an exact blank unit omitted from the published options', async ({
  page,
}) => {
  const id = 'doc_13_rate';
  const { reads, writes } = await fixture(page, id);
  const cardFilters = new URLSearchParams({ cardFilters: JSON.stringify({ [id]: { unit: '' } }) });
  await page.goto(`${root}&${cardFilters}`, { waitUntil: 'domcontentloaded' });
  await expect.poll(() => reads.at(-1)?.searchParams.get('unit')).toBe('');

  const card = page.locator(`[data-widget=${id}]`);
  await card.getByRole('button', { name: /Filtros de/ }).click();
  const unit = page.getByRole('combobox', { name: 'Unidad del respaldo', exact: true });
  await expect(unit.locator('option:checked')).toHaveText('Sin unidad');
  await unit.selectOption('GLN');
  await expect.poll(() => reads.at(-1)?.searchParams.get('unit')).toBe('GLN');
  await unit.selectOption({ label: 'Todas las unidades' });
  await expect.poll(() => reads.at(-1)?.searchParams.has('unit')).toBe(false);
  expect(writes).toEqual([]);
});

test('card filters display and clear an exact blank system restored from an old link', async ({
  page,
}) => {
  const id = 'doc_13_rate';
  const { reads } = await fixture(page, id);
  const cardFilters = JSON.stringify({ [id]: { system: '' } });
  await page.goto(`${root}&${new URLSearchParams({ cardFilters })}`, {
    waitUntil: 'domcontentloaded',
  });
  await expect.poll(() => reads.at(-1)?.searchParams.get('system')).toBe('');
  await page
    .locator(`[data-widget=${id}]`)
    .getByRole('button', { name: /Filtros de/ })
    .click();
  const system = page.getByRole('combobox', { name: 'Sistema', exact: true });
  await expect(system.locator('option:checked')).toHaveText('Sin sistema');
  await system.selectOption('MOTOR');
  await expect.poll(() => reads.at(-1)?.searchParams.get('system')).toBe('MOTOR');
  await system.selectOption({ label: 'Todos los sistemas' });
  await expect.poll(() => reads.at(-1)?.searchParams.has('system')).toBe(false);
});

test('maintenance and ranking fields preserve the old selection and query their own fields', async ({
  page,
}) => {
  const id = 'doc_08_rate_family';
  const { reads } = await fixture(page, id);
  const cardFilters = JSON.stringify({ [id]: { maintenance: 'MP6' } });
  await page.goto(`${root}&${new URLSearchParams({ cardFilters })}`, {
    waitUntil: 'domcontentloaded',
  });
  await page
    .locator(`[data-widget=${id}]`)
    .getByRole('button', { name: /Filtros de/ })
    .click();
  const dialog = page.getByRole('dialog');
  const maintenance = dialog.getByRole('combobox', { name: 'Tipo de MP', exact: true });
  await expect(maintenance).toHaveValue('MP6');
  await maintenance.selectOption('MP2');
  await expect.poll(() => reads.at(-1)?.searchParams.get('maintenance')).toBe('MP2');
  await maintenance.selectOption({ label: 'Todos los MP' });
  await expect.poll(() => reads.at(-1)?.searchParams.has('maintenance')).toBe(false);
  await dialog
    .getByRole('combobox', { name: 'Grupos del ranking', exact: true })
    .selectOption('20');
  await expect.poll(() => reads.at(-1)?.searchParams.get('top')).toBe('20');
  await dialog.getByRole('searchbox', { name: 'Orden de trabajo', exact: true }).fill('OT*21');
  await expect.poll(() => reads.at(-1)?.searchParams.get('work_order')).toBe('OT*21');
});

test('case selection resets pagination after the case scope changes and keeps the exact selection', async ({
  page,
}) => {
  const id = 'doc_10_cases_padron';
  await fixture(page, id);
  const reads: URLSearchParams[] = [];
  await page.route('**/analisis/salidas-repetidas?**', (route) => {
    const params = new URL(route.request().url()).searchParams;
    reads.push(params);
    const narrowed = params.has('severity');
    const offset = Number(params.get('offset') ?? 0);
    const items =
      offset > 0 && narrowed
        ? []
        : [
            {
              id: offset + 1,
              component: 'FILTRO',
              padron: '805',
              end_date: '2026-10-25',
              severity: 'Alta',
            },
          ];
    return route.fulfill({ json: { total: narrowed ? 1 : 51, items } });
  });
  const cardFilters = JSON.stringify({ [id]: { caseId: 44, system: '' } });
  await page.goto(`${root}&${new URLSearchParams({ family: 'VW', padron: '805', cardFilters })}`, {
    waitUntil: 'domcontentloaded',
  });
  await page
    .locator(`[data-widget=${id}]`)
    .getByRole('button', { name: /Filtros de/ })
    .click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Caso 44', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Más casos', exact: true }).click();
  await expect(dialog).toContainText('51–51 de 51');
  await dialog.getByRole('button', { name: 'Severidad', exact: true }).click();
  await dialog.getByRole('checkbox', { name: 'Alta', exact: true }).check();
  await dialog.getByRole('searchbox', { name: 'Buscar opciones de Severidad' }).press('Escape');
  await expect
    .poll(() => Object.fromEntries(reads.at(-1) ?? []))
    .toMatchObject({
      calculation_id: calculation,
      family: 'VW',
      padron: '805',
      system: '',
      offset: '0',
      severity: 'Alta',
      include_events: 'false',
    });
  await expect(dialog).toContainText('1–1 de 1');
  await expect(dialog.getByText('Caso 44', { exact: true })).toBeVisible();
  await dialog
    .getByRole('searchbox', { name: 'Buscar caso por componente o padrón' })
    .fill('*filtro*');
  await expect.poll(() => reads.at(-1)?.get('query')).toBe('*filtro*');
  expect(reads.at(-1)?.get('offset')).toBe('0');
});

// Count real scroll surfaces, not elements which only have overflow styling.
const verticalScrollers = (element: HTMLElement) =>
  [...element.querySelectorAll<HTMLElement>('*')]
    .filter(
      (node) =>
        ['auto', 'scroll'].includes(getComputedStyle(node).overflowY) &&
        node.scrollHeight > node.clientHeight + 1,
    )
    .map((node) => node.className);

test('one table viewport keeps every row reachable and header/paging fixed, including the dialog', async ({
  page,
}) => {
  const id = 'doc_06_identity';
  const { reads, writes } = await fixture(page, id, { w: 6, h: 5 });
  await page.goto(root);
  const card = page.locator(`[data-widget=${id}]`);
  const viewport = card.getByRole('region', { name: 'Contenido de Identificación del bus' });
  const next = card.getByRole('button', { name: 'Siguiente', exact: true });
  await expect(next).toBeVisible();
  await expect(card.getByRole('row')).toHaveCount(26);
  await expect.poll(() => card.evaluate(verticalScrollers)).toEqual(['dashboard-card-content']);
  await expect(card).not.toHaveClass(/is-new/);
  const headingBefore = await card.locator('article > header').boundingBox();
  const footerBefore = await card.locator('.dashboard-card-bottom').boundingBox();
  await viewport.focus();
  await page.keyboard.press('Control+End');
  await expect.poll(() => viewport.evaluate((node) => node.scrollTop)).toBeGreaterThan(0);
  const headingAfter = await card.locator('article > header').boundingBox();
  const footerAfter = await card.locator('.dashboard-card-bottom').boundingBox();
  expect(headingAfter?.y).toBeCloseTo(headingBefore!.y, 0);
  expect(footerAfter?.y).toBeCloseTo(footerBefore!.y, 0);
  await next.click();
  await expect(card).toContainText('26–50 de 63');
  await expect.poll(() => reads.at(-1)?.searchParams.get('offset')).toBe('25');
  await card.getByRole('button', { name: 'Ver datos', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect.poll(() => dialog.evaluate(verticalScrollers)).toEqual(['dashboard-dialog-content']);
  await dialog.getByRole('region', { name: 'Datos de Identificación del bus' }).focus();
  await page.keyboard.press('Control+End');
  await dialog.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(dialog).toContainText('51–63 de 63');
  await page.keyboard.press('Escape');
  expect(writes).toEqual([]);
});

for (const visual of ['table', 'matrix', 'bars', 'timeline']) {
  test(`one scroll owner for ${visual} after resize and on mobile`, async ({ page }) => {
    const id = Object.values(documentCatalog).find(
      (c) => c.visual === visual && c.domain === (visual === 'matrix' ? 'parts' : 'outputs'),
    )!.id as `doc_${string}`;
    const { writes } = await fixture(page, id, { w: 6, h: 4 });
    // Populate long bodies to expose the nested-scroll regression in each visual.
    await page.route('**/analisis/panel/elemento?*', (route) =>
      route.fulfill({
        json: {
          calculation_id: calculation,
          available: true,
          value: null,
          unit: '',
          total: 25,
          sample: 25,
          columns: [],
          offset: 0,
          limit: 25,
          warnings: [],
          priced: 0,
          unpriced: 0,
          context: 'QA',
          cutoff: '2026-10-28',
          rows: Array.from({ length: 25 }, (_, i) => ({
            label: 'Componente ' + i,
            value: i + 1,
            date: '2026-10-01',
            padron: String(i),
            description: 'Descripción del producto ' + i,
            family: 'Familia ' + i,
            series: Array.from({ length: 12 }, (_, j) => ({ label: 'Sistema ' + j, value: i + j })),
          })),
        },
      }),
    );
    await page.goto(root);
    const card = page.locator(`[data-widget=${id}]`);
    await expect(card.getByRole('button', { name: 'Ver datos', exact: true })).toBeVisible();
    for (const width of [1440, 1024, 390, 320]) {
      await page.setViewportSize({ width, height: 950 });
      await expect.poll(() => card.evaluate(verticalScrollers)).toEqual(['dashboard-card-content']);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      ).toBe(true);
    }
    await page.setViewportSize({ width: 1440, height: 950 });
    await page.getByRole('button', { name: 'Editar distribución', exact: true }).click();
    const resize = card.getByRole('button', { name: /Cambiar tamaño/ });
    await resize.focus();
    await resize.press('ArrowDown');
    await expect.poll(() => card.evaluate(verticalScrollers)).toEqual(['dashboard-card-content']);
    expect(writes).toEqual([]);
  });
}

import { test, expect } from './officeFixture';
import {
  containerType,
  containerTypes,
  chartFamily,
  replaceContainer,
  transferFilters,
} from '../src/analysisContainers';
import {
  kinds,
  catalog,
  documentCatalog,
  parseCardFilters,
  type Kind,
} from '../src/analysisCardCatalog';
import { initial, parseLayout, collides } from '../src/analysisDashboardLayout';
import { dashboardView, dashboardViews } from '../src/analysisDashboardViews';
import { unavailableDomain } from '../src/analysisCardCatalog';
import { containerChoiceDescription } from '../src/analysisContainerChoices';
import descriptions from '../src/analysisContainerDescriptions.json' with { type: 'json' };

test('every catalog option has a short explanation', () => {
  expect(Object.keys(descriptions).sort()).toEqual([...kinds].sort());
  for (const id of kinds) {
    const explanation = containerChoiceDescription(id);
    expect(explanation.trim(), id).not.toBe('');
    expect(explanation, id).not.toBe(catalog[id].title);
  }
});

test('all contents have one of four container types and v1 geometry is preserved on replacement', () => {
  expect(Object.keys(containerTypes)).toHaveLength(4);
  expect(new Set(kinds.map(containerType)).size).toBe(4);
  const layout = initial.map((t) => ({ ...t, y: t.y + 3 }));
  const next = replaceContainer(layout, 'outputs', 'buses');
  expect(replaceContainer(layout, 'outputs', 'outputs')).toBe(layout);
  expect(() => replaceContainer(layout, 'buses', 'outputs')).toThrow(/no encontrado/);
  expect(() => replaceContainer(layout, 'outputs', 'doc_missing')).toThrow(/no encontrado/);
  expect(next[0]).toEqual({ ...layout[0], id: 'buses' });
  expect(next.slice(1)).toEqual(layout.slice(1));
  expect(parseLayout(JSON.stringify({ version: 1, widgets: next }))).toEqual(next);
  expect(() => replaceContainer(layout, 'outputs', 'cost')).toThrow(/visible/);
  expect(() => replaceContainer(layout, 'outputs', 'doc_06_identity')).toThrow(/Cambiar tipo/);
  const table = replaceContainer(layout, 'outputs', 'doc_06_identity', true);
  expect(table[0].w).toBeGreaterThanOrEqual(4);
  expect(table[0].h).toBeGreaterThanOrEqual(3);
  expect(table[0].y).toBe(layout[0].y);
  expect(table.some((a) => table.some((b) => collides(a, b)))).toBe(false);
  expect(parseLayout(JSON.stringify({ version: 1, widgets: table }))).toEqual(table);
  const edge = replaceContainer([{ ...layout[0], x: 9, w: 3 }], 'outputs', 'doc_06_identity', true);
  expect(edge[0]).toMatchObject({ x: 8, w: 4 });
});

test('native and document-defined visuals keep their container types and chart families', () => {
  expect(containerType('outputs')).toBe('indicator');
  expect(containerType('components')).toBe('chart');
  expect(chartFamily('components')).toBe('Comparación');
  expect(chartFamily('evolution')).toBe('Evolución');
  expect(chartFamily('parts')).toBe('Composición y cobertura');

  for (const [visual, type, family] of [
    ['table', 'table', 'Comparación'],
    ['matrix', 'table', 'Comparación'],
    ['timeline', 'timeline', 'Comparación'],
    ['calendar', 'timeline', 'Comparación'],
    ['columns', 'chart', 'Evolución'],
    ['histogram', 'chart', 'Distribución'],
    ['box', 'chart', 'Distribución'],
    ['scatter', 'chart', 'Relación'],
    ['coverage', 'chart', 'Composición y cobertura'],
  ] as const) {
    const example = Object.values(documentCatalog).find((card) => card.visual === visual);
    expect(example, visual).toBeDefined();
    expect(containerType(example!.id as Kind), visual).toBe(type);
    expect(chartFamily(example!.id as Kind), visual).toBe(family);
  }
});

test('saved dashboard layouts reject invalid shapes and geometry with a consistent error', () => {
  const saved = (widgets: unknown[]) => JSON.stringify({ version: 1, widgets });
  const first = initial[0];
  for (const invalid of [
    'null',
    '[]',
    '{"version":2,"widgets":[]}',
    saved(Array.from({ length: kinds.length + 1 }, () => first)),
    saved([null]),
    saved([{ ...first, unknown: true }]),
    saved([{ ...first, id: 'missing' }]),
    saved([{ ...first, y: -1 }]),
    saved([{ ...first, y: 0.5 }]),
    saved([{ ...first, y: kinds.length * 10 + 1 }]),
    saved([{ ...first, w: 2 }]),
    saved([{ ...first, h: 1 }]),
    saved([{ ...first, h: 11 }]),
    saved([{ ...first, x: -1 }]),
    saved([{ ...first, x: 11 }]),
    saved([first, { ...first, x: 8 }]),
    saved([first, { ...first, id: initial[1].id }]),
  ]) {
    expect(() => parseLayout(invalid), invalid).toThrow('Distribución inválida');
  }
  const defaults = parseLayout(null);
  expect(defaults).toEqual(initial);
  expect(defaults[0]).not.toBe(initial[0]);
  const boundary = { ...first, x: 9, w: 3, y: kinds.length * 10, h: 10 };
  expect(parseLayout(saved([boundary]))).toEqual([boundary]);
});

test('compatible filters retain exact scope, reset pages and reject semantic reinterpretation', () => {
  const input = {
    componentScope: '["FILTRO",""]',
    system: '',
    condition: 'NUEVO',
    query: '*aceite*',
    offset: 50,
    top: 10,
  };
  const same = transferFilters('doc_01_movements', 'doc_02_movements', input);
  const { top: _top, ...supported } = input;
  expect(same.filter).toEqual({ ...supported, offset: 0 });
  expect(same.removed).toEqual(['Top N']);
  const fleet = transferFilters('doc_01_movements', 'doc_06_identity', input);
  expect(
    transferFilters('doc_01_movements', 'doc_06_identity', { code: '*A.N*', workOrder: '*12*' })
      .filter,
  ).toEqual({});
  expect(fleet.filter.componentScope).toBeUndefined();
  expect(fleet.filter.condition).toBeUndefined();
  expect(fleet.removed).toContain('Componente');
  expect(
    transferFilters('doc_13_rate', 'doc_13_product', { unit: 'L' }).filter.unit,
  ).toBeUndefined();
  const preventive = kinds.find((id) => catalog[id].domain === 'preventive')!;
  const parts = kinds.find((id) => catalog[id].domain === 'parts')!;
  expect(transferFilters(preventive, parts, { states: ['vencido'] }).filter.states).toBeUndefined();
  const caseFilters = { caseTypes: ['REPETICIÓN'], severities: ['Alta'] };
  expect(transferFilters('repeated', 'doc_10_cases_padron', caseFilters).filter).toEqual({
    ...caseFilters,
    offset: 0,
  });
  expect(
    transferFilters('doc_10_cases_padron', 'doc_11_cases_padron', { ...caseFilters, caseId: 3 })
      .removed,
  ).toEqual(['Tipo de caso', 'Severidad', 'Caso seleccionado']);
  expect(() => parseCardFilters(JSON.stringify({ doc_06_identity: fleet.filter }))).not.toThrow();
});

const calculation = '00000000-0000-4000-8000-000000000091';
const root = '/app/datos/panel?analysisCalculation=' + calculation;
const storage = 'allin.analysis.layout.v1';
async function fixture(page: import('@playwright/test').Page, layout = initial) {
  const reads: URL[] = [],
    writes: string[] = [];
  await page.addInitScript(
    ({ key, widgets }) => {
      if (!localStorage.getItem(key))
        localStorage.setItem(key, JSON.stringify({ version: 1, widgets }));
    },
    { key: storage, widgets: layout },
  );
  await page.route('**/*', async (route) => {
    const request = route.request(),
      url = new URL(request.url());
    if (!['GET', 'HEAD'].includes(request.method())) {
      writes.push(request.method());
      return route.abort();
    }
    if (url.pathname.startsWith('/analisis/panel')) {
      reads.push(url);
      if (url.pathname.endsWith('/opciones'))
        return route.fulfill({
          json: {
            calculation_id: calculation,
            batch_key: 'QA',
            min_date: '2025-01-01',
            max_date: '2026-10-28',
            families: ['VW'],
            padrones: [{ padron: '805', family: 'VW' }],
            components: [{ component: 'FILTRO', system: '' }],
            systems: [''],
            conditions: ['NUEVO', 'REPARADO'],
            projection_units: ['UN'],
          },
        });
      if (url.pathname.endsWith('/elemento'))
        return route.fulfill({
          json: {
            calculation_id: calculation,
            available: true,
            value: 8,
            unit: '',
            rows: [
              {
                padron: '805',
                component: 'FILTRO',
                date: '2026-10-01',
                label: 'FILTRO',
                value: 8,
                x: 20,
              },
            ],
            columns: ['padron', 'component'],
            total: 1,
            sample: 1,
            warnings: [],
            offset: 0,
            limit: 25,
            priced: 0,
            unpriced: 0,
            context: 'QA',
            cutoff: '2026-10-28',
          },
        });
      if (url.pathname.endsWith('/tarjeta'))
        return route.fulfill({
          json: {
            value: 8,
            attention: 5,
            unresolved: 2,
            cost: 12,
            unpriced: 1,
            context: 'Publicación de prueba',
            rows: [],
          },
        });
      if (url.pathname.endsWith('/ranking'))
        return route.fulfill({
          json: {
            groups: [
              {
                label: 'FILTRO',
                component: 'FILTRO',
                system: '',
                padron: '805',
                family: 'VW',
                movement_count: 8,
                known_cost: 0,
                unpriced_movements: 1,
                priced_movements: 7,
              },
            ],
            total: 1,
          },
        });
      if (url.pathname.endsWith('/resumen'))
        return route.fulfill({
          json: {
            outputs: 8,
            buses: 2,
            codes: 3,
            orders: 3,
            components: 2,
            known_cost: 0,
            unpriced_movements: 1,
            priced_movements: 7,
            monthly: [],
            kpis: { outputs: 8, estimated_cost: 0, unpriced_outputs: 1, priced_outputs: 7 },
            evolution: [],
            details: { buses: 2, codes: 3, orders: 3, components: 2 },
          },
        });
    }
    if (url.pathname === '/analisis/salidas-repetidas')
      return route.fulfill({ json: { total: 0, cases: [], items: [] } });
    if (url.pathname === '/preventivos/publicaciones/estado')
      return route.fulfill({
        json: {
          active: false,
          publications: { preventive_status: { calculation_id: calculation, status: 'updated' } },
        },
      });
    if (url.pathname.startsWith('/preventivos/') || url.pathname.startsWith('/system/'))
      return route.fulfill({ json: {} });
    return route.fallback();
  });
  return { reads, writes };
}
const choose = async (page: import('@playwright/test').Page, name: string) => {
  await page.getByRole('searchbox', { name: 'Buscar contenido' }).fill(name);
  await page
    .locator('.container-content-option')
    .filter({ has: page.getByText(name, { exact: true }) })
    .click();
};

test('the card case picker offers only cases from selected sites and an exact empty system', async ({
  page,
}) => {
  const id = 'doc_10_cases_padron';
  await fixture(page, [{ ...initial[0], id, w: 5, h: 4 }]);
  const scopes: { site: string[]; system: string | null }[] = [];
  await page.route('**/analisis/salidas-repetidas?**', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const site = params.getAll('site');
    const system = params.get('system');
    scopes.push({ site, system });
    const scoped = site.join(',') === 'COGORNO,CANTA' && system === '';
    return route.fulfill({
      json: {
        total: 1,
        items: [
          {
            id: scoped ? 41 : 42,
            component: scoped ? 'FILTRO CON ALCANCE' : 'FILTRO FUERA DEL ALCANCE',
            padron: '805',
            end_date: '2026-05-03',
            severity: 'Alta',
          },
        ],
      },
    });
  });
  const params = new URLSearchParams({ cardFilters: JSON.stringify({ [id]: { system: '' } }) });
  params.append('site', 'COGORNO');
  params.append('site', 'CANTA');
  await page.goto(`${root}&${params}`);
  await page.getByRole('button', { name: `Filtros de ${catalog[id].title}`, exact: true }).click();
  await expect.poll(() => scopes.at(-1)).toEqual({ site: ['COGORNO', 'CANTA'], system: '' });
  await page.getByRole('combobox', { name: 'Caso seleccionado', exact: true }).click();
  await expect(page.getByRole('option', { name: /FILTRO CON ALCANCE/ })).toBeVisible();
  await expect(page.getByRole('option', { name: /FILTRO FUERA DEL ALCANCE/ })).toHaveCount(0);
});

test('replace an indicator directly, preserving geometry, global filters, local filters and focus', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  const filters = { outputs: { componentScope: '["FILTRO",""]', system: '', condition: 'NUEVO' } };
  await page.goto(
    root + '&family=VW&padron=805&cardFilters=' + encodeURIComponent(JSON.stringify(filters)),
  );
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Cambiar contenido', exact: true });
  await expect(dialog).toContainText('Indicadores');
  await choose(page, 'Buses con salidas');
  await expect(dialog).toContainText('Se conservan: Componente, Sistema, Condición');
  await dialog.getByRole('button', { name: 'Aplicar contenido', exact: true }).click();
  await expect(page.locator('[data-widget=buses]')).toBeVisible();
  const saved = await page.evaluate((key) => JSON.parse(localStorage.getItem(key)!), storage);
  expect(saved.widgets[0]).toEqual({ ...initial[0], id: 'buses' });
  expect(saved.widgets.slice(1)).toEqual(initial.slice(1));
  const params = new URL(page.url()).searchParams;
  expect(params.getAll('family')).toEqual(['VW']);
  expect(params.getAll('padron')).toEqual(['805']);
  expect(params.get('analysisCalculation')).toBe(calculation);
  const locals = JSON.parse(params.get('cardFilters')!);
  expect(locals.buses).toEqual(filters.outputs);
  expect(locals.outputs).toBeUndefined();
  await expect(
    page.getByRole('button', { name: 'Cambiar contenido de Buses con salidas', exact: true }),
  ).toBeFocused();
  expect(writes).toEqual([]);
});

test('saving a replaced draft commits compatible filters together and supports subsequent edits', async ({
  page,
}) => {
  await fixture(page, [{ ...initial[0], h: 4 }]);
  await page.goto(
    root +
      '&cardFilters=' +
      encodeURIComponent(
        JSON.stringify({ outputs: { condition: 'NUEVO', componentScope: '["FILTRO",""]' } }),
      ),
  );
  await page.getByRole('button', { name: 'Editar distribución', exact: true }).click();
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  await choose(page, 'Buses con salidas');
  await page.getByRole('button', { name: 'Aplicar contenido', exact: true }).click();
  await page.getByRole('button', { name: 'Filtros de Buses con salidas', exact: true }).click();
  await page.getByRole('combobox', { name: 'Condición', exact: true }).selectOption('REPARADO');
  await page.getByRole('button', { name: 'Listo', exact: true }).click();
  expect(JSON.parse(new URL(page.url()).searchParams.get('cardFilters')!).outputs.condition).toBe(
    'NUEVO',
  );
  await page.getByRole('button', { name: 'Guardar distribución', exact: true }).click();
  const filters = JSON.parse(new URL(page.url()).searchParams.get('cardFilters')!);
  expect(filters.buses.condition).toBe('REPARADO');
  expect(filters.buses.componentScope).toBe('["FILTRO",""]');
  expect(filters.outputs).toBeUndefined();
  await page.reload();
  await expect(page.locator('[data-widget=buses]')).toBeVisible();
});

test('canceling customization restores filters of existing cards', async ({ page }) => {
  await fixture(page, [initial[0]]);
  const savedFilters = JSON.stringify({ outputs: { condition: 'NUEVO' } });
  await page.goto(root + '&cardFilters=' + encodeURIComponent(savedFilters));
  await page.getByRole('button', { name: 'Editar distribución', exact: true }).click();
  await page.getByRole('button', { name: 'Quitar todos los filtros locales' }).click();
  await expect(page.getByText('Hay filtros en 1 tarjetas')).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get('cardFilters')).toBe(savedFilters);
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await page.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await page.getByRole('button', { name: 'Filtros de Movimientos', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Condición', exact: true })).toHaveValue('NUEVO');
});

test('adding a typed container only fetches selected content after applying it', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page, []);
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await page.getByRole('button', { name: 'Añadir contenido', exact: true }).click();
  await page.getByRole('button', { name: /^Tablas y matrices/ }).click();
  await choose(page, 'Identificación del bus');
  const preview = page.getByRole('figure', { name: /Vista previa/ });
  await expect(preview.getByRole('table')).toBeVisible();
  await expect(page.getByRole('complementary', { name: 'Detalle del contenido' })).toContainText(
    'Lista el padrón, placa, familia, marca, año, combustible y estado de cada bus.',
  );
  expect(reads.filter((r) => r.pathname.endsWith('/elemento'))).toHaveLength(0);
  await page.getByRole('button', { name: 'Añadir contenedor', exact: true }).click();
  await expect(page.locator('[data-widget=doc_06_identity]')).toBeVisible();
  await expect.poll(() => reads.filter((r) => r.pathname.endsWith('/elemento')).length).toBe(1);
  await page.getByRole('button', { name: 'Guardar distribución', exact: true }).click();
  await page.reload();
  await expect(page.locator('[data-widget=doc_06_identity]')).toHaveAttribute(
    'data-container-type',
    'table',
  );
  expect(writes).toEqual([]);
});

test('chart families, duplicate contents, keyboard and small selector layouts remain usable', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  await page
    .getByRole('searchbox', { name: 'Buscar contenido' })
    .fill('Costo referencial conocido');
  await expect(
    page.locator('.container-content-option').filter({ hasText: 'Ya visible' }),
  ).toBeDisabled();
  await page.getByRole('button', { name: 'Cambiar tipo', exact: true }).click();
  await page
    .getByRole('group', { name: 'Tipo de contenedor', exact: true })
    .getByRole('button', { name: /^Gráficos/ })
    .click();
  await page.getByRole('searchbox', { name: 'Buscar contenido' }).fill('');
  await page
    .getByRole('combobox', { name: 'Tipo de gráfico', exact: true })
    .selectOption('Distribución');
  const chart = kinds.find((id) => catalog[id].visual === 'histogram')!;
  await choose(page, catalog[chart].title);
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      .toBe(true);
    await expect(
      page.getByRole('button', { name: 'Aplicar contenido', exact: true }),
    ).toBeVisible();
    const dialog = await page.getByRole('dialog').boundingBox();
    const apply = await page
      .getByRole('button', { name: 'Aplicar contenido', exact: true })
      .boundingBox();
    expect(apply!.x).toBeGreaterThanOrEqual(dialog!.x + 12);
    expect(apply!.x + apply!.width).toBeLessThanOrEqual(dialog!.x + dialog!.width - 12);
    expect(apply!.y + apply!.height).toBeLessThanOrEqual(dialog!.y + dialog!.height - 12);
  }
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).not.toBeVisible();
  expect(
    await page.evaluate((key) => JSON.parse(localStorage.getItem(key)!).widgets[0].id, storage),
  ).toBe('outputs');
});

test('explicit type changes preview size and filter removal; editing can cancel or save', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto(
    root +
      '&cardFilters=' +
      encodeURIComponent(
        JSON.stringify({ outputs: { componentScope: '["FILTRO",""]', condition: 'NUEVO' } }),
      ),
  );
  await page.getByRole('button', { name: 'Editar distribución', exact: true }).click();
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  await page.getByRole('button', { name: 'Cambiar tipo', exact: true }).click();
  await page.getByRole('button', { name: /Tablas y matrices/ }).click();
  await choose(page, 'Identificación del bus');
  await expect(page.getByRole('dialog', { name: 'Cambiar tipo de contenedor' })).toContainText(
    'No se aplican al contenido nuevo',
  );
  await page.getByRole('button', { name: 'Aplicar contenido', exact: true }).click();
  await expect(page.locator('[data-widget=doc_06_identity]')).toHaveAttribute(
    'data-container-type',
    'table',
  );
  expect(new URL(page.url()).searchParams.get('cardFilters')).toContain('outputs');
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await page.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await expect(page.locator('[data-widget=outputs]')).toBeVisible();
  expect(
    await page.evaluate((key) => JSON.parse(localStorage.getItem(key)!).widgets[0].id, storage),
  ).toBe('outputs');
  expect(writes).toEqual([]);
});

test('all four add types, wildcard selection, and storage failure keep the old layout until explicit session use', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  const original = await page.evaluate((key) => localStorage.getItem(key), storage);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await expect(page.locator('[data-widget]')).toHaveCount(0);
  const add = page.getByRole('button', { name: 'Añadir contenido', exact: true });
  await expect(add).toHaveCount(1);
  await add.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Añadir contenedor', exact: true });
  for (const type of Object.values(containerTypes))
    await expect(dialog.getByRole('button', { name: new RegExp('^' + type.label) })).toBeVisible();
  await choose(page, 'Buses con salidas');
  await dialog.getByRole('button', { name: 'Añadir contenedor', exact: true }).click();
  await expect(page.locator('[data-widget=buses]')).toBeVisible();
  await expect(add).toHaveCount(1);
  expect(await page.evaluate((key) => localStorage.getItem(key), storage)).toBe(original);
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await page.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  await page.getByRole('searchbox', { name: 'Buscar contenido' }).fill('*buses*salidas*');
  await page.getByRole('button', { name: /^Buses con salidas/ }).click();
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new Error('blocked');
    };
  });
  await page.getByRole('button', { name: 'Aplicar contenido', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('No se pudo guardar');
  await expect(page.locator('[data-widget=outputs]')).toBeVisible();
  await page.getByRole('button', { name: 'Aplicar esta sesión', exact: true }).click();
  await expect(page.locator('[data-widget=buses]')).toBeVisible();
  expect(
    await page.evaluate((key) => JSON.parse(localStorage.getItem(key)!).widgets[0].id, storage),
  ).toBe('outputs');
});

test('category navigation mounts only its contents and searches across all categories without applying', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  const nav = page.getByRole('navigation', { name: 'Categorías de contenido' });
  await expect(nav.getByRole('button', { name: /^Salidas de repuestos/ })).toHaveAttribute(
    'aria-current',
    'true',
  );
  const result = page.getByRole('region', { name: 'Contenidos disponibles' });
  await expect(
    result.getByRole('heading', { name: 'Salidas de repuestos', exact: true }),
  ).toBeVisible();
  // Type/time context belongs to the header, not every indicator option.
  await expect(result.locator('.container-content-option').first()).not.toContainText(
    'Período seleccionado',
  );
  await nav.getByRole('button', { name: /^Costos referenciales/ }).click();
  await expect(
    result.getByRole('heading', { name: 'Costos referenciales', exact: true }),
  ).toBeVisible();
  await expect(result.getByRole('button', { name: /^Buses con salidas/ })).toHaveCount(0);
  const elementReads = reads.filter((r) => r.pathname.endsWith('/elemento')).length;
  await choose(page, 'Costo por salida valorizada');
  const detail = page.getByRole('complementary', { name: 'Detalle del contenido' });
  await expect(detail).toContainText('Las salidas sin precio quedan fuera del promedio.');
  await expect(detail.getByRole('figure', { name: /Vista previa/ })).toContainText(/S\/\s*42/);
  await page.getByRole('searchbox', { name: 'Buscar contenido' }).fill('*buses*salidas*');
  await expect(result.getByRole('button', { name: /^Buses con salidas/ })).toBeVisible();
  await result.getByRole('button', { name: /^Buses con salidas/ }).click();
  await page.getByRole('searchbox', { name: 'Buscar contenido' }).fill('');
  await expect(nav.getByRole('button', { name: /^Salidas de repuestos/ })).toHaveAttribute(
    'aria-current',
    'true',
  );
  expect(reads.filter((r) => r.pathname.endsWith('/elemento')).length).toBe(elementReads);
  await page.getByRole('searchbox', { name: 'Buscar contenido' }).fill('zzzzinexistent');
  await expect(result).toContainText('Sin coincidencias');
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  expect(
    await page.evaluate((key) => JSON.parse(localStorage.getItem(key)!).widgets[0].id, storage),
  ).toBe('outputs');
});

test('output leaders share a detail control while applying the original selected content', async ({
  page,
}) => {
  const { reads } = await fixture(page, [
    initial[0],
    { ...initial[1], id: 'doc_01_leader_component' },
  ]);
  await page.goto(root);
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Cambiar contenido', exact: true });
  await expect(dialog.locator('.container-type-current')).toContainText('Indicadores');
  const leader = dialog.getByRole('button', { name: 'Mayor número de salidas', exact: true });
  await expect(leader).toHaveCount(1);
  const search = dialog.getByRole('searchbox', { name: 'Buscar contenido' });
  const detail = dialog.getByRole('complementary', { name: 'Detalle del contenido' });
  const dimension = detail.getByRole('combobox', { name: 'Ver por', exact: true });
  const initialReads = reads.filter((read) => read.pathname.endsWith('/elemento')).length;
  await search.fill('*mayor*salidas*mes*');
  await leader.click();
  await expect(detail.getByRole('figure', { name: /Vista previa/ })).toContainText('Abril 2026');
  await expect(dimension).toHaveValue('doc_01_leader_month');
  await expect(detail).toContainText('qué mes tuvo más salidas');
  await expect(dimension.locator('option[value="doc_01_leader_component"]')).toHaveAttribute(
    'disabled',
    '',
  );
  await search.clear();
  await dimension.selectOption('doc_01_leader_padron');
  await expect(detail.getByRole('figure', { name: /Vista previa/ })).toContainText('Padrón 205');
  await page.setViewportSize({ width: 390, height: 844 });
  await dimension.selectOption('doc_01_leader_family');
  await expect(detail).toContainText('qué familia tuvo más salidas');
  await expect(detail.getByRole('figure', { name: /Vista previa/ })).toContainText('Bus urbano');
  expect(reads.filter((read) => read.pathname.endsWith('/elemento'))).toHaveLength(initialReads);
  await dialog.getByRole('button', { name: 'Aplicar contenido', exact: true }).click();
  await expect(page.locator('[data-widget=doc_01_leader_family]')).toBeAttached();
  const saved = await page.evaluate((key) => JSON.parse(localStorage.getItem(key)!), storage);
  expect(saved.widgets[0]).toEqual({ ...initial[0], id: 'doc_01_leader_family' });
});

test('mobile category selection and filter details remain accessible without nested scrollbars', async ({
  page,
}) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(root);
  await page.getByRole('button', { name: 'Cambiar contenido de Movimientos', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Cambiar contenido', exact: true });
  await expect(
    dialog.getByRole('navigation', { name: 'Categorías de contenido' }),
  ).not.toBeVisible();
  const category = dialog.getByRole('combobox', { name: 'Categoría', exact: true });
  await category.selectOption('Costos referenciales');
  await expect(
    dialog.getByRole('heading', { name: 'Costos referenciales', exact: true }),
  ).toBeVisible();
  await choose(page, 'Buses con salidas');
  await dialog.getByText('Detalles de filtros', { exact: true }).click();
  await expect(
    dialog.getByText('La página del contenido nuevo comienza al inicio.', { exact: true }),
  ).toBeVisible();
  await expect
    .poll(() =>
      dialog.evaluate(
        (node) =>
          [...node.querySelectorAll('*')].filter(
            (el) =>
              ['auto', 'scroll'].includes(getComputedStyle(el).overflowY) &&
              el.scrollHeight > el.clientHeight + 1,
          ).length,
      ),
    )
    .toBeLessThanOrEqual(1);
  await category.focus();
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
});

test('three sector templates use available readers and valid independent v1 layouts', () => {
  expect(Object.keys(dashboardViews)).toHaveLength(3);
  expect(dashboardView('unknown')).toBeNull();
  for (const [id, view] of Object.entries(dashboardViews)) {
    expect(dashboardView(id)).toBe(id);
    expect(parseLayout(JSON.stringify({ version: 1, widgets: view.tiles }))).toEqual(view.tiles);
    expect(view.tiles.every((t) => !unavailableDomain(t.id))).toBe(true);
    expect(view.tiles.some((t) => catalog[t.id].visual === 'table')).toBe(true);
    expect(view.tiles.some((t) => containerType(t.id) === 'chart')).toBe(true);
  }
});

test('sector views preserve personal layout, fixed publication and filters across selection and reload', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  const filter = JSON.stringify({ doc_07_vehicles: { query: '*805*', offset: 25 } });
  await page.goto(
    root + '&family=VW&padron=805&period=6m&cardFilters=' + encodeURIComponent(filter),
  );
  const original = await page.evaluate((key) => localStorage.getItem(key), storage);
  const selector = page.getByRole('combobox', { name: 'Vista', exact: true });
  const ids = () =>
    page
      .locator('[data-widget]:not(.is-leaving)')
      .evaluateAll((nodes) => nodes.map((n) => n.getAttribute('data-widget')).sort());
  for (const [id, view] of Object.entries(dashboardViews)) {
    await selector.selectOption(id);
    await expect.poll(ids).toEqual(view.tiles.map((t) => t.id).sort());
    expect(await page.evaluate((key) => localStorage.getItem(key), storage)).toBe(original);
    const params = new URL(page.url()).searchParams;
    expect(params.get('analysisCalculation')).toBe(calculation);
    expect(params.getAll('family')).toEqual(['VW']);
    expect(params.getAll('padron')).toEqual(['805']);
    expect(params.get('period')).toBe('6m');
    expect(params.get('cardFilters')).toBe(filter);
  }
  await page.reload();
  await expect(selector).toHaveValue('supplies');
  await expect.poll(ids).toEqual(dashboardViews.supplies.tiles.map((t) => t.id).sort());
  await selector.selectOption('personal');
  await expect.poll(ids).toEqual(initial.map((t) => t.id).sort());
  expect(
    reads
      .filter((r) => r.pathname.endsWith('/elemento'))
      .every((r) => r.searchParams.get('calculation_id') === calculation),
  ).toBe(true);
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(selector).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      .toBe(true);
  }
  expect(writes).toEqual([]);
});

test('customizing a sector view protects its draft and saves explicitly as personal', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root + '&dashboardView=maintenance');
  const selector = page.getByRole('combobox', { name: 'Vista', exact: true });
  const original = await page.evaluate((key) => localStorage.getItem(key), storage);
  await page.getByRole('button', { name: 'Editar distribución', exact: true }).click();
  await page
    .getByRole('button', { name: 'Quitar ' + catalog.doc_07_vencido.title, exact: true })
    .click();
  await selector.selectOption('supplies');
  await expect(page.getByRole('dialog', { name: 'Cambios sin guardar' })).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(selector).toHaveValue('maintenance');
  await selector.selectOption('supplies');
  await page.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  expect(await page.evaluate((key) => localStorage.getItem(key), storage)).toBe(original);
  await page.getByRole('button', { name: 'Editar distribución', exact: true }).click();
  await page.getByRole('button', { name: 'Guardar distribución', exact: true }).click();
  await expect(selector).toHaveValue('personal');
  expect(
    JSON.parse((await page.evaluate((key) => localStorage.getItem(key), storage))!).widgets,
  ).toEqual(dashboardViews.supplies.tiles);
  await selector.selectOption('maintenance');
  await expect(page.locator('[data-widget=doc_07_vencido]')).toBeVisible();
  await selector.selectOption('personal');
  await page.reload();
  await expect(page.locator('[data-widget=doc_12_total]')).toBeAttached();
});

test('direct content replacement on a preset creates a draft instead of overwriting the personal view', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root + '&dashboardView=fleet');
  const original = await page.evaluate((key) => localStorage.getItem(key), storage);
  await page
    .getByRole('button', {
      name: 'Cambiar contenido de ' + catalog.doc_05_buses.title,
      exact: true,
    })
    .click();
  await choose(page, 'Buses con salidas');
  await page.getByRole('button', { name: 'Aplicar contenido', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'Guardar distribución', exact: true }),
  ).toBeVisible();
  expect(await page.evaluate((key) => localStorage.getItem(key), storage)).toBe(original);
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await page.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await expect(page.locator('[data-widget=doc_05_buses]')).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Vista', exact: true })).toHaveValue('fleet');
});

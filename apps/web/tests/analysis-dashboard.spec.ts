import { test, expect, type Page } from './officeFixture';
import { kinds, catalog, cardVisualType } from '../src/analysisCardCatalog';
import { deferResponse } from './navigationHelpers';
const countType = (group: string, type: string) =>
  kinds.filter((id) => catalog[id].group === group && cardVisualType(id) === type).length;

const A = '00000000-0000-4000-8000-000000000001';
const B = '00000000-0000-4000-8000-000000000002';
const root = '/app/datos/panel';
const storage = 'allin.analysis.layout.v1';
async function fixture(page: Page, extraComponents: { component: string; system: string }[] = []) {
  const reads: URL[] = [],
    writes: string[] = [];
  const state = { latest: A, failRank: false, invalid: false, includeOlderMonth: false };
  await page.route('**/*', async (route) => {
    const req = route.request(),
      url = new URL(req.url()),
      path = url.pathname;
    if (!['GET', 'HEAD'].includes(req.method())) {
      writes.push(req.method());
      return route.abort();
    }
    if (path === '/preventivos/publicaciones/estado')
      return route.fulfill({
        json: {
          active: false,
          revisions: {},
          publications: { preventive_status: { calculation_id: state.latest, status: 'updated' } },
        },
      });
    if (path.startsWith('/analisis/panel')) {
      reads.push(url);
      const id = url.searchParams.get('calculation_id') || state.latest;
      if (state.invalid)
        return route.fulfill({ status: 404, json: { detail: 'Publicación no disponible' } });
      if (path.endsWith('opciones'))
        return route.fulfill({
          json: {
            calculation_id: id,
            batch_key: 'QA',
            min_date: '2024-01-05',
            max_date: id === B ? '2026-11-02' : '2026-10-28',
            families: ['VW', 'AG'],
            padrones: [
              { padron: '805', family: 'VW' },
              { padron: '2001', family: 'AG' },
            ],
            systems: ['', 'MOTOR'],
            conditions: ['NUEVO', 'REPARADO'],
            part_states: ['Vigente'],
            case_types: ['REPETICIÓN'],
            severities: ['Alta'],
            components: [
              { component: 'ACEITE MOTOR', system: 'MOTOR' },
              { component: 'FILTRO', system: '' },
              { component: 'FILTRO', system: 'MOTOR' },
              ...extraComponents,
            ],
          },
        });
      if (path.endsWith('tarjeta'))
        return route.fulfill({
          json: {
            calculation_id: id,
            value: 42,
            attention: 12,
            excluded: 3,
            unresolved: 2,
            cost: 0,
            unpriced: 1,
            context: 'Al corte de la publicación',
            rows: [
              { label: 'Vencido', value: 12 },
              { label: 'Vigente', value: 30 },
            ],
          },
        });
      if (path.endsWith('resumen'))
        return route.fulfill({
          json: {
            calculation_id: id,
            batch_key: 'QA',
            kpis: {
              outputs: id === B ? 200 : 125,
              estimated_cost: 0,
              priced_outputs: 10,
              unpriced_outputs: 115,
            },
            details: { buses: 2, codes: 12, orders: 15, components: 3, latest: '2026-10-28' },
            evolution: [
              ...(state.includeOlderMonth
                ? [
                    {
                      month: '2026-08',
                      outputs: 5,
                      estimated_cost: 20,
                      priced_outputs: 5,
                      unpriced_outputs: 0,
                    },
                  ]
                : []),
              {
                month: '2026-09',
                outputs: 40,
                estimated_cost: null,
                priced_outputs: 0,
                unpriced_outputs: 40,
              },
              {
                month: '2026-10',
                outputs: 85,
                estimated_cost: 0,
                priced_outputs: 10,
                unpriced_outputs: 75,
              },
            ],
          },
        });
      if (state.failRank && url.searchParams.get('dimension') === 'component')
        return route.fulfill({
          status: 503,
          json: { detail: 'Ranking temporalmente no disponible' },
        });
      return route.fulfill({
        json: {
          calculation_id: id,
          batch_key: 'QA',
          unpriced_groups: 2,
          items: Array.from({ length: 10 }, (_, i) => ({
            component: url.searchParams.get('dimension') === 'component' ? 'FILTRO ' + i : null,
            system: 'MOTOR',
            padron: String(805 + i),
            family: 'VW',
            outputs: 15 - i,
            estimated_cost: 10 - i,
            priced_outputs: 5,
            unpriced_outputs: 1,
          })),
        },
      });
    }
    if (path === '/analisis/salidas-repetidas') {
      reads.push(url);
      return route.fulfill({
        json: {
          total: 23,
          items: [{ id: 7, component: 'ACEITE MOTOR', padron: '805', severity: 'high' }],
        },
      });
    }
    if (path === '/analisis/movimientos') {
      reads.push(url);
      return route.fulfill({
        json: {
          calculation_id: url.searchParams.get('calculation_id'),
          items: [],
          total: 0,
          offset: 0,
          limit: 25,
          options: { families: [], components: [], systems: [], padrones: [] },
        },
      });
    }
    if (path === '/preventivos/publicaciones/cobertura') {
      reads.push(url);
      return route.fulfill({
        json: {
          calculation_id: A,
          salidas_through: '2026-10-28',
          kilometraje_through: '2026-10-27',
        },
      });
    }
    return route.fallback();
  });
  return { reads, writes, state };
}

test('pinned shared reads, anchored period, independent metrics, exact scope, drills and safe return', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  await page.goto(root);
  await expect(page).toHaveURL(new RegExp('analysisCalculation=' + A));
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
  expect(
    reads.filter((u) => u.pathname.endsWith('/opciones') && u.searchParams.has('calculation_id')),
  ).toHaveLength(0);
  await expect(page.locator('[data-widget=cost]')).toContainText('Parcial');
  await expect(page.locator('[data-widget=cost]')).toContainText('0');
  expect(reads.filter((u) => u.pathname.endsWith('/resumen')).length).toBe(1);
  const summary = reads.find((u) => u.pathname.endsWith('/resumen'))!;
  expect(summary.searchParams.get('date_from')).toBe('2025-11-01');
  expect(summary.searchParams.get('date_to')).toBe('2026-10-28');
  await page
    .getByRole('radiogroup', { name: 'Métrica de Evolución mensual', exact: true })
    .getByRole('radio', { name: 'Costo', exact: true })
    .check();
  await page
    .getByRole('radiogroup', { name: 'Tipo de gráfico de Evolución mensual', exact: true })
    .getByRole('radio', { name: 'Líneas', exact: true })
    .check();
  expect(reads.filter((u) => u.pathname.endsWith('/resumen')).length).toBe(1);
  await expect(page.locator('.dashboard-point')).toContainText('Sin precios disponibles');
  await page.getByRole('button', { name: 'Aplicar componente', exact: true }).click();
  await page.getByRole('button', { name: 'Componente controlado', exact: true }).click();
  await page.getByRole('combobox', { name: 'Buscar componente' }).fill('*filt*');
  await expect(
    page.getByRole('listbox', { name: 'Buscar componente' }).getByRole('option'),
  ).toHaveCount(2);
  await page.getByRole('combobox', { name: 'Buscar componente' }).press('Enter');
  await page.getByRole('button', { name: 'Aplicar a estas tarjetas', exact: true }).click();
  await expect(page).toHaveURL(/cardFilters=/);
  await expect
    .poll(() =>
      reads
        .filter((u) => u.pathname.endsWith('/resumen'))
        .at(-1)
        ?.searchParams.get('component_scope'),
    )
    .toBe('["FILTRO",""]');
  const origin = page.url();
  await page.locator('[data-widget=outputs] .dashboard-kpi').click();
  await expect(page).toHaveURL(/outputsCalculation=/);
  await expect
    .poll(() =>
      reads
        .find((u) => u.pathname === '/analisis/movimientos')
        ?.searchParams.get('component_scope'),
    )
    .toBe('["FILTRO",""]');
  expect(
    reads.find((u) => u.pathname === '/analisis/movimientos')?.searchParams.get('date_from'),
  ).toBe('2025-11-01');
  await page.getByRole('link', { name: 'Volver al Panel de análisis' }).click();
  await expect(page).toHaveURL(origin);
  await page.getByRole('button', { name: 'Actualización de Salidas y Kilometraje' }).hover();
  await expect(page.getByRole('tooltip')).toContainText('28 oct. 2026');
  expect(
    reads.find((u) => u.pathname.endsWith('/cobertura'))?.searchParams.get('calculation_id'),
  ).toBe(A);
  expect(writes).toEqual([]);
});

test('monthly evolution previews missing and zero costs and drills from keyboard or touch', async ({
  page,
}) => {
  const { reads, state } = await fixture(page);
  state.includeOlderMonth = true;
  await page.goto(root);
  const chart = page.locator('.dashboard-evolution');
  await expect(chart.getByRole('button')).toHaveCount(3);
  await page
    .getByRole('radiogroup', { name: 'Métrica de Evolución mensual', exact: true })
    .getByRole('radio', { name: 'Costo', exact: true })
    .check();
  await page
    .getByRole('radiogroup', { name: 'Tipo de gráfico de Evolución mensual', exact: true })
    .getByRole('radio', { name: 'Líneas', exact: true })
    .check();
  await expect(chart.locator('circle')).toHaveCount(2);
  await expect(chart.locator('path')).toHaveCount(2);
  const [, missingMonth, zeroMonth] = await chart.getByRole('button').all();
  await missingMonth.focus();
  await expect(chart.getByRole('status')).toContainText('Sin precios disponibles');
  await missingMonth.press('ArrowRight');
  await expect(zeroMonth).toBeFocused();
  await expect(chart.getByRole('status')).toContainText('Parcial · 75 sin precio');
  await zeroMonth.press('ArrowLeft');
  await expect(missingMonth).toBeFocused();
  await missingMonth.press('Enter');
  await expect.poll(() => reads.some((url) => url.pathname === '/analisis/movimientos')).toBe(true);
  await page.getByRole('link', { name: 'Volver al Panel de análisis' }).click();

  const origin = page.url();
  await zeroMonth.dispatchEvent('pointerdown', { pointerType: 'touch' });
  await zeroMonth.dispatchEvent('click');
  await expect(page).toHaveURL(origin);
  await zeroMonth.dispatchEvent('pointerdown', { pointerType: 'touch' });
  await zeroMonth.dispatchEvent('click');
  await expect.poll(() => new URL(page.url()).searchParams.get('outputsFrom')).toBe('2026-10-01');
});

test('the panel component picker only scans options when a search changes', async ({ page }) => {
  const prefix = 'QA-NORMALIZATION';
  const extraComponents = Array.from({ length: 500 }, (_, index) => ({
    component: `${prefix} PIEZA ${index}`,
    system: 'MOTOR',
  }));
  extraComponents.push(
    { component: `${prefix} FÍLTRO`, system: '' },
    { component: `${prefix} FÍLTRO`, system: 'MOTOR' },
  );
  await fixture(page, extraComponents);
  await page.addInitScript((prefix) => {
    const normalize = String.prototype.normalize;
    String.prototype.normalize = function (this: string, form) {
      if (this.startsWith(prefix)) performance.mark(prefix);
      return normalize.call(this, form);
    };
  }, prefix);
  const scans = () => page.evaluate((name) => performance.getEntriesByName(name).length, prefix);

  await page.goto(`${root}?analysisCalculation=${A}`, { waitUntil: 'domcontentloaded' });
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
  await page.getByRole('button', { name: 'Filtros de Movimientos', exact: true }).click();
  const trigger = page.getByRole('button', { name: 'Componente controlado', exact: true });
  await expect(trigger).toBeEnabled();
  const closed = await scans();

  await trigger.click();
  await expect(page.getByRole('button', { name: 'Mostrar más (466)' })).toBeVisible();
  const opened = await scans();
  await page.getByRole('button', { name: 'Mostrar más (466)' }).click();
  await expect(page.getByRole('button', { name: 'Mostrar más (426)' })).toBeVisible();
  const paged = await scans();

  const search = page.getByRole('combobox', { name: 'Buscar componente', exact: true });
  const choices = page.getByRole('listbox', { name: 'Buscar componente' }).getByRole('option');
  await search.fill('*qa*filtr*');
  await expect(choices).toHaveCount(2);
  const searched = await scans();
  await search.press('ArrowDown');
  const navigated = await scans();
  await search.press('Enter');
  await expect(trigger).toContainText('MOTOR');

  expect({ closed, opened, paged }).toEqual({ closed: 0, opened: 0, paged: 0 });
  // React Strict Mode calls the memo calculation twice in development.
  expect([extraComponents.length, extraComponents.length * 2]).toContain(searched);
  expect(navigated).toBe(searched);
});

test('categorical card filters use the values and field names of each reader', async ({ page }) => {
  await fixture(page);
  const tiles = ['preventive', 'parts', 'repeated', 'fleet'].map((id, index) => ({
    id,
    x: (index % 3) * 4,
    y: index < 3 ? 0 : 4,
    w: 4,
    h: 4,
  }));
  await page.addInitScript(
    ({ storage, tiles }) => {
      localStorage.setItem(storage, JSON.stringify({ version: 1, widgets: tiles }));
    },
    { storage, tiles },
  );
  await page.goto(`${root}?analysisCalculation=${A}`, { waitUntil: 'domcontentloaded' });
  const cardFilters = [
    { id: 'preventive', label: 'Estado de MP', option: 'Próximo', patch: { states: ['proximo'] } },
    {
      id: 'parts',
      label: 'Estado del componente',
      option: 'Vigente',
      patch: { states: ['Vigente'] },
    },
    {
      id: 'repeated',
      label: 'Tipo de caso',
      option: 'REPETICIÓN',
      patch: { caseTypes: ['REPETICIÓN'] },
    },
    { id: 'repeated', label: 'Severidad', option: 'Alta', patch: { severities: ['Alta'] } },
  ];
  for (const { id, label, option, patch } of cardFilters) {
    const card = page.locator(`[data-widget=${id}]`);
    await card.getByRole('button', { name: /Filtros de/ }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('button', { name: label, exact: true }).click();
    await dialog.getByRole('checkbox', { name: option, exact: true }).check();
    await expect
      .poll(() => {
        const serialized = new URL(page.url()).searchParams.get('cardFilters');
        return JSON.parse(serialized ?? '{}')[id];
      })
      .toMatchObject(patch);
    await dialog.getByRole('searchbox', { name: `Buscar opciones de ${label}` }).press('Escape');
    await dialog.getByRole('button', { name: 'Listo' }).click();
  }
  await page
    .locator('[data-widget=fleet]')
    .getByRole('button', { name: /Filtros de/ })
    .click();
  await expect(page.getByRole('dialog')).toContainText(
    'Esta tarjeta usa únicamente los filtros globales de flota.',
  );
  await expect(
    page.getByRole('button', { name: 'Componente controlado', exact: true }),
  ).toHaveCount(0);
});

test('keyboard layout, guard, save, reload, cancel, empty layout and corruption recovery', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const handle = page.getByRole('button', { name: 'Mover Movimientos', exact: true });
  await handle.focus();
  await handle.press('ArrowDown');
  await page
    .getByRole('button', { name: 'Cambiar tamaño de Movimientos', exact: true })
    .press('ArrowRight');
  await page.getByRole('button', { name: 'Quitar Salidas repetidas', exact: true }).click();
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Cambios sin guardar' })).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando' }).click();
  await page.getByRole('button', { name: 'Guardar distribución' }).click();
  const saved = await page.evaluate((k) => localStorage.getItem(k), storage);
  expect(JSON.parse(saved!).widgets).toHaveLength(5);
  await page.reload();
  await expect(page.locator('[data-widget]')).toHaveCount(5);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await page.getByRole('button', { name: 'Restaurar diseño inicial' }).click();
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await page.getByRole('button', { name: 'Descartar y salir' }).click();
  await expect(page.locator('[data-widget]')).toHaveCount(5);
  await page.evaluate((k) => localStorage.setItem(k, '{"version":1,"widgets":[]}'), storage);
  await page.reload();
  await expect(page.locator('[data-widget]')).toHaveCount(0);
  await page.evaluate((k) => localStorage.setItem(k, '{bad'), storage);
  await page.reload();
  await expect(page.locator('[data-widget]')).toHaveCount(6);
  await expect(page.getByRole('status').filter({ hasText: 'No se pudo recuperar' })).toBeVisible();
});

test('isolated retry, pinned until explicit refresh, selected missing options and storage failure', async ({
  page,
}) => {
  const { state, reads } = await fixture(page);
  state.failRank = true;
  await page.goto(
    root +
      '?analysisCalculation=' +
      A +
      '&componentScope=' +
      encodeURIComponent('["DESAPARECIDO",""]'),
  );
  await expect(page.locator('[data-widget=components]')).toContainText('Ranking temporalmente');
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
  state.failRank = false;
  await page
    .locator('[data-widget=components]')
    .getByRole('button', { name: 'Reintentar' })
    .click();
  await expect(page.locator('[data-widget=components]')).toContainText('FILTRO 0');
  state.latest = B;
  await page.reload();
  await expect(page.getByText('Hay una publicación más reciente.', { exact: false })).toBeVisible();
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(page.locator('[data-widget=outputs]')).toContainText('200');
  await expect
    .poll(() =>
      reads
        .filter((u) => u.pathname.endsWith('/resumen'))
        .at(-1)
        ?.searchParams.get('date_from'),
    )
    .toBe('2025-12-01');
  await expect(page).toHaveURL(/DESAPARECIDO/);
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new Error('blocked');
    };
  });
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await page.getByRole('button', { name: 'Quitar Movimientos', exact: true }).click();
  await page.getByRole('button', { name: 'Guardar distribución' }).click();
  await expect(page.getByRole('alert')).toContainText('No se pudo guardar');
  await page.getByRole('button', { name: 'Aplicar esta sesión' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'durante esta sesión' })).toBeVisible();
});

test('pointer gesture outside and Escape cancel only the gesture; small layouts preserve canonical geometry', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const handle = page.getByRole('button', { name: 'Mover Movimientos', exact: true });
  await handle.scrollIntoViewIfNeeded();
  const cancelledPosition = async () =>
    page.locator('[data-widget=outputs]').evaluate((el) => {
      const box = el.getBoundingClientRect(),
        parent = el.parentElement!.getBoundingClientRect();
      return [Math.round(box.x - parent.x), Math.round(box.y - parent.y)];
    });
  const box = (await handle.boundingBox())!;
  await page.mouse.move(box.x + 8, box.y + 8);
  await page.mouse.down();
  await page.mouse.move(box.x - 120, box.y + 160);
  await page.keyboard.press('Escape');
  await page.mouse.up();
  await expect.poll(cancelledPosition).toEqual([1, 1]);
  const nextBox = (await handle.boundingBox())!;
  await page.mouse.move(nextBox.x + 8, nextBox.y + 8);
  await page.mouse.down();
  await page.mouse.move(0, 0);
  await page.mouse.up();
  await expect.poll(cancelledPosition).toEqual([1, 1]);
  await page.getByRole('button', { name: 'Guardar distribución' }).click();
  const desktop = await page.evaluate((k) => localStorage.getItem(k), storage);
  for (const width of [1024, 390, 320]) {
    await page.setViewportSize({ width, height: 950 });
    await expect(page.locator('[data-widget]')).toHaveCount(6);
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
    expect(await page.evaluate((k) => localStorage.getItem(k), storage)).toBe(desktop);
  }
});

test('successful drag and resize, palette, month drill and readonly local customization', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'viewer', username: 'consulta' } }),
  );
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const handle = page.getByRole('button', { name: 'Mover Movimientos', exact: true });
  const start = (await handle.boundingBox())!;
  await page.mouse.move(start.x + 8, start.y + 8);
  await page.mouse.down();
  await page.mouse.move(start.x + 8, start.y + 80, { steps: 4 });
  await page.mouse.up();
  await page
    .getByRole('button', { name: 'Cambiar tamaño de Movimientos', exact: true })
    .press('ArrowRight');
  await page.getByRole('button', { name: 'Quitar Salidas repetidas', exact: true }).click();
  await page
    .locator('.dashboard-palette-group summary')
    .filter({ hasText: 'Repeticiones y casos' })
    .click();
  await page.getByRole('checkbox', { name: 'Mostrar Salidas repetidas', exact: true }).check();
  await expect(page.locator('[data-widget=repeated]')).toBeVisible();
  await page.getByRole('button', { name: 'Guardar distribución' }).click();
  const layout = JSON.parse((await page.evaluate((k) => localStorage.getItem(k), storage)) || '{}');
  expect(layout.widgets.find((t: { id: string }) => t.id === 'outputs').w).toBe(5);
  await page.locator('.dashboard-plot button').last().click();
  await expect
    .poll(() =>
      reads
        .filter((u) => u.pathname === '/analisis/movimientos')
        .at(-1)
        ?.searchParams.get('date_from'),
    )
    .toBe('2026-10-01');
  expect(
    reads
      .filter((u) => u.pathname === '/analisis/movimientos')
      .at(-1)
      ?.searchParams.get('date_to'),
  ).toBe('2026-10-28');
  await page.getByRole('link', { name: 'Volver al Panel de análisis' }).click();
  await page.locator('[data-widget=repeated] .dashboard-kpi').click();
  await expect(page).toHaveURL(/repeatedCalculation=/);
  await expect(page).toHaveURL(/analysisReturn=/);
  expect(writes).toEqual([]);
});

test('palette pointer drop, visible snap, pointer resize and whole header drag work on a laptop', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.setViewportSize({ width: 1200, height: 1200 });
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await page
    .locator('.dashboard-palette-group summary')
    .filter({ hasText: 'Salidas de repuestos' })
    .click();
  await expect(
    page.getByRole('checkbox', { name: 'Mostrar Buses de mayor impacto' }),
  ).toBeChecked();
  await page.getByRole('checkbox', { name: 'Mostrar Buses de mayor impacto' }).uncheck();
  await expect(page.locator('[data-widget=vehicles]')).toHaveCount(0);
  const source = page.getByRole('button', { name: 'Añadir Buses de mayor impacto', exact: true });
  const palette = (await source.boundingBox())!;
  const canvas = page.getByLabel('Parrilla de tarjetas'),
    bounds = (await canvas.boundingBox())!;
  await page.mouse.move(palette.x + palette.width / 2, palette.y + palette.height / 2);
  await page.mouse.down();
  await page.mouse.move(bounds.x + 350, bounds.y + 70, { steps: 14 });
  await expect(page.locator('[data-snap=vehicles]')).toBeVisible();
  await expect(page.locator('[data-widget=vehicles].is-moving')).toBeVisible();
  await page.mouse.up();
  await expect(page.locator('[data-snap]')).toHaveCount(0);
  await expect(
    page.getByRole('checkbox', { name: 'Mostrar Buses de mayor impacto' }),
  ).toBeChecked();
  const output = page.locator('[data-widget=outputs]'),
    resize = output.getByRole('button', { name: 'Cambiar tamaño de Movimientos', exact: true });
  await resize.scrollIntoViewIfNeeded();
  const beforeW = Number(await output.getAttribute('data-w')),
    beforeH = Number(await output.getAttribute('data-h'));
  const corner = (await resize.boundingBox())!;
  await page.mouse.move(corner.x + corner.width / 2, corner.y + corner.height / 2);
  await page.mouse.down();
  await page.mouse.move(corner.x + corner.width / 2 + 65, corner.y + corner.height / 2 + 75, {
    steps: 12,
  });
  await expect(page.locator('[data-snap=outputs]')).toBeVisible();
  await page.mouse.up();
  await expect(output).toHaveAttribute('data-w', String(beforeW + 1));
  await expect(output).toHaveAttribute('data-h', String(beforeH + 1));
  const header = output.getByRole('heading', { name: 'Movimientos', exact: true });
  await header.scrollIntoViewIfNeeded();
  const h = (await header.boundingBox())!;
  await page.mouse.move(h.x + 15, h.y + 10);
  await page.mouse.down();
  await page.mouse.move(h.x + 115, h.y + 85, { steps: 10 });
  await expect(page.locator('[data-snap=outputs]')).toBeVisible();
  await page.mouse.up();
  await page.getByRole('button', { name: 'Guardar distribución' }).click();
  const saved = await page.evaluate((k) => localStorage.getItem(k), storage);
  await page.reload();
  await expect(page.locator('[data-widget]')).toHaveCount(6);
  expect(await page.evaluate((k) => localStorage.getItem(k), storage)).toBe(saved);
  expect(writes).toEqual([]);
});

test('neighbours animate toward their slot and reduced motion places them without animation', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const header = page
    .locator('[data-widget=outputs]')
    .getByRole('heading', { name: 'Movimientos', exact: true });
  await header.scrollIntoViewIfNeeded();
  const box = (await header.boundingBox())!;
  await page.mouse.move(box.x + 15, box.y + 8);
  await page.mouse.down();
  await page.mouse.move(box.x + 295, box.y + 8);
  await expect(page.locator('[data-snap=outputs]')).toBeVisible();
  const samples = await page.evaluate(
    () =>
      new Promise<number[]>((resolve) => {
        const positions: number[] = [];
        function sample() {
          positions.push(document.querySelector('[data-widget=cost]')!.getBoundingClientRect().y);
          if (positions.length < 24) requestAnimationFrame(sample);
          else resolve(positions);
        }
        requestAnimationFrame(sample);
      }),
  );
  expect(Math.max(...samples) - Math.min(...samples)).toBeGreaterThan(20);
  await page.mouse.up();
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page
    .getByRole('button', { name: 'Cambiar tamaño de Movimientos', exact: true })
    .press('ArrowDown');
  await expect
    .poll(() =>
      page
        .locator('[data-widget] .dashboard-tile')
        .evaluateAll((nodes) =>
          nodes.every((node) => getComputedStyle(node).animationName === 'none'),
        ),
    )
    .toBe(true);
});

test('compact header choices support keyboard and never drag a card or reload unrelated readers', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  await page.goto(root);
  const component = page.getByRole('radiogroup', {
    name: 'Métrica de Componentes de mayor impacto',
    exact: true,
  });
  await component.getByRole('radio', { name: 'Movimientos', exact: true }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(component.getByRole('radio', { name: 'Costo', exact: true })).toBeChecked();
  await expect
    .poll(
      () =>
        reads.filter(
          (url) =>
            url.pathname.endsWith('/ranking') &&
            url.searchParams.get('dimension') === 'component' &&
            url.searchParams.get('metric') === 'cost',
        ).length,
    )
    .toBe(1);
  expect(reads.filter((url) => url.pathname.endsWith('/resumen')).length).toBe(1);
  expect(
    reads.filter(
      (url) => url.pathname.endsWith('/ranking') && url.searchParams.get('dimension') === 'padron',
    ).length,
  ).toBe(1);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const before = await page
    .locator('[data-widget]')
    .evaluateAll((nodes) =>
      nodes.map((el) => [
        el.getAttribute('data-widget'),
        el.getAttribute('data-x'),
        el.getAttribute('data-y'),
        el.getAttribute('data-w'),
        el.getAttribute('data-h'),
      ]),
    );
  await page
    .getByRole('radiogroup', { name: 'Tipo de gráfico de Evolución mensual', exact: true })
    .getByRole('radio', { name: 'Líneas', exact: true })
    .check();
  await expect(page.locator('[data-snap]')).toHaveCount(0);
  await expect(page.locator('[data-widget].is-moving')).toHaveCount(0);
  expect(
    await page
      .locator('[data-widget]')
      .evaluateAll((nodes) =>
        nodes.map((el) => [
          el.getAttribute('data-widget'),
          el.getAttribute('data-x'),
          el.getAttribute('data-y'),
          el.getAttribute('data-w'),
          el.getAttribute('data-h'),
        ]),
      ),
  ).toEqual(before);
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1100 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
    await expect
      .poll(() =>
        page.locator('.dashboard-card-controls').evaluateAll((nodes) =>
          nodes.every((node) => {
            const box = node.getBoundingClientRect(),
              card = node.closest('.dashboard-tile')!.getBoundingClientRect();
            return box.left >= card.left - 1 && box.right <= card.right + 1;
          }),
        ),
      )
      .toBe(true);
  }
});

test('global fleet intersection, independent local filters, bulk application and clearing', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  await page.goto(root);
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'VW', exact: true }).check();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Padrón', exact: true }).click();
  await page.getByRole('searchbox', { name: 'Buscar opciones de Padrón' }).fill('*805*');
  await page.getByRole('checkbox', { name: '805 · VW' }).check();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Filtros de Movimientos', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Filtros de Movimientos', exact: true });
  await dialog.getByLabel('Condición', { exact: true }).selectOption('REPARADO');
  await dialog.getByRole('button', { name: 'Listo', exact: true }).click();
  await expect(page.locator('[data-widget=outputs]')).toContainText('REPARADO');
  await expect
    .poll(
      () =>
        reads.filter(
          (u) => u.pathname.endsWith('/resumen') && u.searchParams.get('condition') === 'REPARADO',
        ).length,
    )
    .toBeGreaterThan(0);
  const local = reads.find((u) => u.searchParams.get('condition') === 'REPARADO')!;
  expect(local.searchParams.getAll('padron')).toEqual(['805']);
  expect(local.searchParams.getAll('family')).toEqual(['VW']);
  expect(
    reads.filter((u) => u.pathname.endsWith('/ranking') && u.searchParams.has('condition')),
  ).toHaveLength(0);
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.locator('[data-widget=outputs]')).toContainText('REPARADO');
  expect(new URL(page.url()).searchParams.getAll('padron')).toEqual([]);
  await page.reload();
  await expect(page.locator('[data-widget=outputs]')).toContainText('REPARADO');
  await page.locator('[data-widget=outputs] .dashboard-kpi').click();
  await expect
    .poll(() =>
      reads
        .filter((u) => u.pathname === '/analisis/movimientos')
        .at(-1)
        ?.searchParams.get('condition'),
    )
    .toBe('REPARADO');
  await page.getByRole('link', { name: 'Volver al Panel de análisis' }).click();
  await page.getByRole('button', { name: 'Quitar todos los filtros locales', exact: true }).click();
  await expect(page.locator('[data-widget=outputs]')).not.toContainText('REPARADO');
  expect(writes).toEqual([]);
});

test('family restrictions keep an already selected bus and custom periods keep their dates', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(`${root}?family=VW&padron=2001`);
  const padron = page.getByRole('button', { name: 'Padrón', exact: true });
  await padron.click();
  await expect(page.getByRole('checkbox', { name: '805 · VW', exact: true })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: '2001 · AG', exact: true })).toBeChecked();
  await page.keyboard.press('Escape');

  const period = page.getByRole('combobox', { name: 'Período', exact: true });
  await period.selectOption('custom');
  await expect(page.getByLabel('Desde', { exact: true })).toHaveValue('2025-11-01');
  await expect(page.getByLabel('Hasta', { exact: true })).toHaveValue('2026-10-28');
  await page.getByLabel('Desde', { exact: true }).fill('2026-03-01');
  await page.getByLabel('Hasta', { exact: true }).fill('2026-09-30');
  const custom = new URL(page.url()).searchParams;
  expect(custom.get('dateFrom')).toBe('2026-03-01');
  expect(custom.get('dateTo')).toBe('2026-09-30');
  await period.selectOption('6m');
  await expect(page.getByLabel('Desde', { exact: true })).toHaveCount(0);
  await expect(period).toHaveValue('6m');
});

test('new catalog, saved geometry and explicit current versus future scopes', async ({ page }) => {
  const { reads, writes } = await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const search = page.getByRole('searchbox', { name: 'Buscar tarjeta' });
  for (const [pattern, name] of [
    ['*estado*MP*', 'Estado de los MP'],
    ['*necesidades*proyectadas*', 'Necesidades proyectadas'],
    ['*intervalos*históricos*', 'Intervalos históricos válidos'],
  ]) {
    await search.fill(pattern);
    await page.getByRole('checkbox', { name: 'Mostrar ' + name, exact: true }).check();
  }
  await page.getByRole('button', { name: 'Guardar distribución' }).click();
  await expect(page.locator('[data-widget]')).toHaveCount(9);
  await expect(page.locator('[data-widget=preventive]')).toContainText('Al corte');
  await expect(page.locator('[data-widget=demand]')).toContainText('Próximos 90 días');
  await page
    .getByRole('button', { name: 'Filtros de Necesidades proyectadas', exact: true })
    .click();
  await page.getByRole('dialog').getByLabel('Horizonte', { exact: true }).selectOption('30');
  await page.getByRole('dialog').getByRole('button', { name: 'Listo', exact: true }).click();
  await expect(page.locator('[data-widget=demand]')).toContainText('Próximos 30 días');
  await page.reload();
  await expect(page.locator('[data-widget]')).toHaveCount(9);
  await expect
    .poll(() =>
      reads.some(
        (u) =>
          u.searchParams.get('domain') === 'projection' && u.searchParams.get('horizon') === '30',
      ),
    )
    .toBe(true);
  const current = reads.find((u) => u.searchParams.get('domain') === 'preventive')!;
  expect(current.searchParams.has('date_from')).toBe(false);
  const future = reads.find((u) => u.searchParams.get('domain') === 'projection')!;
  expect(future.searchParams.has('date_to')).toBe(false);
  const historical = reads.find((u) => u.searchParams.get('domain') === 'historical')!;
  expect(historical.searchParams.get('date_from')).toBe('2025-11-01');
  expect(writes).toEqual([]);
});

test('an old component bookmark keeps mixed Panel cards usable and the link compact', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  const eligible = 'doc_01_quantity';
  const historical = 'doc_06_history';
  const inherited = '["FILTRO",""]';
  const override = '["ACEITE MOTOR","MOTOR"]';
  const locals = JSON.stringify({ outputs: { componentScope: override } });
  await page.addInitScript(
    ({ storage, eligible, historical }) => {
      localStorage.setItem(
        storage,
        JSON.stringify({
          version: 1,
          widgets: [
            { id: 'outputs', x: 0, y: 0, w: 4, h: 2 },
            { id: eligible, x: 4, y: 0, w: 4, h: 3 },
            { id: historical, x: 8, y: 0, w: 4, h: 3 },
          ],
        }),
      );
    },
    { storage, eligible, historical },
  );
  await page.route('**/analisis/panel/elemento?**', (route) => {
    const url = new URL(route.request().url());
    reads.push(url);
    const card = url.searchParams.get('card');
    if (card === historical && url.searchParams.has('component_scope'))
      return route.fulfill({
        status: 422,
        json: { detail: 'Esta tarjeta no admite un filtro de componente o sistema.' },
      });
    return route.fulfill({
      json: {
        available: true,
        reason: null,
        value: 4,
        unit: 'UN',
        rows: [
          { label: card === historical ? 'Registro preventivo QA' : 'Movimiento QA', value: 4 },
        ],
        columns: ['label', 'value'],
        sample: 1,
        total: 1,
        warnings: [],
        offset: 0,
        limit: 25,
        priced: 1,
        unpriced: 0,
        context: 'QA períodos',
        cutoff: null,
      },
    });
  });

  const bookmark = new URLSearchParams({
    analysisCalculation: A,
    period: 'custom',
    dateFrom: '2026-09-01',
    dateTo: '2026-10-28',
    family: 'VW',
    padron: '805',
    componentScope: inherited,
    cardFilters: locals,
  });
  const original = root + '?' + bookmark;
  await page.goto(original);
  const periodCard = page.locator(`[data-widget="${eligible}"]`);
  const historyCard = page.locator(`[data-widget="${historical}"]`);
  await expect(periodCard.getByText('Movimiento QA', { exact: true })).toBeVisible();
  await expect(historyCard.getByText('Registro preventivo QA', { exact: true })).toBeVisible();
  const latest = (card: string) =>
    reads.filter((url) => url.searchParams.get('card') === card).at(-1)!;
  expect(latest(eligible).searchParams.get('component_scope')).toBe(inherited);
  expect(latest(historical).searchParams.has('component_scope')).toBe(false);
  expect(latest(historical).searchParams.get('date_from')).toBe('2026-09-01');
  expect(
    reads
      .filter((url) => url.pathname.endsWith('/resumen'))
      .at(-1)
      ?.searchParams.get('component_scope'),
  ).toBe(override);
  const current = new URL(page.url());
  expect(Buffer.byteLength(current.pathname + current.search)).toBe(Buffer.byteLength(original));
  expect(current.searchParams.get('componentScope')).toBe(inherited);
  expect(current.searchParams.get('cardFilters')).toBe(locals);

  const view = page.getByRole('combobox', { name: 'Vista', exact: true });
  await view.selectOption('maintenance');
  await expect(page).toHaveURL(
    (url) =>
      url.searchParams.get('dashboardView') === 'maintenance' &&
      url.searchParams.get('componentScope') === inherited &&
      url.searchParams.get('cardFilters') === locals,
  );
  await view.selectOption('personal');
  await expect(historyCard.getByText('Registro preventivo QA', { exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('componentScope')).toBe(inherited);
  expect(writes).toEqual([]);
});

test('editing an old component bookmark preserves other scopes and saves a draft compactly', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  const inherited = '["FILTRO",""]';
  await page.addInitScript((key) => {
    if (localStorage.getItem(key)) return;
    localStorage.setItem(
      key,
      JSON.stringify({
        version: 1,
        widgets: [
          { id: 'outputs', x: 0, y: 0, w: 6, h: 3 },
          { id: 'cost', x: 6, y: 0, w: 6, h: 3 },
        ],
      }),
    );
  }, storage);
  const initial = new URLSearchParams({ analysisCalculation: A, componentScope: inherited });
  await page.goto(root + '?' + initial);
  const output = page.locator('[data-widget=outputs] .dashboard-local-chip');
  const cost = page.locator('[data-widget=cost] .dashboard-local-chip');
  const openFilters = () =>
    page.getByRole('button', { name: 'Filtros de Movimientos', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Filtros de Movimientos', exact: true });
  const close = () => dialog.getByRole('button', { name: 'Listo', exact: true }).click();
  const costTitle = 'Filtros de Costo referencial conocido';
  const openCostFilters = () => page.getByRole('button', { name: costTitle, exact: true }).click();
  const costDialog = page.getByRole('dialog', { name: costTitle, exact: true });
  const costComponent = costDialog.getByRole('button', {
    name: 'Componente controlado',
    exact: true,
  });
  const closeCost = () => costDialog.getByRole('button', { name: 'Listo', exact: true }).click();
  const customize = () => page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  const save = () =>
    page.getByRole('button', { name: 'Guardar distribución', exact: true }).click();
  const conditions = (condition: string) =>
    JSON.stringify({ outputs: { componentScope: inherited, condition } });
  const bookmarkHas = (cardFilters: string, url: URL) =>
    url.searchParams.get('componentScope') === inherited &&
    url.searchParams.get('cardFilters') === cardFilters;

  await expect(cost).toContainText('FILTRO');
  await openFilters();
  await dialog.getByLabel('Condición', { exact: true }).selectOption('REPARADO');
  await close();
  await expect(page).toHaveURL((url) => bookmarkHas(conditions('REPARADO'), url));
  await expect(cost).toContainText('FILTRO');

  await customize();
  await openFilters();
  await dialog.getByLabel('Condición', { exact: true }).selectOption('NUEVO');
  await expect(dialog.getByLabel('Condición', { exact: true })).toHaveValue('NUEVO');
  await close();
  await openCostFilters();
  await expect(costComponent).toContainText('FILTRO');
  await closeCost();
  await expect(page).toHaveURL((url) => bookmarkHas(conditions('REPARADO'), url));
  await save();
  await expect(page).toHaveURL((url) => bookmarkHas(conditions('NUEVO'), url));

  await openFilters();
  await dialog.getByRole('button', { name: 'Restablecer filtros', exact: true }).click();
  await close();
  await expect(page).toHaveURL((url) => bookmarkHas('{"outputs":{}}', url));
  await page.reload();
  await expect(cost).toContainText('FILTRO');
  await expect(output).toHaveCount(0);

  await customize();
  await page.getByRole('button', { name: 'Quitar todos los filtros locales', exact: true }).click();
  await expect(page.getByText(/^Hay filtros en/)).toHaveCount(0);
  await openCostFilters();
  await expect(costComponent).toContainText('Todos los componentes');
  await closeCost();
  await expect(page).toHaveURL((url) => bookmarkHas('{"outputs":{}}', url));
  await save();
  await expect(page).toHaveURL(
    (url) => !url.searchParams.has('componentScope') && !url.searchParams.has('cardFilters'),
  );
  expect(writes).toEqual([]);
});

test('an extended demand card opens its canonical reader with the selected period and query', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  const card = 'doc_12_quantities';
  await page.addInitScript(
    ({ card, storage }) => {
      localStorage.setItem(
        storage,
        JSON.stringify({ version: 1, widgets: [{ id: card, x: 0, y: 0, w: 6, h: 4 }] }),
      );
    },
    { card, storage },
  );
  await page.route('**/analisis/panel/elemento?**', (route) =>
    route.fulfill({
      json: {
        available: true,
        reason: null,
        value: null,
        unit: 'UN',
        rows: [{ label: 'FILTRO QA', value: 4 }],
        columns: ['label', 'value'],
        sample: 1,
        total: 1,
        warnings: [],
        offset: 0,
        limit: 25,
        priced: 1,
        unpriced: 0,
        context: 'QA demanda',
        cutoff: null,
      },
    }),
  );
  const reads: URL[] = [];
  await page.route('**/proyeccion/preventiva/demanda?**', (route) => {
    const url = new URL(route.request().url());
    reads.push(url);
    return route.fulfill({
      json: { calculation_id: A, items: [], total: 0, offset: 0, limit: 50 },
    });
  });
  const cardFilters = JSON.stringify({ [card]: { horizon: 30, query: 'FILTRO*QA' } });
  const panel = root + '?' + new URLSearchParams({ analysisCalculation: A, cardFilters });
  await page.goto(panel);
  await page
    .locator(`[data-widget="${card}"]`)
    .getByRole('button', { name: 'Ver datos', exact: true })
    .click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Abrir consulta de origen', exact: true })
    .click();
  await expect(page).toHaveURL((url) => url.pathname === '/app/mantenimiento/programacion');
  await expect(
    page.getByRole('button', { name: 'Demanda de repuestos', exact: true }),
  ).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('combobox', { name: 'Período de demanda', exact: true })).toHaveValue(
    '30',
  );
  await expect(
    page.getByRole('textbox', { name: 'Buscar producto en demanda', exact: true }),
  ).toHaveValue('FILTRO*QA');
  await expect.poll(() => reads.length).toBeGreaterThan(0);
  const request = reads.at(-1)!.searchParams;
  expect([request.get('calculation_id'), request.get('period_days'), request.get('query')]).toEqual(
    [A, '30', 'FILTRO*QA'],
  );
  const current = new URL(page.url());
  const returnTo = new URL(current.searchParams.get('analysisReturn')!, current.origin);
  expect(returnTo.pathname).toBe(root);
  expect(returnTo.searchParams.get('cardFilters')).toBe(cardFilters);
  await page.getByRole('link', { name: 'Volver al Panel de análisis', exact: true }).click();
  await expect(page).toHaveURL(
    (url) => url.pathname === root && url.searchParams.get('cardFilters') === cardFilters,
  );
  await expect(
    page.locator(`[data-widget="${card}"]`).getByRole('button', { name: 'Ver datos', exact: true }),
  ).toBeVisible();
  expect(writes).toEqual([]);
});

test('paging an extended card keeps its data dialog and retries the selected page', async ({
  page,
}) => {
  await fixture(page);
  const card = 'doc_12_quantities';
  await page.addInitScript(
    ({ card, storage }) => {
      localStorage.setItem(
        storage,
        JSON.stringify({ version: 1, widgets: [{ id: card, x: 0, y: 0, w: 6, h: 4 }] }),
      );
    },
    { card, storage },
  );
  const started = deferResponse();
  const response = deferResponse();
  let fail = true;
  await page.route('**/analisis/panel/elemento?**', async (route) => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'));
    if (offset === 25 && fail) {
      started.resolve();
      await response.promise;
      return route.fulfill({ status: 503, json: { detail: 'Página temporalmente no disponible' } });
    }
    return route.fulfill({
      json: {
        available: true,
        reason: null,
        value: null,
        unit: 'UN',
        rows: [{ label: offset ? 'PRODUCTO PÁGINA 2' : 'PRODUCTO PÁGINA 1', value: 4 }],
        columns: ['label', 'value'],
        sample: 26,
        total: 26,
        warnings: [],
        offset,
        limit: 25,
        priced: 26,
        unpriced: 0,
        context: 'QA demanda',
        cutoff: null,
      },
    });
  });
  await page.goto(root + '?analysisCalculation=' + A);
  const openData = page
    .locator(`[data-widget="${card}"]`)
    .getByRole('button', { name: 'Ver datos', exact: true });
  await openData.click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('PRODUCTO PÁGINA 1')).toBeVisible();
  await dialog.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await started.promise;
  try {
    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole('status')).toContainText('Consultando datos');
    await expect(dialog.getByText('PRODUCTO PÁGINA 1')).toHaveCount(0);
  } finally {
    response.resolve();
  }
  await expect(dialog.getByRole('alert')).toContainText('Página temporalmente no disponible');
  fail = false;
  await dialog.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(dialog.getByText('PRODUCTO PÁGINA 2')).toBeVisible();
  await expect(dialog.getByText('26–26 de 26', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(openData).toBeFocused();
});

test('invalid local filters never broaden a query and remain removable', async ({ page }) => {
  const { reads } = await fixture(page);
  await page.goto(
    root +
      '?analysisCalculation=' +
      A +
      '&cardFilters=' +
      encodeURIComponent('{"preventive":{"condition":"NUEVO"}}'),
  );
  await expect(page.getByRole('alert')).toContainText('filtros de tarjeta inválidos');
  expect(reads.filter((u) => u.pathname.endsWith('/resumen'))).toHaveLength(0);
  await page.getByRole('button', { name: 'Restablecer filtros de tarjetas' }).click();
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
});

test('expanded panel and palette fit desktop, tablet and phone with usable local filters', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      .toBe(true);
    await page.screenshot({
      path: process.cwd() + '/../../data/local/dashboard-expansion/panel-' + width + '.png',
      fullPage: true,
    });
    await page.getByRole('button', { name: 'Filtros de Movimientos', exact: true }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      .toBe(true);
    await page.getByRole('dialog').getByRole('button', { name: 'Cerrar', exact: true }).click();
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await page
    .locator('.dashboard-palette-group summary')
    .filter({ hasText: 'Demanda de repuestos' })
    .click();
  await page.screenshot({
    path: process.cwd() + '/../../data/local/dashboard-expansion/palette-1440.png',
    fullPage: true,
  });
});

test('malformed inherited scope is actionable without a render error or unfiltered reads', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(
    root + '?analysisCalculation=' + A + '&componentScope=' + encodeURIComponent('{invalid'),
  );
  await expect(page.getByRole('alert')).toContainText('filtros de tarjeta inválidos');
  expect(reads.filter((u) => u.pathname.endsWith('/resumen'))).toHaveLength(0);
  expect(errors).toEqual([]);
  await page.getByRole('button', { name: 'Restablecer filtros de tarjetas' }).click();
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');
});

test('dashboard options can retry, recover the current publication and reject reversed dates', async ({
  page,
}) => {
  const { state, reads } = await fixture(page);
  state.invalid = true;
  await page.goto(`${root}?analysisCalculation=${B}`);
  await expect(page.getByText('Publicación no disponible', { exact: true })).toBeVisible();
  expect(reads.some((url) => url.pathname.endsWith('/resumen'))).toBe(false);
  state.invalid = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.locator('[data-widget=outputs]')).toContainText('200');

  state.invalid = true;
  await page.reload();
  await expect(page.getByText('Publicación no disponible', { exact: true })).toBeVisible();
  state.invalid = false;
  await page.getByRole('button', { name: 'Abrir versión actual', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`analysisCalculation=${A}`));
  await expect(page.locator('[data-widget=outputs]')).toContainText('125');

  reads.length = 0;
  await page.goto(
    `${root}?analysisCalculation=${A}&period=custom&dateFrom=2026-09-30&dateTo=2026-06-01`,
  );
  await expect(page.getByText('Revisa las fechas del período.', { exact: true })).toBeVisible();
  expect(reads.some((url) => url.pathname.endsWith('/resumen'))).toBe(false);
});

test('palette groups each category by visual type and searches types with wildcards', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Personalizar', exact: true }).click();
  await page
    .locator('.dashboard-palette-group summary')
    .filter({ hasText: 'Salidas de repuestos' })
    .click();
  const indicators = page.getByRole('group', {
    name: 'Indicadores de Salidas de repuestos',
    exact: true,
  });
  const bars = page.getByRole('group', {
    name: 'Gráficos de barras de Salidas de repuestos',
    exact: true,
  });
  const evolution = page.getByRole('group', {
    name: 'Gráficos de columnas y líneas de Salidas de repuestos',
    exact: true,
  });
  await expect(indicators.getByRole('checkbox')).toHaveCount(
    countType('Salidas de repuestos', 'Indicadores'),
  );
  await expect(bars.getByRole('checkbox')).toHaveCount(
    countType('Salidas de repuestos', 'Gráficos de barras'),
  );
  await expect(evolution.getByRole('checkbox')).toHaveCount(
    countType('Salidas de repuestos', 'Gráficos de columnas y líneas'),
  );
  const indicatorHeader = indicators.locator(':scope > summary');
  await indicatorHeader.click();
  await expect(indicators).not.toHaveAttribute('open', '');
  await expect(
    indicators.getByRole('checkbox', { name: 'Mostrar Movimientos', exact: true }),
  ).toBeHidden();
  await expect(
    bars.getByRole('checkbox', { name: 'Mostrar Impacto por familia', exact: true }),
  ).toBeVisible();
  await expect(page.locator('[data-widget=outputs]')).toBeVisible();
  await indicatorHeader.focus();
  await indicatorHeader.press('Enter');
  await expect(indicators).toHaveAttribute('open', '');
  await expect(
    indicators.getByRole('checkbox', { name: 'Mostrar Movimientos', exact: true }),
  ).toBeChecked();
  await indicatorHeader.press('Space');
  await expect(indicators).not.toHaveAttribute('open', '');
  await indicatorHeader.press('Space');
  await expect(indicators).toHaveAttribute('open', '');
  await page
    .locator('.dashboard-palette-group summary')
    .filter({ hasText: 'Costos referenciales' })
    .click();
  await expect(
    page
      .getByRole('group', { name: 'Indicadores de Costos referenciales', exact: true })
      .getByRole('checkbox'),
  ).toHaveCount(countType('Costos referenciales', 'Indicadores'));
  await expect(
    page.getByRole('group', { name: 'Gráficos de barras de Costos referenciales', exact: true }),
  ).toHaveCount(1);
  await page.getByRole('searchbox', { name: 'Buscar tarjeta' }).fill('*barras*');
  await expect(
    page.getByRole('complementary', { name: 'Elegir tarjetas' }).getByRole('checkbox'),
  ).toHaveCount(
    kinds.filter((id) =>
      (catalog[id].title + ' ' + cardVisualType(id)).toLowerCase().includes('barras'),
    ).length,
  );
  await expect(
    page.getByRole('group', { name: 'Indicadores de Salidas de repuestos', exact: true }),
  ).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'Mostrar Impacto por familia', exact: true }).check();
  await page.getByRole('button', { name: 'Guardar distribución', exact: true }).click();
  await expect(page.locator('[data-widget=families]')).toBeVisible();
  await expect(page.locator('[data-widget]')).toHaveCount(7);
});

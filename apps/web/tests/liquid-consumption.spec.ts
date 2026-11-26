import { expect, test } from './officeFixture';
import { deferResponse } from './navigationHelpers';

test('ranking, lazy monthly history, ERP evidence and mobile layout', async ({ page }) => {
  let historyCalls = 0;
  let evidenceCalls = 0;
  let rankingUnavailable = false;
  const optionReads: URL[] = [];
  const evidenceReads: URL[] = [];
  const reference = { value: 50, sample_count: 12, minimum_samples: 10 };
  const row = {
    padron: '101',
    family: 'FAMILIA A',
    unit: 'GLN',
    quantity: 7,
    distance_km: 700,
    rate_per_15000_km: 91.5,
    sites: ['CENTRAL', '__none__'],
    issues: [],
    status: 'comparable',
    rank: 1,
    family_rate: reference,
    fleet_rate: reference,
    family_quantity: reference,
    fleet_quantity: reference,
    family_difference_percent: 200,
    fleet_difference_percent: 200,
  };
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: {
          preventive_status: { calculation_id: 'qa', status: 'updated' },
          component_compatibility: { calculation_id: 'qa', status: 'updated' },
        },
        revisions: {},
        active: false,
        import: null,
      },
    }),
  );
  await page.route('**/analisis/sedes?**', (route) =>
    route.fulfill({
      json: {
        sites: [
          { value: 'CENTRAL', label: 'CENTRAL' },
          { value: '__none__', label: 'Sin sede' },
        ],
      },
    }),
  );
  await page.route('**/ficha/consumo-liquidos/**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/opciones')) {
      optionReads.push(url);
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          available: true,
          coverage_start: '2025-01-01',
          coverage_end: '2026-10-28',
          families: ['FAMILIA A'],
          liquids: [
            { id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN', 'LTR'] },
            { id: 'other', component: 'OTRO LÍQUIDO', system: 'MOTOR', units: ['GLN'] },
          ],
        },
      });
    }
    expect(url.searchParams.get('calculation_id')).toBe('qa');
    if (url.pathname.includes('/recientes/'))
      return route.fulfill({ status: 503, json: { detail: 'Salidas recientes no disponibles' } });
    if (url.pathname.endsWith('/ranking')) {
      if (rankingUnavailable)
        return route.fulfill({ status: 503, json: { detail: 'Ranking no disponible' } });
      const offset = Number(url.searchParams.get('offset'));
      const review = url.searchParams.get('view') === 'review';
      const rows = review
        ? [
            {
              ...row,
              padron: '103',
              status: 'review',
              rank: null,
              distance_km: 1250,
              issues: ['Falta lectura de referencia'],
              family_rate: { ...reference, value: null },
              family_difference_percent: null,
            },
          ]
        : offset
          ? [{ ...row, padron: '126', rank: 26 }]
          : url.searchParams.get('sort') === 'asc'
            ? [{ ...row, padron: '102', quantity: 0, rate_per_15000_km: 0, rank: 2 }]
            : [row];
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          date_from: '2026-10-22',
          date_to: '2026-10-28',
          activity_from: '2026-09-01',
          items: rows,
          total: review ? 1 : 26,
          comparable_count: 26,
          review_count: 1,
          offset,
          limit: 25,
        },
      });
    }
    if (url.pathname.endsWith('/salidas')) {
      evidenceCalls++;
      evidenceReads.push(url);
      const evidenceOffset = Number(url.searchParams.get('offset'));
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          items: [
            {
              day: '2026-10-28',
              source_row: 2,
              code: 'ERP-1',
              description:
                evidenceOffset >= 25 ? 'ACEITE MOTOR PÁGINA 2' : 'ACEITE MOTOR ERP 15W40',
              work_order: 'OT-1',
              quantity: 7,
              unit: 'GLN',
              original_quantity: evidenceOffset >= 25 ? 3 : null,
              original_unit: evidenceOffset >= 25 ? 'LTR' : null,
              assumed_unit: evidenceOffset >= 25 ? 'GLN' : null,
              site: evidenceOffset >= 25 ? '__none__' : null,
              issue: evidenceOffset >= 25 ? 'Unidad inferida por el origen' : '',
            },
          ],
          total: 26,
          offset: evidenceOffset,
          limit: 25,
        },
      });
    }
    historyCalls++;
    const count = Number(url.searchParams.get('months'));
    return route.fulfill({
      json: {
        calculation_id: 'qa',
        padron: '101',
        items: Array.from({ length: count }, (_, i) => ({
          date_from: `2026-${String(11 - count + i).padStart(2, '0')}-01`,
          date_to: i === count - 2 ? '2026-09-30' : '2026-10-28',
          partial: i === count - 1,
          no_distance_in_month: i === count - 2,
          consumption:
            i === 0
              ? {
                  ...row,
                  rate_per_15000_km: null,
                  family_rate: { ...reference, value: null },
                  window_start: '2026-08-01',
                  window_end: '2026-08-30',
                  issues: ['Lectura pendiente'],
                }
              : row,
        })),
      },
    });
  });
  await page.goto('/app/ficha/consumo-liquidos');
  await expect(page).toHaveURL(/\/app\/flota\/consumo-liquidos/);
  const workspace = page.locator('.fleet-liquids');
  await expect(workspace.getByLabel('Unidad', { exact: true })).toHaveCount(0);
  await expect(workspace.getByLabel('Periodo')).toHaveCount(0);
  await expect(workspace.getByText('en los últimos 15.000 km', { exact: true })).toBeVisible();
  await expect(workspace.getByLabel('Hasta')).toHaveValue('2026-10-28');
  await expect(
    workspace.getByText(/Solo buses con recorrido del 1 set\. 2026 al 28 oct\. 2026/),
  ).toBeVisible();
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 101', exact: true }),
  ).toBeVisible();
  expect(historyCalls).toBe(0);
  expect(optionReads.filter((url) => url.searchParams.has('calculation_id'))).toHaveLength(0);
  expect(evidenceCalls).toBe(0);
  await workspace
    .getByRole('button', { name: 'Abrir consumo del padrón 101', exact: true })
    .click();
  const dialog = page.getByRole('dialog');
  await expect(
    dialog.getByRole('img', { name: 'Evolución mensual del padrón, su familia y la flota' }),
  ).toBeVisible();
  expect(historyCalls).toBeGreaterThan(0);
  expect(evidenceCalls).toBe(0);
  await dialog.getByLabel('Histórico', { exact: true }).selectOption('3');
  await expect(dialog.locator('tbody tr')).toHaveCount(3);
  const months = dialog
    .getByRole('group', { name: 'Consultar valores por mes' })
    .getByRole('button');
  await expect(months).toHaveCount(3);
  await page.mouse.move(0, 0);
  await months.first().focus();
  await expect(dialog.getByRole('tooltip')).toContainText('Sin tasa comparable');
  await expect(dialog.getByRole('tooltip')).toContainText('Referencia insuficiente');
  await expect(dialog.getByRole('tooltip')).toContainText('Lectura pendiente');
  await expect(dialog.getByRole('tooltip')).toContainText('Ventana del bus');
  await months.first().press('End');
  await expect(months.last()).toBeFocused();
  await months.last().press('Home');
  await expect(months.first()).toBeFocused();
  await months.first().press('ArrowRight');
  await expect(months.nth(1)).toBeFocused();
  await expect(dialog.getByRole('tooltip')).toBeVisible();
  await months.nth(1).press('Escape');
  await expect(dialog.getByRole('tooltip')).toHaveCount(0);
  await expect(dialog).toBeVisible();
  const inactive = dialog.getByRole('row').filter({ hasText: '2026-09' });
  await expect(inactive.getByRole('cell', { name: '0 Sin recorrido en el mes' })).toBeVisible();
  const active = dialog.getByRole('row').filter({ hasText: '2026-10' });
  await expect(active.getByRole('cell', { name: /91[.,]5/, exact: true })).toBeVisible();
  await expect(dialog.getByTitle('CENTRAL · Sin sede')).toHaveText(
    'Varias sedes · CENTRAL · Sin sede',
  );
  await months.last().hover();
  await dialog.getByRole('button', { name: /Consultar sep?tiembre de 2026/ }).hover();
  const tooltip = dialog.getByRole('tooltip');
  await expect(tooltip.getByText('0 GLN', { exact: true })).toBeVisible();
  await expect(tooltip.getByText('Sin recorrido registrado en el mes.')).toBeVisible();
  await inactive.getByRole('button', { name: 'Ver salidas del mes' }).click();
  await expect(dialog.getByText('ACEITE MOTOR ERP 15W40')).toBeVisible();
  expect(evidenceReads.at(-1)?.searchParams.get('date_from')).toBe('2026-09-01');
  expect(evidenceReads.at(-1)?.searchParams.get('date_to')).toBe('2026-09-30');
  await active.getByRole('cell').first().click();
  await expect(page).toHaveURL(/[?&]liquidOutputFrom=2026-10-01/);
  await expect(active.getByRole('button', { name: 'Ver salidas de la ventana' })).toBeFocused();
  await dialog.getByRole('button', { name: 'Ocultar salidas' }).click();
  await dialog.getByRole('button', { name: 'Salidas de los últimos 15.000 km' }).click();
  await expect(dialog.getByText('ACEITE MOTOR ERP 15W40')).toBeVisible();
  const bookmark = page.url();
  expect(new URL(bookmark).searchParams.get('vehicle')).toBe('101');
  await page.reload();
  await expect(dialog.getByText('ACEITE MOTOR ERP 15W40')).toBeVisible();
  await expect(page).toHaveURL(bookmark);
  await page.goto(bookmark + '&liquidOutputOffset=1');
  const evidencePrevious = dialog.getByRole('button', { name: 'Página anterior', exact: true });
  await evidencePrevious.click();
  await expect(page).not.toHaveURL(/[?&]liquidOutputOffset=/);
  await expect(evidencePrevious).toBeDisabled();
  await dialog.getByRole('button', { name: 'Página siguiente', exact: true }).click();
  await expect(page).toHaveURL(/[?&]liquidOutputOffset=25/);
  await expect(dialog.getByText('ACEITE MOTOR PÁGINA 2', { exact: true })).toBeVisible();
  await expect(dialog.getByTitle('Original ERP: 3 LTR')).toContainText('Unidad asumida · GLN');
  await expect(dialog.getByText('Unidad inferida por el origen', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Sin sede', { exact: true })).toBeVisible();
  await evidencePrevious.click();
  await expect(dialog.getByText('ACEITE MOTOR ERP 15W40', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 101', exact: true }),
  ).toBeFocused();
  await workspace.getByRole('button', { name: 'Abrir consumo del padrón 101' }).click();
  await dialog.getByRole('button', { name: 'Ver salidas recientes' }).click();
  await expect(page).toHaveURL(/[?&]recentVehicle=101(?:&|$)/);
  await expect(page).not.toHaveURL(/[?&]vehicle=/);
  await expect(
    workspace.getByRole('button', { name: 'Salidas recientes', exact: true }),
  ).toBeFocused();
  await page.goBack();
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');
  const pager = workspace.getByRole('navigation', { name: 'Páginas del consumo' });
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/[?&]offset=25(?:&|$)/);
  await expect(pager).toContainText('26–26 de 26');
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 126' }),
  ).toBeVisible();
  await pager.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(page).toHaveURL(/[?&]offset=0(?:&|$)/);
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 101' }),
  ).toBeVisible();
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await workspace.getByRole('button', { name: /^Por revisar/ }).click();
  await expect(page).toHaveURL(/[?&]view=review(?:&|$)/);
  await expect(page).not.toHaveURL(/offset=/);
  const review = workspace.getByRole('button', { name: 'Abrir consumo del padrón 103' });
  await expect(review).toContainText('Sin tasa comparable');
  await expect(review).toContainText('Falta lectura de referencia');
  await expect(review).toContainText('Referencia insuficiente');
  await workspace.getByRole('button', { name: /^Ranking/ }).click();
  rankingUnavailable = true;
  await workspace.getByPlaceholder('Padrón o familia…').fill('FAMI*');
  await expect(workspace.getByRole('alert')).toContainText('Ranking no disponible');
  rankingUnavailable = false;
  await workspace.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(
    workspace.getByRole('button', { name: 'Abrir consumo del padrón 101' }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await workspace.getByRole('button', { name: /^Filtros/ }).click();
  await expect(workspace.getByLabel('Líquido')).toBeVisible();
  const order = workspace.getByRole('combobox', { name: 'Orden', exact: true });
  await order.selectOption('asc');
  await expect(page).toHaveURL(/[?&]sort=asc(?:&|$)/);
  const low = workspace.getByRole('button', { name: 'Abrir consumo del padrón 102' });
  await expect(low.getByText('0 GLN', { exact: true })).toBeVisible();
  await page.reload();
  await expect(order).toHaveValue('asc');
  await expect(low).toBeVisible();
  await workspace.getByRole('button', { name: /^Filtros/ }).click();
  await workspace.getByLabel('Líquido').selectOption('other');
  await expect(page).toHaveURL(/[?&]liquid=other(?:&|$)/);
  await workspace.getByLabel('Hasta', { exact: true }).fill('2026-10-20');
  await expect(page).toHaveURL(/[?&]until=2026-10-20(?:&|$)/);
  await workspace.getByRole('button', { name: /^Quitar Hasta:/ }).click();
  await expect(workspace.getByLabel('Hasta', { exact: true })).toHaveValue('2026-10-28');
  await workspace.getByRole('button', { name: 'Sede de la salida', exact: true }).click();
  await workspace.getByRole('checkbox', { name: 'Sin sede', exact: true }).check();
  await expect(workspace.getByText(/Ventanas con salidas en Sin sede/)).toBeVisible();
  await page.keyboard.press('Escape');
  await workspace.getByRole('button', { name: 'Familia', exact: true }).click();
  await workspace.getByRole('checkbox', { name: 'FAMILIA A', exact: true }).check();
  await expect(workspace.getByRole('button', { name: 'Quitar Familia: FAMILIA A' })).toBeVisible();
  await page.keyboard.press('Escape');
  await workspace.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page).not.toHaveURL(/[?&](site|family|until|query)=/);
  await expect(page).toHaveURL(/[?&]liquid=other(?:&|$)/);
  await workspace.getByLabel('Hasta', { exact: true }).fill('2026-11-02');
  await expect(workspace.getByRole('alert')).toContainText(
    'Selecciona una fecha dentro de la cobertura disponible',
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.goto('/app/flota/consumo-liquidos?liquidCalculation=qa&liquid=oil&vehicle=104');
  await expect(dialog.getByRole('heading', { name: 'Padrón 104 · ACEITE MOTOR' })).toBeVisible();
  await expect(dialog).toContainText('Ventana completa');
});

for (const hasSelection of [true, false]) {
  test(`a late refresh ${hasSelection ? 'keeps an available liquid' : 'uses the default when the selected liquid disappeared'}`, async ({
    page,
  }) => {
    const latest = deferResponse();
    const initialLiquids = [
      { id: 'coolant', component: 'REFRIGERANTE' },
      { id: 'oil', component: 'ACEITE MOTOR' },
      { id: 'other', component: 'OTRO LÍQUIDO' },
    ];
    const reads: URL[] = [];
    await page.route('**/preventivos/publicaciones/estado', (route) =>
      route.fulfill({
        json: {
          active: false,
          revisions: {},
          import: null,
          publications: { preventive_status: { calculation_id: 'old', status: 'updated' } },
        },
      }),
    );
    await page.route('**/ficha/consumo-liquidos/opciones**', async (route) => {
      const pinned = new URL(route.request().url()).searchParams.get('calculation_id');
      if (!pinned) await latest.promise;
      const calculation = pinned || 'new';
      const liquids =
        calculation === 'old' || hasSelection
          ? initialLiquids
          : initialLiquids.filter((liquid) => liquid.id !== 'other');
      return route.fulfill({
        json: {
          calculation_id: calculation,
          available: true,
          coverage_start: '2026-01-01',
          coverage_end: calculation === 'old' || hasSelection ? '2026-10-28' : '2026-10-21',
          families: [],
          liquids: liquids.map((liquid) => ({ ...liquid, system: 'MOTOR', units: ['GLN'] })),
        },
      });
    });
    await page.route('**/analisis/sedes?**', (route) => route.fulfill({ json: { sites: [] } }));
    await page.route('**/ficha/consumo-liquidos/ranking?**', (route) => {
      const url = new URL(route.request().url());
      reads.push(url);
      return route.fulfill({
        json: {
          calculation_id: url.searchParams.get('calculation_id'),
          items: [],
          total: 0,
          offset: 0,
          limit: 25,
          date_from: '2026-10-01',
          date_to: url.searchParams.get('date_to'),
          comparable_count: 0,
          review_count: 0,
        },
      });
    });
    await page.goto(
      '/app/flota/consumo-liquidos?liquidCalculation=old&liquid=coolant&until=2026-10-20',
    );
    const workspace = page.getByRole('region', { name: 'Consumo de líquidos' });
    const refresh = workspace.getByRole('button', { name: 'Actualizar datos', exact: true });
    await expect(refresh).toBeEnabled();
    await refresh.click();
    await expect(refresh).toBeDisabled();
    const liquid = workspace.getByRole('combobox', { name: 'Líquido', exact: true });
    const until = workspace.getByLabel('Hasta', { exact: true });
    await liquid.selectOption('other');
    await until.fill('2026-10-22');
    await expect(page).toHaveURL(/liquid=other.*until=2026-10-22/);
    latest.resolve();
    await expect(page).toHaveURL(/[?&]liquidCalculation=new(?:&|$)/);
    const selected = hasSelection ? 'other' : 'oil';
    const end = hasSelection ? '2026-10-22' : '2026-10-21';
    await expect(liquid).toHaveValue(selected);
    await expect(until).toHaveValue(end);
    await expect
      .poll(() =>
        reads
          .filter((url) => url.searchParams.get('calculation_id') === 'new')
          .map((url) => [url.searchParams.get('liquid_id'), url.searchParams.get('date_to')]),
      )
      .toEqual([[selected, end]]);
    expect(new URL(page.url()).searchParams.get('until')).toBe(hasSelection ? end : null);
  });
}

test('unprepared publication remains pending and explicit refresh can prepare the same version', async ({
  page,
}) => {
  let available = false;
  let optionsCalls = 0;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        active: false,
        revisions: {},
        import: null,
        publications: { preventive_status: { calculation_id: 'old', status: 'updated' } },
      },
    }),
  );
  await page.route('**/ficha/consumo-liquidos/opciones**', (route) => {
    optionsCalls++;
    return route.fulfill({
      json: {
        calculation_id: 'old',
        available,
        liquids: available
          ? [{ id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN'] }]
          : [],
        families: [],
        coverage_start: available ? '2026-01-01' : null,
        coverage_end: available ? '2026-10-28' : null,
      },
    });
  });
  await page.route('**/ficha/consumo-liquidos/ranking?**', (route) =>
    route.fulfill({
      json: {
        calculation_id: 'old',
        date_from: '2026-01-01',
        date_to: '2026-10-28',
        items: [],
        total: 0,
        comparable_count: 0,
        review_count: 0,
        offset: 0,
        limit: 25,
      },
    }),
  );
  await page.goto('/app/ficha/consumo-liquidos');
  await expect(page.getByText('Pendiente de cálculo', { exact: true })).toBeVisible();
  await expect(page.getByRole('table')).toHaveCount(0);
  await expect(page).toHaveURL(/liquidCalculation=old/);
  const initialCalls = optionsCalls; // StrictMode can cancel an initial development probe.
  available = true;
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(
    page.getByText('Sin buses comparables para estos filtros', { exact: true }),
  ).toBeVisible();
  await expect(page.getByText('Pendiente de cálculo', { exact: true })).toHaveCount(0);
  expect(optionsCalls - initialCalls).toBe(1);
});

test('recent outputs open the ranking before filtered detail and work orders', async ({ page }) => {
  let rankingReads = 0;
  let comparisonReads = 0;
  const evidenceReads: URL[] = [];
  const family = { value: 0.8, sample_count: 20, minimum_samples: 3 };
  const fleet = { value: 0.4, sample_count: 308, minimum_samples: 10 };
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({ json: { publications: {}, active: false, revisions: {}, import: null } }),
  );
  await page.route('**/ficha/consumo-liquidos/**', (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/opciones')) {
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          available: true,
          coverage_start: '2026-01-01',
          coverage_end: '2026-11-17',
          families: ['FAMILIA A'],
          liquids: [
            { id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN'] },
            { id: 'other', component: 'OTRO LÍQUIDO', system: 'MOTOR', units: ['GLN'] },
          ],
        },
      });
    }
    expect(url.searchParams.get('calculation_id')).toBe('qa');
    if (url.pathname.endsWith('/recientes/ranking')) {
      const bus = { padron: '566', family: 'FAMILIA A', quantity: 8, rank: 2 };
      const filtered = url.searchParams.get('query') === '5*6';
      const offset = Number(url.searchParams.get('offset'));
      const items = filtered
        ? [bus]
        : offset
          ? [{ ...bus, padron: '130', quantity: 5, rank: 3 }]
          : [{ ...bus, padron: '107', quantity: 10, rank: 1 }, bus];
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          date_from: '2026-11-04',
          date_to: '2026-11-17',
          items,
          total: filtered ? 1 : 3,
          offset,
          limit: 2,
        },
      });
    }
    if (url.pathname.endsWith('/recientes/padrones/566')) {
      comparisonReads++;
      const days = Number(url.searchParams.get('days'));
      const first = 18 - days;
      const day = (n: number) => `2026-11-${String(n).padStart(2, '0')}`;
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          padron: '566',
          family: 'FAMILIA A',
          date_from: day(first),
          date_to: day(17),
          total: { quantity: 8, family_quantity: family, fleet_quantity: fleet, distance_km: 690 },
          items: Array.from({ length: days }, (_, i) => ({
            day: day(i + first),
            quantity: i + first === 12 ? 8 : i + first === 14 ? -3 : i === 0 ? null : 0,
            family_quantity: family,
            fleet_quantity: fleet,
            distance_km: 70,
          })),
        },
      });
    }
    if (url.pathname.endsWith('/566/salidas')) {
      evidenceReads.push(url);
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          total: 1,
          offset: 0,
          limit: 25,
          items: [
            {
              day: '2026-11-12',
              source_row: 24,
              code: 'ERP-1',
              description: 'ACEITE MOTOR ERP 15W40',
              work_order: 'OT-12',
              quantity: 8,
              unit: 'GLN',
              issue: '',
            },
          ],
        },
      });
    }
    if (url.pathname.endsWith('/ranking')) {
      rankingReads++;
      return route.fulfill({
        json: { items: [], total: 0, comparable_count: 0, review_count: 0, offset: 0, limit: 25 },
      });
    }
    return route.abort();
  });
  await page.goto('/app/flota/consumo-liquidos?liquidView=recent');
  const recent = page.getByRole('region', { name: 'Salidas recientes' });
  const rows = recent.getByRole('list', { name: 'Ranking por padrón' }).getByRole('button');
  await expect(rows.first()).toHaveAccessibleName('Abrir salidas del padrón 107');
  await expect(rows).toHaveCount(2);
  expect(comparisonReads).toBe(0);
  const pages = recent.getByRole('navigation', {
    name: 'Páginas del ranking de salidas recientes',
  });
  await pages.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/[?&]recentOffset=2(?:&|$)/);
  await expect(rows.first()).toHaveAccessibleName('Abrir salidas del padrón 130');
  await recent.getByRole('combobox', { name: /^Líquido/ }).selectOption('other');
  await expect(page).not.toHaveURL(/[?&]recentOffset=/);
  await expect(rows.first()).toHaveAccessibleName('Abrir salidas del padrón 107');
  const search = recent.getByRole('searchbox', { name: 'Buscar padrón', exact: true });
  await search.fill('5*6');
  await expect(rows).toHaveCount(1);
  await rows.first().click();
  await expect(recent.getByRole('heading', { name: 'Total de los últimos 14 días' })).toBeVisible();
  await expect(
    recent
      .getByRole('img', { name: /^Evolución diaria/ })
      .locator('text')
      .filter({ hasText: /^-3$/ }),
  ).toHaveCount(1);
  const days = recent.getByRole('group', { name: 'Consultar valores por día' });
  await expect(days.getByRole('button')).toHaveCount(14);
  await days.getByRole('button').first().hover();
  await expect(recent.getByRole('tooltip')).toContainText('Cantidad por revisar');
  await days.getByRole('button', { name: /12 nov/ }).click();
  await expect(recent.getByRole('combobox', { name: 'Día', exact: true })).toHaveValue(
    '2026-11-12',
  );
  expect(evidenceReads).toHaveLength(0);
  await recent.getByRole('button', { name: 'Ver salidas del día' }).click();
  await expect(
    recent.getByRole('table', { name: 'Salidas del líquido' }).getByText('OT-12'),
  ).toBeVisible();
  expect(evidenceReads[0].searchParams.get('date_from')).toBe('2026-11-12');
  expect(evidenceReads[0].searchParams.get('date_to')).toBe('2026-11-12');
  await recent.getByRole('combobox', { name: 'Período' }).selectOption('7');
  await expect(days.getByRole('button')).toHaveCount(7);
  await page.reload();
  await expect(recent.getByRole('heading', { name: 'Total de los últimos 7 días' })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await recent.getByRole('combobox', { name: 'Período' }).selectOption('14');
  await expect(days.getByRole('button', { name: /17 nov/ })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect
    .poll(() => recent.locator('.liquid-chart-scroll').evaluate((el) => el.scrollLeft))
    .toBeGreaterThan(0);
  await recent.getByRole('button', { name: 'Volver al ranking', exact: true }).click();
  await expect(search).toHaveValue('5*6');
  await expect(search).toBeFocused();
  await expect(rows).toHaveCount(1);
  expect(rankingReads).toBe(0);
  await page.getByRole('button', { name: 'Últimos 15.000 km', exact: true }).click();
  await expect(
    page.getByText('Sin buses comparables para estos filtros', { exact: true }),
  ).toBeVisible();
  expect(rankingReads).toBeGreaterThan(0);
});

test('recent liquid ranking waits for shared coverage and retries without loading a bus detail', async ({
  page,
}) => {
  let covered = false;
  let healthy = false;
  const reads: URL[] = [];
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({ json: { publications: {}, active: false, revisions: {} } }),
  );
  await page.route('**/ficha/consumo-liquidos/**', (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/opciones')) {
      return route.fulfill({
        json: {
          calculation_id: 'qa',
          available: true,
          coverage_start: covered ? '2026-01-01' : null,
          coverage_end: covered ? '2026-11-17' : null,
          families: ['VW'],
          liquids: [{ id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN'] }],
        },
      });
    }
    reads.push(url);
    if (!healthy)
      return route.fulfill({
        status: 503,
        json: { detail: 'Ranking temporalmente no disponible' },
      });
    return route.fulfill({
      json: {
        calculation_id: 'qa',
        date_from: '2026-11-04',
        date_to: '2026-11-17',
        items: [{ padron: '566', family: 'VW', quantity: 8, rank: 1 }],
        total: 1,
        offset: 0,
        limit: 25,
      },
    });
  });
  await page.goto('/app/flota/consumo-liquidos?liquidView=recent&liquid=oil');
  const recent = page.getByRole('region', { name: 'Salidas recientes' });
  await expect(
    recent.getByText('No hay salidas y kilometraje publicados para un período común'),
  ).toBeVisible();
  expect(reads).toEqual([]);

  covered = true;
  await page.reload();
  await expect(recent.getByText('Ranking temporalmente no disponible')).toBeVisible();
  healthy = true;
  await recent.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(recent.getByRole('button', { name: 'Abrir salidas del padrón 566' })).toBeVisible();
  expect(reads.every(({ pathname }) => pathname.endsWith('/recientes/ranking'))).toBe(true);
  expect(reads.at(-1)?.searchParams.get('liquid_id')).toBe('oil');
});

test('liquid options and refresh report independent recoverable errors', async ({ page }) => {
  let optionsError = 'No se pudo consultar el catálogo de líquidos';
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({ json: { publications: {}, active: false, revisions: {} } }),
  );
  await page.route('**/ficha/consumo-liquidos/opciones**', (route) => {
    if (optionsError) return route.fulfill({ status: 503, json: { detail: optionsError } });
    return route.fulfill({
      json: {
        calculation_id: 'qa',
        available: true,
        coverage_start: '2026-01-01',
        coverage_end: '2026-11-17',
        families: ['VW'],
        liquids: [{ id: 'oil', component: 'ACEITE MOTOR', system: 'MOTOR', units: ['GLN'] }],
      },
    });
  });
  await page.route('**/ficha/consumo-liquidos/ranking?*', (route) =>
    route.fulfill({
      json: { items: [], total: 0, comparable_count: 0, review_count: 0, offset: 0, limit: 25 },
    }),
  );
  await page.goto('/app/flota/consumo-liquidos');
  const scope = page.getByRole('region', { name: 'Consumo de líquidos', exact: true });
  await expect(scope.getByText(optionsError)).toBeVisible();
  optionsError = '';
  await scope.getByRole('button', { name: 'Reintentar', exact: true }).click();
  const empty = scope.getByText('Sin buses comparables para estos filtros', { exact: true });
  await expect(empty).toBeVisible();

  optionsError = 'No se pudo actualizar esta publicación';
  await scope.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(scope.getByText(optionsError)).toBeVisible();
  await expect(empty).toBeVisible();
  const previous = page.url();
  optionsError = '';
  await scope.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(scope.getByText('No se pudo actualizar esta publicación')).toHaveCount(0);
  await expect(page).toHaveURL(previous);
});

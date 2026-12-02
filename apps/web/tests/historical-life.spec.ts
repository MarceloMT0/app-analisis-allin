import { expect, test, type Page } from './officeFixture';

const components = [
  { component: 'ALTERNADOR', system: 'ELÉCTRICO' },
  { component: 'ABRAZADERA QA', system: '' },
];

async function fixture(page: Page, outputInterval = false, paginated = false) {
  const writes: string[] = [];
  await page.route('**/analisis/vida-historica**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().method());
      return route.fulfill({ status: 405 });
    }
    const url = new URL(route.request().url());
    const component = url.searchParams.get('component');
    const system = url.searchParams.get('system');
    const selected = components.find(
      (item) => item.component === component && item.system === system,
    );
    if (component && system === null)
      return route.fulfill({
        status: 422,
        json: { detail: 'Selecciona componente y sistema juntos.' },
      });
    if (component && !selected)
      return route.fulfill({
        status: 404,
        json: { detail: 'No hay historial publicado para ese componente y sistema.' },
      });
    const summary = (condition = 'GLOBAL') => ({
      family: url.searchParams.get('family') || '',
      code: url.searchParams.getAll('code').length === 1 ? url.searchParams.get('code') : '',
      condition,
      metric_kind: outputInterval ? 'output_interval' : 'observed_life',
      quantity_rates: outputInterval
        ? [
            {
              unit: 'LT',
              total_quantity: 100,
              total_distance_km: 20000,
              intervals: 4,
              affected_vehicles: 2,
              rate_per_15000_km: 75,
            },
            {
              unit: 'GL',
              total_quantity: 2,
              total_distance_km: 10000,
              intervals: 2,
              affected_vehicles: 1,
              rate_per_15000_km: null,
            },
          ]
        : [],
      quantity_missing_intervals: outputInterval ? 1 : 0,
      valid_intervals: 9,
      excluded_intervals: 1,
      affected_vehicles: 5,
      unattributed_intervals: 0,
      median_km: condition === 'REPARADO' ? 24000 : 38000,
      p25_km: 20000,
      p75_km: 41000,
      minimum_km: 18000,
      maximum_km: 48000,
      frequency_min_km: 40000,
      frequency_max_km: 40000,
      missing_references: 0,
    });
    if (url.pathname.endsWith('/intervalos')) {
      const excluded = url.searchParams.get('valid') === 'false';
      const offset = Number(url.searchParams.get('offset'));
      const total = paginated ? 21 : 1;
      const count = Math.min(20, total - offset);
      return route.fulfill({
        json: {
          items: Array.from({ length: count }, (_, index) => {
            const id = offset + index + 1;
            return {
              id,
              padron: 'QA-' + String(id).padStart(3, '0'),
              family: 'FAMILIA QA',
              code: 'ALT.N',
              condition: 'NUEVO',
              start_date: '2026-01-01',
              end_date: '2026-03-01',
              start_km: 100000,
              end_km: excluded ? null : 138000,
              distance_km: excluded ? null : 38000,
              valid: !excluded,
              issue: excluded ? 'Falta kilometraje válido en un extremo del intervalo.' : '',
              start_work_order: 'OT-INICIO',
              end_work_order: 'OT-FIN',
              start_codes: ['ALT.N'],
              end_codes: ['ALT.R'],
              start_description: 'ALTERNADOR ERP',
              end_description: 'ALTERNADOR REPARADO ERP',
              event_resolution: 'Codigo unico',
              quantity_applicable: outputInterval,
              start_quantities: outputInterval
                ? [
                    { unit: 'LT', quantity: 12.5 },
                    { unit: '', quantity: 1, issue: 'Unidad pendiente' },
                  ]
                : [],
            };
          }),
          total,
          offset,
          limit: 20,
          calculation_id: '00000000-0000-0000-0000-000000000001',
        },
      });
    }
    const condition = url.searchParams.get('condition') || 'GLOBAL';
    return route.fulfill({
      json: {
        rules_version: 'historical-life-v5',
        selection_required: !selected,
        component: selected?.component ?? '',
        system: selected?.system ?? '',
        summary: summary(condition),
        comparisons: ['GLOBAL', 'NUEVO', 'REPARADO'].map((c) => summary(c)),
        items: selected
          ? [
              { ...summary('NUEVO'), family: 'FAMILIA QA', code: 'ALT.N' },
              {
                ...summary('REPARADO'),
                family: 'FAMILIA QA',
                code: 'ALT.R',
                median_km: null,
                valid_intervals: 2,
              },
            ]
          : [],
        total: selected ? 2 : 0,
        offset: 0,
        limit: 30,
        minimum_intervals: 4,
        component_options: components,
        families: ['FAMILIA QA'],
        codes: ['ALT.N', 'ALT.R'],
        code_descriptions: { 'ALT.N': 'Alternador nuevo', 'ALT.R': 'Alternador reparado' },
        condition,
        group_by: url.searchParams.get('group_by') || 'family',
        cutoff_date: '2026-09-30',
        batch_key: 'QA',
        calculation_id: '00000000-0000-0000-0000-000000000001',
        calculated_at: '2026-10-01T00:00:00Z',
      },
    });
  });
  return writes;
}

test('selects a component without a system and opens its interval evidence', async ({ page }) => {
  await fixture(page);
  await page.route('**/analisis/sedes?**', (route) =>
    route.fulfill({ json: { sites: [{ value: 'CENTRAL', label: 'CENTRAL' }] } }),
  );
  await page.goto('/app/flota/estado-piezas/historico');
  const picker = page.getByRole('button', { name: 'Componentes controlados', exact: true });
  await picker.click();
  await page.getByRole('option', { name: 'ABRAZADERA QA' }).click();
  await expect(picker).toContainText('ABRAZADERA QA');
  await expect(page.getByRole('heading', { name: 'Por familia', exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('system')).toBe('');
  await page.getByRole('button', { name: 'Ver todos los intervalos', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Intervalos · ABRAZADERA QA' })).toContainText(
    'OT-INICIO',
  );
  await page.keyboard.press('Escape');
  await page
    .getByRole('region', { name: 'Comparación por condición' })
    .getByRole('button', { name: /^Reparado/ })
    .click();
  await expect(page).toHaveURL(/[?&]condition=REPARADO(?:&|$)/);
  await page.getByRole('button', { name: 'Quitar Condición: Reparado' }).click();
  await page.getByRole('button', { name: 'Sede de la salida', exact: true }).click();
  await page.getByRole('checkbox', { name: 'CENTRAL', exact: true }).click();
  await expect(page).toHaveURL(/[?&]site=CENTRAL(?:&|$)/);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page).not.toHaveURL(/[?&](site|condition|historyDetail)=/);
  expect(new URL(page.url()).searchParams.get('system')).toBe('');
});

test('an invalid history link still lets the user choose a different component', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/flota/estado-piezas/historico?component=OBSOLETO&system=OTRO');
  const error = page.getByText('No hay historial publicado para ese componente y sistema.');
  await expect(error).toHaveCount(1);
  const picker = page.getByRole('button', { name: 'Componentes controlados', exact: true });
  await picker.click();
  await page.getByRole('option', { name: /ALTERNADOR/ }).click();
  await expect(page.getByRole('heading', { name: 'Por familia', exact: true })).toBeVisible();
  await expect(error).toHaveCount(0);
});

test('supplied movement sites do not inherit the site lookup error of another reader', async ({
  page,
}) => {
  await fixture(page);
  let lookups = 0;
  let hasAvailability = false;
  await page.route('**/analisis/sedes?**', (route) => {
    lookups++;
    if (hasAvailability) return route.fulfill({ json: { sites: [], sites_available: false } });
    return route.fulfill({ status: 503, json: { detail: 'Sedes temporalmente no disponibles' } });
  });
  await page.route('**/analisis/movimientos?**', (route) =>
    route.fulfill({
      json: {
        calculation_id: '00000000-0000-0000-0000-000000000001',
        source_calculation_id: '00000000-0000-0000-0000-000000000001',
        calculated_at: null,
        items: [],
        total: 0,
        offset: 0,
        limit: 25,
        options: {
          families: [],
          systems: [],
          components: [],
          padrones: [],
          sites: [{ value: 'CENTRAL', label: 'Sede local de Movimientos' }],
          sites_available: true,
        },
      },
    }),
  );
  await page.goto('/app/flota/estado-piezas/historico?component=ALTERNADOR&system=ELÉCTRICO');
  const retry = page.getByRole('button', { name: 'Reintentar sedes' });
  await expect(retry).toBeVisible();
  await page.getByRole('link', { name: 'Datos', exact: true }).click();
  await page.getByRole('link', { name: 'Salidas ERP', exact: true }).click();
  await page.getByRole('button', { name: /Más filtros/ }).click();
  await page.getByRole('button', { name: 'Sede de la salida' }).click();
  await expect(page.getByRole('checkbox', { name: 'Sede local de Movimientos' })).toBeVisible();
  await expect(retry).toHaveCount(0);
  expect(lookups).toBe(1);

  await page.goto('/app/flota/estado-piezas/historico?component=ALTERNADOR&system=ELÉCTRICO');
  await expect(retry).toBeVisible();
  hasAvailability = true;
  await retry.click();
  await expect(page.getByText('Sede no disponible en esta publicación')).toBeVisible();
  await expect(retry).toHaveCount(0);
  expect(lookups).toBe(3);
});

test('canonical history preserves filters and opens excluded evidence with keyboard', async ({
  page,
}) => {
  const writes = await fixture(page);
  const reads: URL[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/analisis/vida-historica') reads.push(url);
  });
  await page.goto('/app/analisis/vida-historica');
  await expect(page).toHaveURL(/\/app\/flota\/estado-piezas\/historico/);
  await expect(
    page.getByRole('heading', { name: 'Vida histórica de componentes', level: 1 }),
  ).toBeVisible();
  await expect(page.getByText('Elige un componente para comenzar')).toBeVisible();
  expect(reads.filter((url) => url.searchParams.has('calculation_id'))).toHaveLength(0);
  await page.getByRole('button', { name: 'Componentes controlados', exact: true }).click();
  const search = page.getByRole('combobox', { name: 'Buscar componente histórico', exact: true });
  await search.fill('*alter*');
  await search.press('ArrowDown');
  await search.press('Enter');
  await expect(page.getByRole('heading', { name: 'Por familia', exact: true })).toBeVisible();
  await page
    .getByRole('combobox', { name: 'Desglosar por', exact: true })
    .selectOption('family_code');
  await page.getByRole('combobox', { name: 'Condición', exact: true }).selectOption('REPARADO');
  await page.getByRole('combobox', { name: 'Familia', exact: true }).selectOption('FAMILIA QA');
  const codes = page.getByRole('button', { name: 'Códigos ERP', exact: true });
  await codes.click();
  await page.getByRole('checkbox', { name: 'ALT.R · Alternador reparado', exact: true }).check();
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Condición', exact: true })).toHaveValue(
    'REPARADO',
  );
  await expect(codes).toContainText('ALT.R · Alternador reparado');
  const trigger = page.getByRole('button', { name: 'Ver intervalos FAMILIA QA ALT.R Reparado' });
  await trigger.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Intervalos · ALTERNADOR', exact: true });
  await expect(dialog).toContainText('OT-INICIO');
  await dialog.getByRole('combobox', { name: 'Mostrar', exact: true }).selectOption('excluded');
  await expect(
    dialog.getByText('Falta kilometraje válido en un extremo del intervalo.'),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await page.getByRole('button', { name: 'Quitar Código: ALT.R', exact: true }).click();
  await page.getByRole('button', { name: 'Quitar Familia: FAMILIA QA', exact: true }).click();
  await expect(page).not.toHaveURL(/[?&](code|family)=/);
  expect(writes).toEqual([]);
});

test('groups by code headline the ERP description and keep the code with its condition', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/flota/estado-piezas/historico?component=ALTERNADOR&system=ELÉCTRICO');
  await page.getByRole('combobox', { name: 'Desglosar por', exact: true }).selectOption('code');
  const group = page.getByRole('button', {
    name: 'Ver intervalos Alternador nuevo ALT.N Nuevo',
    exact: true,
  });
  const name = group.locator('.history-group-name');
  await expect(name.locator('strong')).toHaveText('Alternador nuevo');
  await expect(name.locator('small')).toHaveText('ALT.N · Nuevo');
  await group.click();
  await expect(page.getByRole('dialog', { name: 'Intervalos · ALTERNADOR' })).toBeVisible();
});

test('canonical history and nested interval evidence fit narrow screens', async ({ page }) => {
  await fixture(page);
  await page.goto('/app/analisis/vida-historica?component=ALTERNADOR&system=ELÉCTRICO');
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(
      page.getByRole('heading', { name: 'Vida histórica de componentes', level: 1 }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Ver todos los intervalos', exact: true }).click();
    const list = page.getByRole('dialog', { name: 'Intervalos · ALTERNADOR', exact: true });
    await list.getByRole('button', { name: 'Padrón QA-001', exact: true }).click();
    const record = page.getByRole('dialog', { name: 'ALTERNADOR', exact: true });
    await expect(record).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (width === 1440) await page.mouse.click(12, 200);
    else await page.keyboard.press('Escape');
    await expect(record).toHaveCount(0);
    await expect(list).toBeVisible();
    await page.keyboard.press('Escape');
  }
});

test('history compares several components and filters interval evidence by several described codes', async ({
  page,
}, testInfo) => {
  await fixture(page);
  const evidence: URL[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.pathname === '/analisis/vida-historica/intervalos') evidence.push(url);
  });
  await page.goto('/app/flota/estado-piezas/historico?component=ALTERNADOR&system=ELÉCTRICO');
  const components = page.getByRole('button', { name: 'Componentes controlados', exact: true });
  await components.click();
  await page.getByRole('option', { name: 'ABRAZADERA QA' }).click();
  await expect(page.getByRole('option', { name: /ALTERNADOR/, selected: true })).toBeVisible();
  await expect(page.getByRole('option', { name: 'ABRAZADERA QA', selected: true })).toBeVisible();
  await page.keyboard.press('Escape');
  const comparison = page.getByRole('region', { name: 'Comparación de componentes', exact: true });
  await expect(comparison.getByRole('button', { name: /ABRAZADERA QA/ })).toContainText('38');
  await expect(comparison.getByRole('button', { name: /ALTERNADOR/ })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.screenshot({ path: testInfo.outputPath('comparison-desktop.png') });

  const codes = page.getByRole('button', { name: 'Códigos ERP', exact: true });
  await codes.click();
  const search = page.getByRole('searchbox', { name: 'Buscar opciones de Códigos ERP' });
  await search.fill('*reparado*');
  await expect(page.getByRole('checkbox', { name: /Alternador nuevo/ })).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'ALT.R · Alternador reparado' }).check();
  await search.clear();
  await page.getByRole('checkbox', { name: 'ALT.N · Alternador nuevo' }).check();
  await expect(page.getByRole('checkbox', { name: /Alternador reparado/ })).toBeChecked();
  await page.screenshot({ path: testInfo.outputPath('codes-desktop.png') });
  await page.keyboard.press('Escape');
  await page.reload();
  expect(new URL(page.url()).searchParams.getAll('code')).toEqual(['ALT.N', 'ALT.R']);
  expect(new URL(page.url()).searchParams.getAll('system')).toEqual(['ELÉCTRICO', '']);
  await expect(components).toContainText('2 componentes seleccionados');
  await page.getByRole('button', { name: 'Ver todos los intervalos', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Intervalos · ALTERNADOR' })).toContainText(
    '2 códigos seleccionados',
  );
  expect(evidence.at(-1)?.searchParams.getAll('code')).toEqual(['ALT.N', 'ALT.R']);
  await page.keyboard.press('Escape');

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: /^Filtros/ }).click();
  await codes.click();
  await expect(page.getByRole('checkbox', { name: /Alternador reparado/ })).toBeChecked();
  await expect(codes).toContainText('2 códigos seleccionados');
  await page.getByRole('checkbox', { name: /Alternador reparado/ }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath('codes-mobile.png') });
  const choices = await page.getByRole('group', { name: 'Opciones de Códigos ERP' }).boundingBox();
  expect(choices!.x).toBeGreaterThanOrEqual(0);
  expect(choices!.x + choices!.width).toBeLessThanOrEqual(390);
  await page.keyboard.press('Escape');
  await comparison.getByRole('button', { name: /ABRAZADERA QA/ }).click();
  expect(new URL(page.url()).searchParams.getAll('component')).toEqual([
    'ABRAZADERA QA',
    'ALTERNADOR',
  ]);
  await expect(page).not.toHaveURL(/[?&]code=/);
});

test('liquid intervals retain unit-specific rates and distinguish movements from lifetime', async ({
  page,
}) => {
  const writes = await fixture(page, true);
  await page.goto('/app/analisis/vida-historica?component=ALTERNADOR&system=ELÉCTRICO');
  await expect(page.getByText('Intervalo entre salidas · mediana', { exact: true })).toBeVisible();
  const help = page.getByRole('button', { name: 'Cómo se cuentan los intervalos de líquidos' });
  const note = page.getByRole('tooltip').filter({ hasText: 'cambios y rellenos' });
  await expect(note).toBeHidden();
  await help.hover();
  await expect(note).toBeVisible();
  await page.getByRole('heading', { name: 'Vida histórica de componentes' }).hover();
  await expect(note).toBeHidden();
  await help.focus();
  await expect(note).toBeVisible();
  await help.press('Escape');
  await expect(note).toBeHidden();
  await page.getByText('Salidas por recorrido', { exact: true }).click();
  const quantities = page.locator('.historical-quantity-panel');
  await expect(quantities.getByText('75 LT/15.000 km', { exact: true })).toBeVisible();
  await expect(quantities.getByText('100 LT · 20,000 km', { exact: true })).toBeVisible();
  await expect(quantities.getByText('Historial insuficiente', { exact: true })).toBeVisible();
  await expect(quantities.getByText(/cantidades o unidades incompletas/)).toBeVisible();
  expect(writes).toEqual([]);
});

test('historical interval evidence paginates without losing its quantity and unit context', async ({
  page,
}) => {
  const writes = await fixture(page, true, true);
  await page.goto('/app/analisis/vida-historica?component=ALTERNADOR&system=ELÉCTRICO');
  await page.getByRole('button', { name: 'Ver todos los intervalos', exact: true }).click();
  const list = page.getByRole('dialog', { name: 'Intervalos · ALTERNADOR', exact: true });
  const pager = list.getByRole('navigation', { name: 'Páginas de intervalos' });
  await expect(pager).toContainText('1–20 de 21');
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('21–21 de 21');
  await expect(page).toHaveURL(/historyOffset=20/);
  await list.getByRole('button', { name: 'Padrón QA-021', exact: true }).click();
  const record = page.getByRole('dialog', { name: 'ALTERNADOR', exact: true });
  await expect(
    record.getByText('Cantidad neta: 12.5 LT / 1 (sin unidad) · Unidad pendiente'),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  await pager.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(pager).toContainText('1–20 de 21');
  await expect(page).not.toHaveURL(/historyOffset=/);
  expect(writes).toEqual([]);
});

import { expect, test, type Page } from '@playwright/test';
import { openView } from './navigationHelpers';

async function fixture(page: Page, outputInterval = false) {
  const writes: string[] = [];
  await page.route('**/analisis/vida-historica**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().method());
      return route.fulfill({ status: 405 });
    }
    const url = new URL(route.request().url());
    const summary = (condition = 'GLOBAL') => ({
      family: url.searchParams.get('family') || '',
      code: url.searchParams.get('code') || '',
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
      return route.fulfill({
        json: {
          items: [
            {
              id: 1,
              padron: 'QA-001',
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
              start_quantities: outputInterval ? [{ unit: 'LT', quantity: 12.5 }] : [],
            },
          ],
          total: 1,
          offset: 0,
          limit: 20,
          calculation_id: '00000000-0000-0000-0000-000000000001',
        },
      });
    }
    const selected = url.searchParams.has('component');
    const condition = url.searchParams.get('condition') || 'GLOBAL';
    return route.fulfill({
      json: {
        rules_version: 'historical-life-v5',
        selection_required: !selected,
        component: selected ? 'ALTERNADOR' : '',
        system: selected ? 'ELÉCTRICO' : '',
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
        component_options: [{ component: 'ALTERNADOR', system: 'ELÉCTRICO' }],
        families: ['FAMILIA QA'],
        codes: ['ALT.N', 'ALT.R'],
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

test('Vida histórica conserva filtros y abre evidencia válida o excluida con teclado', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/analisis/resumen');
  await openView(page, 'Vida histórica');
  await expect(page.getByText('Elige un componente para comenzar')).toBeVisible();
  await page
    .getByRole('combobox', { name: 'Componente controlado', exact: true })
    .selectOption('ALTERNADOR\u001fELÉCTRICO');
  await expect(page.getByRole('heading', { name: 'Vida por familia', exact: true })).toBeVisible();
  await expect(
    page.getByRole('combobox', { name: 'Condición', exact: true }).locator('option'),
  ).toHaveText(['Global · todas las condiciones', 'Nuevo', 'Reparado']);
  await expect(page.getByText(/basta una pieza reparada/)).toBeVisible();
  await page
    .getByRole('combobox', { name: 'Desglosar por', exact: true })
    .selectOption('family_code');
  await expect(page.getByRole('heading', { name: 'Vida por familia y código' })).toBeVisible();
  await expect(
    page
      .getByRole('table', { name: 'Comparación de vida histórica' })
      .getByText('Historial insuficiente'),
  ).toBeVisible();
  await page.getByRole('combobox', { name: 'Condición', exact: true }).selectOption('REPARADO');
  await page.getByRole('combobox', { name: 'Familia', exact: true }).selectOption('FAMILIA QA');
  await page.getByRole('combobox', { name: 'Código ERP', exact: true }).selectOption('ALT.R');
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Condición', exact: true })).toHaveValue(
    'REPARADO',
  );
  await expect(page.getByRole('combobox', { name: 'Código ERP', exact: true })).toHaveValue(
    'ALT.R',
  );
  const button = page.getByRole('button', { name: 'Ver intervalos FAMILIA QA ALT.R Reparado' });
  await button.focus();
  await button.press('Enter');
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('OT OT-INICIO', { exact: false })).toBeVisible();
  await dialog.getByRole('combobox', { name: 'Mostrar', exact: true }).selectOption('excluded');
  await expect(
    dialog.getByText('Falta kilometraje válido en un extremo del intervalo.'),
  ).toBeVisible();
  await dialog.press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(button).toBeFocused();
  expect(writes).toEqual([]);
});

test('Vida histórica y detalle se adaptan a móvil sin desbordar la página', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const writes = await fixture(page);
  await page.goto('/app/analisis/vida-historica?component=ALTERNADOR&system=ELÉCTRICO');
  await expect(page.getByRole('heading', { level: 1, name: 'Vida histórica' })).toBeVisible();
  await page.getByRole('button', { name: 'Filtros', exact: true }).click();
  await page.getByRole('combobox', { name: 'Familia', exact: true }).selectOption('FAMILIA QA');
  await page.getByRole('button', { name: /^Cerrar filtros/ }).click();
  await page.getByRole('button', { name: 'Ver todos los intervalos', exact: true }).click();
  await expect(
    page.getByRole('dialog').getByRole('table', { name: 'Evidencia de intervalos históricos' }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBeTruthy();
  expect(writes).toEqual([]);
});

test('Los líquidos muestran intervalo entre salidas, rellenos y respaldo por familia y código', async ({
  page,
}) => {
  const writes = await fixture(page, true);
  await page.goto('/app/analisis/vida-historica?component=ALTERNADOR&system=ELÉCTRICO');
  await expect(
    page.getByText('Intervalo histórico entre salidas · mediana', { exact: true }),
  ).toBeVisible();
  await expect(page.getByText(/En líquidos incluye cambios y rellenos/)).toBeVisible();
  const quantityPanel = page.locator('.historical-quantity-panel');
  await expect(
    quantityPanel.getByRole('heading', { name: 'Salida de líquido por recorrido' }),
  ).toBeVisible();
  await expect(quantityPanel.getByText('75 LT/15.000 km', { exact: true })).toBeVisible();
  await expect(quantityPanel.getByText('100 LT · 20,000 km', { exact: true })).toBeVisible();
  await expect(quantityPanel.getByText('Historial insuficiente', { exact: true })).toBeVisible();
  await expect(quantityPanel.getByText(/cantidades o unidades incompletas/)).toBeVisible();
  await expect(
    page.getByRole('heading', { name: 'Intervalo por familia', exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole('columnheader', { name: 'Intervalo mediano', exact: true }),
  ).toBeVisible();
  await page.getByRole('combobox', { name: 'Desglosar por', exact: true }).selectOption('code');
  await expect(
    page.getByRole('heading', { name: 'Intervalo por código', exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Ver todos los intervalos', exact: true }).click();
  await expect(
    page.getByRole('dialog').getByText('Intervalo mediano', { exact: true }),
  ).toBeVisible();
  await expect(page.getByRole('dialog').getByText('9 intervalos · 5 padrones')).toBeVisible();
  await expect(
    page.getByRole('dialog').getByText('Cantidad neta: 12.5 LT', { exact: true }),
  ).toBeVisible();
  await page.getByRole('dialog').press('Escape');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(quantityPanel.getByText('75 LT/15.000 km', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(writes).toEqual([]);
});
